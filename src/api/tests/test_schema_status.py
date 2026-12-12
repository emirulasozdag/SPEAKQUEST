"""/api/health says whether the database has all migrations of the code (#132).

Each test builds its own SQLite file with an alembic_version table and points the engine at it.
"""

import logging

import pytest
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.core import database
from app.core.config import Settings
from app.main import app
from app.routers import health as health_router

SCRIPTS, HEADS = database.migration_scripts()
HEAD = next(iter(HEADS))
PREVIOUS = SCRIPTS.get_revision(HEAD).down_revision


@pytest.fixture(autouse=True)
def fresh_warning(monkeypatch):
    monkeypatch.setattr(database, "_outdated_warning_logged", False)


@pytest.fixture
def database_at(tmp_path, monkeypatch):
    """database_at("abc", ...): a database whose alembic_version holds these rows.
    database_at(table=False): a database without that table."""
    engines = []

    def use(*revisions: str, table: bool = True):
        engine = create_engine(f"sqlite:///{tmp_path / f'schema{len(engines)}.db'}")
        engines.append(engine)
        with engine.begin() as connection:
            if table:
                connection.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
                for revision in revisions:
                    connection.execute(text("INSERT INTO alembic_version VALUES (:r)"), {"r": revision})
        monkeypatch.setattr(database, "engine", engine)
        return engine

    yield use
    for engine in engines:
        engine.dispose()


def warnings_in(caplog) -> list[str]:
    records = [r for r in caplog.records if r.name == "speakquest.database"]
    assert all(r.levelno == logging.WARNING for r in records)
    return [r.getMessage() for r in records]


def test_an_up_to_date_database_is_ok_and_logs_nothing(client, database_at, caplog):
    database_at(HEAD)

    assert client.get("/api/health").json()["database_schema"] == "ok"
    assert warnings_in(caplog) == []


def test_a_database_behind_is_outdated_with_one_warning(client, database_at, caplog):
    database_at(PREVIOUS)

    for _ in range(3):
        assert client.get("/api/health").json()["database_schema"] == "outdated"

    [warning] = warnings_in(caplog)
    assert HEAD in warning
    assert PREVIOUS not in warning
    assert "docker compose restart api" in warning
    assert "alembic upgrade head" in warning


def test_every_missing_migration_is_named_oldest_first(database_at, caplog):
    database_at(SCRIPTS.get_revision(PREVIOUS).down_revision)

    assert database.schema_status() == "outdated"

    [warning] = warnings_in(caplog)
    assert warning.index(PREVIOUS) < warning.index(HEAD)


def test_an_empty_alembic_version_table_is_outdated(database_at, caplog):
    database_at()

    assert database.schema_status() == "outdated"
    assert HEAD in warnings_in(caplog)[0]


def test_a_database_without_alembic_version_is_unknown(client, database_at, caplog):
    database_at(table=False)

    assert client.get("/api/health").json()["database_schema"] == "unknown"
    assert warnings_in(caplog) == []


def test_a_database_ahead_of_the_code_is_not_called_outdated(database_at, caplog):
    database_at("ffffffffffff")

    assert database.schema_status() == "unknown"
    assert warnings_in(caplog) == []


def test_the_check_does_not_migrate_the_database(database_at):
    engine = database_at(PREVIOUS)

    database.schema_status()

    with engine.connect() as connection:
        assert connection.scalars(text("SELECT version_num FROM alembic_version")).all() == [PREVIOUS]


def test_the_migration_files_are_read_once(database_at, monkeypatch):
    database_at(PREVIOUS)
    reads = []
    original = ScriptDirectory.from_config
    monkeypatch.setattr(ScriptDirectory, "from_config", lambda config: reads.append(1) or original(config))
    database.migration_scripts.cache_clear()

    for _ in range(3):
        database.schema_status()

    assert len(reads) == 1


def test_an_unreachable_database_is_not_asked_about_its_schema(client, monkeypatch):
    def not_called():
        raise AssertionError("the schema was checked without a database")

    monkeypatch.setattr(health_router, "database_is_reachable", lambda: False)
    monkeypatch.setattr(health_router, "schema_status", not_called)

    assert client.get("/api/health").json()["database_schema"] == "unknown"


def test_production_health_shows_no_revision(client, database_at, monkeypatch):
    database_at(PREVIOUS)
    monkeypatch.setattr(health_router, "get_settings", lambda: Settings(_env_file=None, environment="production"))

    response = client.get("/api/health")

    assert response.json()["database_schema"] == "outdated"
    assert HEAD not in response.text and PREVIOUS not in response.text


def test_the_api_warns_at_startup(database_at, caplog):
    database_at(PREVIOUS)

    with TestClient(app):
        assert len(warnings_in(caplog)) == 1
