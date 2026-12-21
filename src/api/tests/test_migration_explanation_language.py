"""The migration that adds explanation_language (#133), run for real on PostgreSQL.

Only structure is checked elsewhere (one head, CI's upgrade / check / downgrade): this test checks
what happens to the rows that already exist. It needs a PostgreSQL database that only tests use
(TEST_DATABASE_URL) and is skipped without one. Alembic runs in its own process, so its logging
setup cannot touch the other tests, and the database is emptied before and after.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "")
API_DIR = Path(__file__).resolve().parents[1]

BEFORE = "b5e81c3d9f27"  # the head before this migration
THIS = "d2f8a61b7c35"

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL.startswith("postgresql"), reason="needs TEST_DATABASE_URL pointing at PostgreSQL"
)


def alembic(*args: str) -> None:
    env = {**os.environ, "DATABASE_URL": TEST_DATABASE_URL}
    result = subprocess.run(
        [sys.executable, "-m", "alembic", *args], cwd=API_DIR, env=env, capture_output=True, text=True, timeout=300
    )
    assert result.returncode == 0, result.stderr[-2000:]


@pytest.fixture
def engine():
    # The database is wiped, so it must be one made for tests, never the game's own
    name = make_url(TEST_DATABASE_URL).database or ""
    assert "test" in name, f"refusing to wipe {name!r}: TEST_DATABASE_URL must name a test database"
    engine = create_engine(TEST_DATABASE_URL)

    def wipe() -> None:
        with engine.begin() as connection:
            connection.execute(text("DROP SCHEMA public CASCADE"))
            connection.execute(text("CREATE SCHEMA public"))

    wipe()
    yield engine
    wipe()
    engine.dispose()


def add_player(engine, email: str, name: str) -> None:
    with engine.begin() as connection:
        user_id = connection.execute(
            text("INSERT INTO users (email, password_hash) VALUES (:e, 'x') RETURNING id"), {"e": email}
        ).scalar_one()
        connection.execute(
            text(
                "INSERT INTO player_profiles (user_id, character_name, avatar, english_level, learning_goal) "
                "VALUES (:u, :n, 1, 'A2', 'work')"
            ),
            {"u": user_id, "n": name},
        )


def languages(engine) -> dict[str, str]:
    with engine.connect() as connection:
        rows = connection.execute(text("SELECT character_name, explanation_language FROM player_profiles"))
        return {name: language for name, language in rows}


def column(engine, table: str) -> dict | None:
    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT column_default, is_nullable, character_maximum_length FROM information_schema.columns "
                "WHERE table_name = :t AND column_name = 'explanation_language'"
            ),
            {"t": table},
        ).mappings().first()
        return dict(row) if row else None


def check_definitions(engine) -> dict[str, str]:
    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint WHERE conname LIKE '%explanation_language'")
        )
        return {name: definition for name, definition in rows}


def test_existing_players_keep_explaining_in_turkish(engine):
    alembic("upgrade", BEFORE)
    add_player(engine, "old@example.com", "Old")
    add_player(engine, "older@example.com", "Older")
    assert column(engine, "player_profiles") is None

    alembic("upgrade", THIS)

    assert languages(engine) == {"Old": "tr", "Older": "tr"}


def test_a_new_profile_without_a_choice_gets_turkish_and_an_unknown_language_is_refused(engine):
    alembic("upgrade", THIS)
    add_player(engine, "new@example.com", "New")
    assert languages(engine) == {"New": "tr"}

    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(text("UPDATE player_profiles SET explanation_language = 'de'"))
    with engine.begin() as connection:
        connection.execute(text("UPDATE player_profiles SET explanation_language = 'en'"))
    assert languages(engine) == {"New": "en"}


def test_stored_explanations_get_a_turkish_default_and_the_same_two_languages(engine):
    """language_errors needs a whole quest and message behind every row, so its default is read from
    the catalogue: PostgreSQL gives every existing row the default of ADD COLUMN."""
    alembic("upgrade", THIS)

    for table in ("language_errors", "player_profiles"):
        found = column(engine, table)
        assert found["is_nullable"] == "NO", table
        assert found["column_default"].startswith("'tr'"), table
        assert found["character_maximum_length"] == 2, table
    definitions = check_definitions(engine)
    assert set(definitions) == {"ck_language_errors_explanation_language", "ck_player_profiles_explanation_language"}
    for definition in definitions.values():
        assert "'tr'" in definition and "'en'" in definition and "'de'" not in definition


def test_going_back_removes_the_column_and_going_forward_again_works(engine):
    alembic("upgrade", THIS)
    add_player(engine, "new@example.com", "New")

    alembic("downgrade", BEFORE)

    assert column(engine, "player_profiles") is None and column(engine, "language_errors") is None
    assert check_definitions(engine) == {}
    alembic("upgrade", THIS)
    assert languages(engine) == {"New": "tr"}
