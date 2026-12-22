"""The migration that adds the exercise workshop's tables (#176), run for real on PostgreSQL.

CI checks the structure (one head, upgrade / check / downgrade); this test checks the rules the
database keeps by itself. It needs a PostgreSQL database that only tests use (TEST_DATABASE_URL)
and is skipped without one.
"""

import pytest
from sqlalchemy.exc import IntegrityError

from tests.test_migration_explanation_language import TEST_DATABASE_URL, alembic, engine  # noqa: F401
from tests.test_migration_free_chats import one, run

BEFORE = "f1b6d83e5a27"  # the head before this migration
THIS = "a9c4e7d15b38"

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL.startswith("postgresql"), reason="needs TEST_DATABASE_URL pointing at PostgreSQL"
)

NEW_ROUND = (
    "INSERT INTO exercise_rounds (user_id, category, level, status, exercise_ids, shuffle_key) "
    "VALUES (:u, :c, :l, :s, '[\"ps_a1_01\"]', 'secret') RETURNING id"
)
NEW_ANSWER = (
    "INSERT INTO exercise_answers (user_id, round_id, exercise_id, answer, correct) "
    "VALUES (:u, :r, 'ps_a1_01', 'is', true) RETURNING id"
)


def new_round(engine, user: int, category="present_simple", level="A1", status="active") -> int:  # noqa: F811
    return one(engine, NEW_ROUND, u=user, c=category, l=level, s=status)


def test_the_tables_keep_their_rules_and_go_away_again(engine):  # noqa: F811
    alembic("upgrade", BEFORE)
    user = one(engine, "INSERT INTO users (email, password_hash) VALUES ('old@example.com', 'x') RETURNING id")
    alembic("upgrade", THIS)

    round_id = new_round(engine, user)
    one(engine, NEW_ANSWER, u=user, r=round_id)
    # A second open round, a second answer to the same exercise and values the game does not have
    with pytest.raises(IntegrityError, match="uq_exercise_rounds_one_active_per_user"):
        new_round(engine, user)
    with pytest.raises(IntegrityError, match="uq_exercise_answers_round_exercise"):
        one(engine, NEW_ANSWER, u=user, r=round_id)
    for wrong in ({"category": "cooking"}, {"level": "C1"}, {"status": "paused"}):
        with pytest.raises(IntegrityError, match=f"ck_exercise_rounds_{next(iter(wrong))}"):
            new_round(engine, user, **({"status": "finished"} | wrong))
    # An answer of one player in the round of another
    other = one(engine, "INSERT INTO users (email, password_hash) VALUES ('new@example.com', 'x') RETURNING id")
    with pytest.raises(IntegrityError, match="fk_exercise_answers_round_user"):
        one(engine, NEW_ANSWER.replace("ps_a1_01", "ps_a1_02"), u=other, r=round_id)
    # Finished rounds are not limited
    assert new_round(engine, user, status="finished") != new_round(engine, user, status="finished")

    # The rows go with their round, and with the account
    run(engine, "DELETE FROM exercise_rounds WHERE id = :r", r=round_id)
    assert one(engine, "SELECT count(*) FROM exercise_answers") == 0
    one(engine, NEW_ANSWER, u=user, r=new_round(engine, user))
    run(engine, "DELETE FROM users WHERE id = :u", u=user)
    assert one(engine, "SELECT (SELECT count(*) FROM exercise_rounds) + (SELECT count(*) FROM exercise_answers)") == 0

    alembic("downgrade", BEFORE)
    assert one(engine, "SELECT to_regclass('exercise_rounds') IS NULL AND to_regclass('exercise_answers') IS NULL")
