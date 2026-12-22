"""Exercise rounds (#176) against a reset and against themselves, with two real PostgreSQL sessions.

The tools are those of tests/test_lock_order.py: the first request is held right before the SQL
statement at which it is most exposed, until the second one is really waiting for it.
"""

import pytest
from sqlalchemy import event, select

from app.content.exercise_bank import public_id
from app.models.exercise import ExerciseAnswer, ExerciseRound, RoundStatus
from app.models.user import User
from app.services import exercises as exercise_service
from app.services.players import reset_progress
from app.services.users import remove_account
from tests.conftest import TEST_DATABASE_URL
from tests.test_dialogue_message import headers, seeded  # noqa: F401  (fixtures)
from tests.test_free_chat import user_id
from tests.test_free_chat_concurrency import count
from tests.test_lock_order import own_session, race_with_a_reset, with_right_after_commit

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL, reason="needs PostgreSQL: SQLite in tests has one shared connection"
)


@pytest.fixture
def round_id(headers, db_session) -> int:  # noqa: F811
    return exercise_service.start_round(db_session, user_id(db_session)).round.id


def first_exercise(db_session, round_id: int) -> str:
    return exercise_ids(db_session, round_id)[0]


def exercise_ids(db_session, round_id: int) -> list[str]:
    keys = db_session.scalar(select(ExerciseRound.exercise_ids).where(ExerciseRound.id == round_id))
    return [public_id(key) for key in keys]


def test_a_round_and_a_reset_at_once_leave_no_round_behind(headers, db_session):  # noqa: F811
    results = race_with_a_reset(db_session, exercise_service.start_round, "INSERT INTO exercise_rounds")

    assert results == {"first": "ok", "second": True}
    assert count(db_session, ExerciseRound) == 0


def test_an_answer_and_a_reset_at_once_leave_no_answer_behind(round_id, db_session):
    name = first_exercise(db_session, round_id)

    results = race_with_a_reset(
        db_session,
        lambda db, me: exercise_service.answer_exercise(db, me, round_id, name, "is"),
        "INSERT INTO exercise_answers",
    )

    assert results == {"first": "ok", "second": True}
    assert count(db_session, ExerciseAnswer) == 0
    assert count(db_session, ExerciseRound) == 0


def test_ending_a_round_and_a_reset_at_once_never_deadlock(round_id, db_session):
    results = race_with_a_reset(
        db_session, lambda db, me: exercise_service.finish_round(db, me, round_id), "UPDATE exercise_rounds"
    )

    assert results == {"first": "ok", "second": True}
    assert count(db_session, ExerciseRound) == 0


@pytest.mark.parametrize("write", ["start", "answer", "finish"])
def test_a_stored_round_is_answered_when_a_reset_follows_at_once(headers, db_session, write):  # noqa: F811
    """What the page gets back is read before the commit, so a reset right after it breaks nothing."""
    from app.schemas.exercises import RoundOut

    me = user_id(db_session)
    round_id = None if write == "start" else exercise_service.start_round(db_session, me).round.id
    name = None if write == "start" else first_exercise(db_session, round_id)
    writes = {
        "start": lambda db, me: exercise_service.start_round(db, me),
        "answer": lambda db, me: exercise_service.answer_exercise(db, me, round_id, name, "is"),
        "finish": lambda db, me: exercise_service.finish_round(db, me, round_id),
    }

    def run(db, me):
        assert RoundOut.of(writes[write](db, me)).model_dump_json()

    with_right_after_commit(db_session, run, reset_progress)

    assert count(db_session, ExerciseRound) == 0


# --- two requests of the workshop at once -------------------------------------------------------


def answer_all_but(db_session, round_id: int, left: int) -> list[str]:
    """Answer the round's exercises except the last `left`, whose ids come back."""
    names = exercise_ids(db_session, round_id)
    for name in names[:-left]:
        exercise_service.answer_exercise(db_session, user_id(db_session), round_id, name, "is")
    return names[-left:]


def account_goes(db, me):
    remove_account(db, db.get(User, me))
    return True


def answering(round_id: int, name: str, text: str):
    return lambda db, me: exercise_service.answer_exercise(db, me, round_id, name, text)


def stored_round(db_session) -> ExerciseRound:
    db_session.expire_all()
    return db_session.scalar(select(ExerciseRound))


def test_two_answers_to_one_exercise_at_once_keep_the_first(round_id, db_session):
    name = first_exercise(db_session, round_id)

    results = race_with_a_reset(
        db_session, answering(round_id, name, "first"), "INSERT INTO exercise_answers", answering(round_id, name, "second")
    )

    assert results == {"first": "ok", "second": True}
    assert db_session.scalars(select(ExerciseAnswer.answer)).all() == ["first"]


def test_the_last_two_answers_at_once_end_the_round(round_id, db_session):
    one, other = answer_all_but(db_session, round_id, 2)

    results = race_with_a_reset(
        db_session, answering(round_id, one, "is"), "INSERT INTO exercise_answers", answering(round_id, other, "is")
    )

    assert results == {"first": "ok", "second": True}
    assert (stored_round(db_session).status, count(db_session, ExerciseAnswer)) == (RoundStatus.FINISHED, 10)


def test_an_answer_that_waited_for_the_end_of_the_round_is_refused(round_id, db_session):
    name = first_exercise(db_session, round_id)
    reasons = []

    def late_answer(db, me):
        with pytest.raises(exercise_service.ExerciseRefusedError) as refused:
            exercise_service.answer_exercise(db, me, round_id, name, "is")
        reasons.append(refused.value.reason)
        return True

    results = race_with_a_reset(
        db_session, lambda db, me: exercise_service.finish_round(db, me, round_id), "UPDATE exercise_rounds", late_answer
    )

    assert results == {"first": "ok", "second": True}
    assert reasons == ["finished"]
    assert count(db_session, ExerciseAnswer) == 0


def test_an_answer_and_a_deleted_account_at_once_leave_nothing_behind(round_id, db_session):
    name = first_exercise(db_session, round_id)

    results = race_with_a_reset(
        db_session, answering(round_id, name, "is"), "INSERT INTO exercise_answers", account_goes
    )

    assert results == {"first": "ok", "second": True}
    assert (count(db_session, ExerciseRound), count(db_session, ExerciseAnswer)) == (0, 0)


def test_an_answer_that_waited_for_the_account_to_go_finds_no_round(round_id, db_session):
    name = first_exercise(db_session, round_id)

    def late_answer(db, me):
        with pytest.raises(exercise_service.RoundNotFoundError):
            exercise_service.answer_exercise(db, me, round_id, name, "is")
        return True

    results = race_with_a_reset(db_session, account_goes, "DELETE FROM exercise_answers", late_answer)

    assert results == {"first": "ok", "second": True}
    assert (count(db_session, User), count(db_session, ExerciseAnswer)) == (0, 0)


def test_a_round_is_read_again_and_not_taken_from_the_session(round_id, db_session):
    (last,) = answer_all_but(db_session, round_id, 1)
    me = user_id(db_session)
    db_session.commit()
    with own_session(db_session.get_bind()) as own, own_session(db_session.get_bind()) as other:
        # Held, because the session forgets a row nobody uses
        before = exercise_service.get_round(own, me, round_id).round
        assert before.status == RoundStatus.ACTIVE
        own.commit()
        exercise_service.answer_exercise(other, me, round_id, last, "is")

        after = exercise_service.get_round(own, me, round_id).round
        assert after is before and after.status == RoundStatus.FINISHED


def test_a_round_read_during_its_last_answer_is_never_open_and_complete(round_id, db_session):
    (last,) = answer_all_but(db_session, round_id, 1)
    me = user_id(db_session)
    db_session.commit()
    bind = db_session.get_bind()
    answered = []

    def last_answer_arrives(conn, cursor, statement, parameters, context, executemany):
        # Right after the page's request has read the round
        if "FROM exercise_rounds" in statement and not answered:
            answered.append(last)
            with own_session(bind) as other:
                exercise_service.answer_exercise(other, me, round_id, last, "is")

    event.listen(bind, "after_cursor_execute", last_answer_arrives)
    try:
        with own_session(bind) as own:
            view = exercise_service.get_round(own, me, round_id)
    finally:
        event.remove(bind, "after_cursor_execute", last_answer_arrives)

    assert answered == [last] and stored_round(db_session).status == RoundStatus.FINISHED
    given = sum(item.answer is not None for item in view.items)
    assert (view.round.status, given) in [(RoundStatus.ACTIVE, 9), (RoundStatus.FINISHED, 10)]
