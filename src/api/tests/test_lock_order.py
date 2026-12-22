"""Writes of a player's game against a reset, with two real PostgreSQL sessions.

A row that points at the player (a mistake, a trust row, a decision) also locks the player's row
when it is inserted. A writer that already holds another row of the player then waits for a reset,
while the reset waits for that row: a deadlock, and PostgreSQL cancels one of the two. With
services/locks.lock_player taken first by these writers, the reset simply waits its turn.
SQLite in tests shares one connection, so these are skipped there.
"""

import threading
import time

import pytest
from sqlalchemy import event, func, select, text, update
from sqlalchemy.orm import Session

from app.models.badge import PlayerBadge
from app.models.content import Npc
from app.models.dialogue import DialogueMessage
from app.models.learning import LanguageError
from app.models.player import PlayerProfile
from app.models.quest_progress import QuestProgress
from app.models.story import NpcRelationship, StoryDecision
from app.models.user import User
from app.schemas.dialogue import DialogueMessageOut
from app.schemas.free_chat import ChatOut
from app.schemas.player import ProfileResponse
from app.schemas.quests import ActiveQuestOut, QuestCompletedOut
from app.services import badges as badges_service
from app.services import dialogue as dialogue_service
from app.services import free_chat as chat_service
from app.services import quests as quests_service
from app.services import story as story_service
from app.services.players import reset_progress
from app.services.users import remove_account
from tests.ai_fakes import FakeAiClient, reply_json
from tests.conftest import TEST_DATABASE_URL
from tests.test_dialogue_message import EMAIL, README_EXAMPLE, headers, seeded, user_id  # noqa: F401
from tests.test_free_chat_concurrency import count, run_together
from tests.test_quest_complete import meet_objectives, quest_by_slug, start
from tests.test_quests import complete_in_db

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL, reason="needs PostgreSQL: SQLite in tests has one shared connection"
)

WAIT_SECONDS = 10.0


def own_session(bind) -> Session:
    """One request's session, with the settings of the app (core/database.SessionLocal)."""
    return Session(bind, autoflush=False, expire_on_commit=False)


def backend_pid(db: Session) -> int:
    return db.scalar(select(func.pg_backend_pid()))


@pytest.fixture
def quest(client, headers, db_session):  # noqa: F811
    quest = quest_by_slug(db_session, "meet_your_neighbor")
    start(client, headers, quest)
    return quest


# --- a reset while the write is running --------------------------------------------------------


def race_with_a_reset(db_session, write, held_statement: str, second=reset_progress) -> dict[str, object]:
    """Run `write` in its own session and hold it right before its first statement that starts with
    `held_statement`, until a reset (or another `second` request) is really waiting for the rows it
    has locked by then."""
    me = user_id(db_session)
    db_session.commit()
    bind = db_session.get_bind()
    inside = threading.Event()
    pids: dict[str, int] = {}

    def until_the_reset_waits_for_the_writer():
        deadline = time.monotonic() + WAIT_SECONDS
        with bind.connect() as watcher:
            while time.monotonic() < deadline:
                if "reset" in pids and pids["writer"] in watcher.scalar(
                    text("SELECT pg_blocking_pids(:pid)"), {"pid": pids["reset"]}
                ):
                    return
                watcher.rollback()
                time.sleep(0.02)
        raise AssertionError("the reset never waited for the writer")

    def hold(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith(held_statement) and not inside.is_set():
            # Read here and not earlier: a message gives its connection back while the AI answers
            pids["writer"] = conn.connection.driver_connection.info.backend_pid
            inside.set()
            until_the_reset_waits_for_the_writer()

    def writes():
        with own_session(bind) as own:
            write(own, me)
            return "ok"

    def game_resets():
        with own_session(bind) as own:
            pids["reset"] = backend_pid(own)
            return second(own, me) is not None

    event.listen(bind, "before_cursor_execute", hold)
    try:
        return run_together(writes, game_resets, inside)
    finally:
        event.remove(bind, "before_cursor_execute", hold)


def test_a_quest_message_and_a_reset_at_once_never_deadlock(quest, db_session):
    def message(db, me):
        assert dialogue_service.send_message(db, me, README_EXAMPLE, FakeAiClient(reply_json())).status == "ok"

    results = race_with_a_reset(db_session, message, "INSERT INTO language_errors")

    assert results == {"first": "ok", "second": True}
    # The reset came second and deleted what the message stored
    assert count(db_session, QuestProgress) == 0
    assert count(db_session, DialogueMessage) == 0
    assert count(db_session, LanguageError) == 0


def test_completing_a_quest_and_a_reset_at_once_never_deadlock(quest, db_session):
    meet_objectives(db_session, EMAIL, quest)
    quest_id = quest.id

    results = race_with_a_reset(
        db_session, lambda db, me: quests_service.complete_quest(db, me, quest_id), "INSERT INTO npc_relationships"
    )

    assert results == {"first": "ok", "second": True}
    assert count(db_session, QuestProgress) == 0
    assert count(db_session, NpcRelationship) == 0
    # The XP the quest paid just before is gone as well
    assert count(db_session, PlayerProfile, PlayerProfile.xp == 0, PlayerProfile.level == 1) == 1


def test_a_decision_and_a_reset_at_once_never_deadlock(quest, db_session):
    # Alex already trusts the player a little, so the decision changes that stored row first
    alex = db_session.scalar(select(Npc.id).where(Npc.slug == "alex"))
    db_session.add(NpcRelationship(user_id=user_id(db_session), npc_id=alex, trust=1))
    quest_id = quest.id

    results = race_with_a_reset(
        db_session,
        lambda db, me: story_service.make_decision(db, me, quest_id, "help_alex_move", "help"),
        "INSERT INTO story_decisions",
    )

    assert results == {"first": "ok", "second": True}
    assert count(db_session, StoryDecision) == 0
    assert count(db_session, NpcRelationship) == 0


def test_a_badge_and_a_reset_at_once_leave_no_badge_behind(client, headers, db_session):  # noqa: F811
    complete_in_db(db_session, EMAIL, "meet_your_neighbor")

    results = race_with_a_reset(
        # While the player's numbers are still being counted: the lock must already be held there
        db_session, lambda db, me: badges_service.award_new_badges(db, me), "SELECT count("
    )

    assert results == {"first": "ok", "second": True}
    # Without the lock the badge was counted before the reset and stored after it
    assert count(db_session, PlayerBadge) == 0


# --- the waiting request goes ahead right after the commit ---------------------------------------


def with_right_after_commit(db_session, write, then) -> None:
    """Run `write` in its own session and `then` in another one as soon as `write` first committed,
    which is when a request that waited for the player's lock goes ahead."""
    me = user_id(db_session)
    db_session.commit()
    bind = db_session.get_bind()
    waiting = [then]

    with own_session(bind) as own:

        def after_commit(session):
            if waiting:
                with own_session(bind) as other:
                    waiting.pop()(other, me)

        event.listen(own, "after_commit", after_commit)
        write(own, me)
    assert not waiting, "nothing was committed"


def reset(db, me):
    assert reset_progress(db, me) is not None


def test_a_started_quest_is_answered_when_a_reset_follows_at_once(client, headers, db_session):  # noqa: F811
    quest_id = quest_by_slug(db_session, "meet_your_neighbor").id

    def write(db, me):
        assert ActiveQuestOut.from_player_quest(quests_service.start_quest(db, me, quest_id)).id == quest_id

    with_right_after_commit(db_session, write, reset)
    assert count(db_session, QuestProgress) == 0


def test_a_completed_quest_is_answered_when_a_reset_follows_at_once(quest, db_session):
    meet_objectives(db_session, EMAIL, quest)
    quest_id = quest.id

    def write(db, me):
        done = QuestCompletedOut.from_completed(quests_service.complete_quest(db, me, quest_id))
        assert done.model_dump_json()

    with_right_after_commit(db_session, write, reset)
    assert count(db_session, QuestProgress) == 0
    # Badges are worked out after the commit, so from what the reset left
    assert count(db_session, PlayerBadge) == 0


def test_a_message_is_answered_when_a_reset_follows_at_once(quest, db_session):
    def write(db, me):
        turn = dialogue_service.send_message(db, me, README_EXAMPLE, FakeAiClient(reply_json()))
        assert DialogueMessageOut.model_validate(turn.player_message).text == README_EXAMPLE
        assert DialogueMessageOut.model_validate(turn.npc_message).text == turn.npc_reply

    with_right_after_commit(db_session, write, reset)
    assert count(db_session, DialogueMessage) == 0


def test_an_opened_chat_is_answered_when_a_reset_follows_at_once(client, headers, db_session):  # noqa: F811
    complete_in_db(db_session, EMAIL, "meet_your_neighbor")

    def write(db, me):
        assert ChatOut.of(chat_service.start_chat(db, me, "alex")).npc_slug == "alex"

    with_right_after_commit(db_session, write, reset)
    assert count(db_session, DialogueMessage) == 0


def test_a_reset_is_answered_when_the_account_is_deleted_at_once(quest, db_session):
    # With XP to clear, the reset really writes the profile
    db_session.execute(update(PlayerProfile).values(xp=150, level=2))

    def write(db, me):
        profile = ProfileResponse.model_validate(reset_progress(db, me))
        assert (profile.xp, profile.level) == (0, 1)

    with_right_after_commit(db_session, write, lambda db, me: remove_account(db, db.get(User, me)))
    assert count(db_session, User) == 0
