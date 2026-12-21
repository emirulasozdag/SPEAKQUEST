"""Free chats (#139) against other writes of the same player, with two real PostgreSQL sessions.

Each test runs two requests in their own threads and sessions. A hook holds the first one at the
moment it is most exposed (after its checks, before its commit) while the second one runs: with the
player's row locked first by every writer (services/players.lock_player), the second one waits and
then sees what the first one stored. SQLite in tests shares one connection, so these are skipped.
"""

import threading
import time

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models.free_chat import FreeChat
from app.models.quest_progress import QuestProgress
from app.services import free_chat as chat_service
from app.services import quests as quests_service
from app.services.players import reset_progress
from tests.ai_fakes import FakeAiClient, reply_json
from tests.conftest import TEST_DATABASE_URL
from tests.test_dialogue_message import headers, seeded  # noqa: F401
from tests.test_free_chat import met_alex, start, user_id  # noqa: F401
from tests.test_quest_complete import quest_by_slug

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL, reason="needs PostgreSQL: SQLite in tests has one shared connection"
)

WAIT_SECONDS = 3.0


def until_someone_waits_for_a_lock(bind) -> None:
    """Hold the first request until the second one is waiting for a lock in PostgreSQL (or a few
    seconds have passed, as they do when nothing makes it wait: then the second one has finished)."""
    deadline = time.monotonic() + WAIT_SECONDS
    with bind.connect() as watcher:
        while time.monotonic() < deadline:
            waiting = watcher.execute(
                text("SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock' AND datname = current_database() AND pid <> pg_backend_pid()")
            ).scalar_one()
            if waiting:
                return
            watcher.commit()
            time.sleep(0.02)


def run_together(first, second, signal: threading.Event) -> dict[str, object]:
    """Run `first`; once it sets `signal`, run `second`. Each gets its own session; returns what
    each returned, or the exception it raised."""
    results: dict[str, object] = {}

    def runner(name, action, wait):
        if wait:
            assert signal.wait(timeout=5), "the first request never reached its hook"
        try:
            results[name] = action()
        except Exception as error:  # noqa: BLE001 - checked by the test
            results[name] = error

    threads = [
        threading.Thread(target=runner, args=("first", first, False)),
        threading.Thread(target=runner, args=("second", second, True)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    assert not any(thread.is_alive() for thread in threads), "a request never finished"
    return results


def count(db_session, model, *where) -> int:
    db_session.expire_all()
    return db_session.scalar(select(func.count()).select_from(model).where(*where))


def test_a_chat_opened_while_a_quest_starts_is_refused(client, headers, met_alex, db_session, monkeypatch):  # noqa: F811
    me = user_id(db_session)
    quest_id = quest_by_slug(db_session, "the_job_interview").id
    db_session.commit()
    bind = db_session.get_bind()
    inside = threading.Event()
    real = quests_service.finish_open_chats

    def held(db, user):
        # The quest row is written but not committed yet
        inside.set()
        until_someone_waits_for_a_lock(bind)
        return real(db, user)

    monkeypatch.setattr(quests_service, "finish_open_chats", held)

    def quest_starts():
        with Session(bind, expire_on_commit=False) as own:
            return quests_service.start_quest(own, me, quest_id).status

    def chat_starts():
        with Session(bind, expire_on_commit=False) as own:
            try:
                return chat_service.start_chat(own, me, "alex").status
            except chat_service.ChatRefusedError as refused:
                return refused.reason

    results = run_together(quest_starts, chat_starts, inside)

    assert results == {"first": "active", "second": "quest_active"}
    assert count(db_session, FreeChat, FreeChat.status == "active") == 0
    assert count(db_session, QuestProgress, QuestProgress.status == "active") == 1


def test_a_chat_opened_while_the_game_is_reset_does_not_survive_the_reset(client, headers, met_alex, db_session, monkeypatch):  # noqa: F811
    me = user_id(db_session)
    db_session.commit()
    bind = db_session.get_bind()
    inside = threading.Event()
    real = chat_service._partner_npcs

    def held(db, user):
        # The chat has seen the completed quest, and has not stored anything yet
        partners = real(db, user)
        inside.set()
        until_someone_waits_for_a_lock(bind)
        return partners

    monkeypatch.setattr(chat_service, "_partner_npcs", held)

    def chat_starts():
        with Session(bind, expire_on_commit=False) as own:
            return chat_service.start_chat(own, me, "alex").status

    def game_resets():
        with Session(bind, expire_on_commit=False) as own:
            return reset_progress(own, me) is not None

    results = run_together(chat_starts, game_resets, inside)

    assert results == {"first": "active", "second": True}
    # The reset waited for the chat and then deleted it with everything else
    assert count(db_session, FreeChat) == 0
    assert count(db_session, QuestProgress) == 0


def test_a_chat_message_and_a_reset_at_once_never_deadlock(client, headers, met_alex, db_session, monkeypatch):  # noqa: F811
    chat_id = start(client, headers).json()["id"]
    me = user_id(db_session)
    db_session.commit()
    bind = db_session.get_bind()
    inside = threading.Event()
    real = chat_service.record_message_analysis

    def held(*args, **kwargs):
        # The chat row is locked and the player's message written; its mistakes come next
        inside.set()
        until_someone_waits_for_a_lock(bind)
        return real(*args, **kwargs)

    monkeypatch.setattr(chat_service, "record_message_analysis", held)

    def message_sent():
        with Session(bind, expire_on_commit=False) as own:
            client_ = FakeAiClient(reply_json())
            return chat_service.send_chat_message(own, me, chat_id, "Last year I work in a restaurant.", client_).status

    def game_resets():
        with Session(bind, expire_on_commit=False) as own:
            return reset_progress(own, me) is not None

    results = run_together(message_sent, game_resets, inside)

    # Without one lock order PostgreSQL finds a deadlock and cancels one of them
    assert results == {"first": "ok", "second": True}
    assert count(db_session, FreeChat) == 0
