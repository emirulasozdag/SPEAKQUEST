"""The migration that adds the reading corner's table (#188), run for real on PostgreSQL."""

import pytest
from sqlalchemy.exc import IntegrityError

from tests.test_migration_explanation_language import TEST_DATABASE_URL, alembic, engine  # noqa: F401
from tests.test_migration_free_chats import one, run

BEFORE = "a9c4e7d15b38"  # the head before this migration
THIS = "c5d2f7a81e36"

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL.startswith("postgresql"), reason="needs TEST_DATABASE_URL pointing at PostgreSQL"
)

NEW_USER = "INSERT INTO users (email, password_hash) VALUES (:e, 'x') RETURNING id"
NEW_ANSWER = (
    "INSERT INTO reading_answers (user_id, text_id, question_id, answer, correct) "
    "VALUES (:u, 'a1_lost_cat', :q, 'true', true) RETURNING id"
)


def test_the_table_keeps_its_rules_and_goes_away_again(engine):  # noqa: F811
    alembic("upgrade", BEFORE)
    user = one(engine, NEW_USER, e="old@example.com")
    alembic("upgrade", THIS)

    one(engine, NEW_ANSWER, u=user, q="q1.abcdef12")
    with pytest.raises(IntegrityError, match="uq_reading_answers_user_question"):
        one(engine, NEW_ANSWER, u=user, q="q1.abcdef12")
    # Another question, and the same question of another player
    one(engine, NEW_ANSWER, u=user, q="q2.abcdef12")
    other = one(engine, NEW_USER, e="new@example.com")
    one(engine, NEW_ANSWER, u=other, q="q1.abcdef12")

    # The answers go with the account
    run(engine, "DELETE FROM users WHERE id = :u", u=user)
    assert one(engine, "SELECT count(*) FROM reading_answers") == 1

    alembic("downgrade", BEFORE)
    assert one(engine, "SELECT to_regclass('reading_answers') IS NULL")
    assert one(engine, "SELECT count(*) FROM users") == 1
