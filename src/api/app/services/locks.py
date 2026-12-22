"""The lock that writes of one player's game take before anything else."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User


def lock_player(db: Session, user_id: int) -> None:
    """Hold the player's row until the transaction ends (PostgreSQL), so that writes to the same
    player's game run one after the other: starting and completing a quest, quest and chat messages,
    story decisions, badges, opening a chat, review answers, exercise rounds (#176), answers in the
    reading corner (#188), and a reset or account deletion (#121, #139). It covers
    one transaction: work after a commit takes the lock again.

    These writers take this lock FIRST, before any other row of the player. Inserting a row that
    points at the player locks the player's row as well, so a writer that starts with another row
    can deadlock with a reset (tests/test_lock_order.py). SQLite ignores the lock; the writers also
    check the stored state themselves."""
    db.execute(select(User.id).where(User.id == user_id).with_for_update())
