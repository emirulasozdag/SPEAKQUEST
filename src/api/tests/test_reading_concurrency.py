"""Answers in the reading corner (#188) against a reset, a deleted account and each other, with two
real PostgreSQL sessions. The tools are those of tests/test_lock_order.py."""

import pytest
from sqlalchemy import select

from app.content.reading import load_reading
from app.models.reading import ReadingAnswer
from app.models.user import User
from app.schemas.reading import ReadingTextOut
from app.services import reading as reading_service
from app.services.players import reset_progress
from app.services.users import remove_account
from tests.conftest import TEST_DATABASE_URL
from tests.test_dialogue_message import headers, seeded  # noqa: F401  (fixtures)
from tests.test_free_chat_concurrency import count
from tests.test_lock_order import race_with_a_reset, with_right_after_commit

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL, reason="needs PostgreSQL: SQLite in tests has one shared connection"
)

TEXT = load_reading().texts[0]
INSERT = "INSERT INTO reading_answers"


def answering(place: int):
    option = TEXT.by_id["q1"].options[place]
    return lambda db, me: reading_service.answer_question(db, me, TEXT.id, "q1", option)


def test_an_answer_and_a_reset_at_once_leave_no_answer_behind(headers, db_session):  # noqa: F811
    results = race_with_a_reset(db_session, answering(0), INSERT)

    assert results == {"first": "ok", "second": True}
    assert count(db_session, ReadingAnswer) == 0


def test_two_answers_to_one_question_at_once_keep_the_first(headers, db_session):  # noqa: F811
    results = race_with_a_reset(db_session, answering(0), INSERT, answering(1))

    assert results == {"first": "ok", "second": True}
    assert db_session.scalars(select(ReadingAnswer.answer)).all() == [TEXT.by_id["q1"].options[0]]


def test_an_answer_that_waited_for_the_account_to_go_is_refused(headers, db_session):  # noqa: F811
    reasons = []

    def account_goes(db, me):
        remove_account(db, db.get(User, me))
        return True

    def late_answer(db, me):
        with pytest.raises(reading_service.ReadingRefusedError) as refused:
            answering(0)(db, me)
        reasons.append(refused.value.reason)
        return True

    results = race_with_a_reset(db_session, account_goes, "DELETE FROM reading_answers", late_answer)

    assert results == {"first": "ok", "second": True}
    assert reasons == ["no_character"]
    assert (count(db_session, User), count(db_session, ReadingAnswer)) == (0, 0)


def test_a_stored_answer_is_shown_when_a_reset_follows_at_once(headers, db_session):  # noqa: F811
    def run(db, me):
        assert ReadingTextOut.of(answering(0)(db, me)).answered == 1

    with_right_after_commit(db_session, run, reset_progress)

    assert count(db_session, ReadingAnswer) == 0
