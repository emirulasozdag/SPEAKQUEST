"""The migration that adds free chats (#139), run for real on PostgreSQL.

CI checks the structure (one head, upgrade / check / downgrade); this test checks what happens to
rows that already exist: quest messages stay valid, the database refuses a message with no or two
conversations, and going back removes the chat messages with everything that hangs on them. It
needs a PostgreSQL database that only tests use (TEST_DATABASE_URL) and is skipped without one.
"""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.test_migration_explanation_language import TEST_DATABASE_URL, alembic, engine  # noqa: F401

BEFORE = "d3a9f61c2b84"  # the head before this migration
THIS = "e7b2c94a1f03"

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL.startswith("postgresql"), reason="needs TEST_DATABASE_URL pointing at PostgreSQL"
)


def run(engine, sql: str, **values):  # noqa: F811
    with engine.begin() as connection:
        return connection.execute(text(sql), values)


def one(engine, sql: str, **values):  # noqa: F811
    return run(engine, sql, **values).scalar_one()


def quest_message(engine) -> tuple[int, int, int]:  # noqa: F811
    """A player with one quest and one corrected message in it: (user, npc, message) ids."""
    user = one(engine, "INSERT INTO users (email, password_hash) VALUES ('old@example.com', 'x') RETURNING id")
    location = one(
        engine, "INSERT INTO locations (slug, name, description, sort_order) VALUES ('home', 'Home', '-', 1) RETURNING id"
    )
    npc = one(
        engine,
        "INSERT INTO npcs (slug, location_id, name, role, personality, speaking_style, knows) "
        "VALUES ('alex', :l, 'Alex', 'Neighbour', '-', '-', '[]') RETURNING id",
        l=location,
    )
    quest = one(
        engine,
        "INSERT INTO quest_templates (slug, title, chapter, location_id, npc_id, target_skills, min_level, max_level, "
        "summary, npc_opening, objectives, prerequisites, rewards, allowed_story_actions, decision_points, "
        "npc_knows, culture_notes) VALUES ('meet', 'Meet', 1, :l, :n, '[]', 'A1', 'B2', '-', 'Hi', '[]', '{}', "
        "'{}', '[]', '[]', '[]', '[]') RETURNING id",
        l=location,
        n=npc,
    )
    progress = one(
        engine,
        "INSERT INTO quest_progress (user_id, quest_template_id, status, objectives_met) "
        "VALUES (:u, :q, 'active', '[]') RETURNING id",
        u=user,
        q=quest,
    )
    message = one(
        engine,
        "INSERT INTO dialogue_messages (quest_progress_id, role, text) VALUES (:p, 'player', 'I go.') RETURNING id",
        p=progress,
    )
    run(
        engine,
        "INSERT INTO language_errors (user_id, message_id, category, original, corrected, explanation) "
        "VALUES (:u, :m, 'past_simple', 'go', 'went', '-')",
        u=user,
        m=message,
    )
    return user, npc, message


def test_quest_messages_stay_and_every_message_needs_exactly_one_conversation(engine):  # noqa: F811
    alembic("upgrade", BEFORE)
    user, npc, message = quest_message(engine)

    alembic("upgrade", THIS)

    assert one(engine, "SELECT count(*) FROM dialogue_messages WHERE free_chat_id IS NULL") == 1
    assert one(engine, "SELECT count(*) FROM language_errors") == 1
    chat = one(
        engine,
        "INSERT INTO free_chats (user_id, npc_id, topic, status) VALUES (:u, :n, 'past_simple', 'active') RETURNING id",
        u=user,
        n=npc,
    )
    for quest_progress_id, free_chat_id in (("NULL", "NULL"), ("(SELECT min(id) FROM quest_progress)", str(chat))):
        with pytest.raises(IntegrityError):
            run(
                engine,
                f"INSERT INTO dialogue_messages (quest_progress_id, free_chat_id, role, text) "
                f"VALUES ({quest_progress_id}, {free_chat_id}, 'npc', 'Hi')",
            )
    # A second open chat for the same player is refused; a finished one is not
    with pytest.raises(IntegrityError):
        run(engine, "INSERT INTO free_chats (user_id, npc_id, topic, status) VALUES (:u, :n, 'past_simple', 'active')", u=user, n=npc)
    run(engine, "INSERT INTO free_chats (user_id, npc_id, topic, status) VALUES (:u, :n, 'past_simple', 'finished')", u=user, n=npc)
    with pytest.raises(IntegrityError):
        run(engine, "UPDATE free_chats SET player_messages = 9")


def test_going_back_removes_the_chats_and_keeps_the_quests(engine):  # noqa: F811
    alembic("upgrade", BEFORE)
    user, npc, _ = quest_message(engine)
    alembic("upgrade", THIS)
    chat = one(
        engine,
        "INSERT INTO free_chats (user_id, npc_id, topic, status) VALUES (:u, :n, 'past_simple', 'active') RETURNING id",
        u=user,
        n=npc,
    )
    chat_message = one(
        engine,
        "INSERT INTO dialogue_messages (free_chat_id, role, text) VALUES (:c, 'player', 'I see him.') RETURNING id",
        c=chat,
    )
    run(
        engine,
        "INSERT INTO language_errors (user_id, message_id, category, original, corrected, explanation) "
        "VALUES (:u, :m, 'prepositions', 'see', 'saw', '-')",
        u=user,
        m=chat_message,
    )

    alembic("downgrade", BEFORE)

    assert one(engine, "SELECT count(*) FROM dialogue_messages") == 1
    assert one(engine, "SELECT count(*) FROM language_errors") == 1
    assert one(engine, "SELECT to_regclass('free_chats') IS NULL")
    assert one(
        engine,
        "SELECT is_nullable FROM information_schema.columns "
        "WHERE table_name = 'dialogue_messages' AND column_name = 'quest_progress_id'",
    ) == "NO"
    alembic("upgrade", THIS)
