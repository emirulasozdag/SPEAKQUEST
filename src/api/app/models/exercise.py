import secrets
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.engines.categories import SkillCategory
from app.engines.exercises import ANSWER_MAX_CHARS
from app.models.player import EnglishLevel


class RoundStatus(StrEnum):
    ACTIVE = "active"
    FINISHED = "finished"


def _one_of(column: str, values: type[StrEnum]) -> str:
    return f"{column} IN ({', '.join(repr(value.value) for value in values)})"


class ExerciseRound(Base):
    """One round of the exercise workshop (#176): a few exercises on one skill at one level.

    The exercises themselves are content files (app/content/exercises/), so the row keeps their keys.
    Rounds never change a skill score, XP, badges or the story.
    """

    __tablename__ = "exercise_rounds"
    __table_args__ = (
        CheckConstraint(_one_of("status", RoundStatus), name="ck_exercise_rounds_status"),
        CheckConstraint(_one_of("category", SkillCategory), name="ck_exercise_rounds_category"),
        CheckConstraint(_one_of("level", EnglishLevel), name="ck_exercise_rounds_level"),
        # One open round per player, decided by the database even for two requests at the same moment
        Index(
            "uq_exercise_rounds_one_active_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
        Index("ix_exercise_rounds_user_id", "user_id"),
        # For the answers: they belong to a round and to its player
        UniqueConstraint("id", "user_id", name="uq_exercise_rounds_id_user"),
        # An id is never given again after a reset, also on SQLite, so an old request finds no new round
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    category: Mapped[str] = mapped_column(String(30))
    level: Mapped[str] = mapped_column(String(2))
    status: Mapped[str] = mapped_column(String(10))
    # The keys of the round's exercises (_ExerciseBase.key), in the order they are shown
    exercise_ids: Mapped[list[str]] = mapped_column(JSON)
    # Decides how options and words are mixed. A secret: the right answer could be worked out from
    # it, so it is never sent to the page or exported.
    shuffle_key: Mapped[str] = mapped_column(String(32), default=lambda: secrets.token_hex(16))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ExerciseAnswer(Base):
    """The player's answer to one exercise of a round. The first answer counts; it never changes."""

    __tablename__ = "exercise_answers"
    __table_args__ = (
        UniqueConstraint("round_id", "exercise_id", name="uq_exercise_answers_round_exercise"),
        # Both columns: nobody can have an answer in the round of another player
        ForeignKeyConstraint(
            ["round_id", "user_id"],
            ["exercise_rounds.id", "exercise_rounds.user_id"],
            name="fk_exercise_answers_round_user",
            ondelete="CASCADE",
        ),
        # The latest answer to each exercise decides what a new round shows (engines/exercises.py)
        Index("ix_exercise_answers_user_exercise", "user_id", "exercise_id"),
        # Ids are the order of the answers, so one is never given again, also on SQLite
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    round_id: Mapped[int]
    # The key of the exercise (_ExerciseBase.key)
    exercise_id: Mapped[str] = mapped_column(String(40))
    answer: Mapped[str] = mapped_column(String(ANSWER_MAX_CHARS))
    correct: Mapped[bool] = mapped_column(Boolean)
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
