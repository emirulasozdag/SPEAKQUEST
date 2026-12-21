from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.engines.categories import SkillCategory
from app.models.player import DEFAULT_EXPLANATION_LANGUAGE, ExplanationLanguage


def _one_of(column: str, values: type[StrEnum]) -> str:
    return f"{column} IN ({', '.join(repr(value.value) for value in values)})"


class ObservationResult(StrEnum):
    CORRECT = "correct"
    INCORRECT = "incorrect"


class LanguageError(Base):
    """One mistake the AI found in a player message. Written only by the Learning Engine."""

    __tablename__ = "language_errors"
    __table_args__ = (
        CheckConstraint(_one_of("category", SkillCategory), name="ck_language_errors_category"),
        CheckConstraint(
            _one_of("explanation_language", ExplanationLanguage), name="ck_language_errors_explanation_language"
        ),
        Index("ix_language_errors_user_category", "user_id", "category"),
        # PostgreSQL does not index foreign keys by itself: corrections are read by message, and
        # deleting a message (account deletion) must find its rows without a full table scan
        Index("ix_language_errors_message_id", "message_id"),
        # SQLite would give a deleted row's id to the next new row; a review answer read before a
        # game reset could then match a new mistake (services/review.py). PostgreSQL never reuses ids.
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    message_id: Mapped[int] = mapped_column(ForeignKey("dialogue_messages.id", ondelete="CASCADE"))
    category: Mapped[str] = mapped_column(String(30))
    original: Mapped[str] = mapped_column(Text)
    corrected: Mapped[str] = mapped_column(Text)
    # One short sentence, in the language the player had chosen when the AI wrote it (#133)
    explanation: Mapped[str] = mapped_column(Text)
    # Stored with the mistake, so changing the setting later never mislabels an old explanation
    explanation_language: Mapped[str] = mapped_column(
        String(2), default=DEFAULT_EXPLANATION_LANGUAGE.value, server_default=DEFAULT_EXPLANATION_LANGUAGE.value
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PlacementSkill(Base):
    """The player's level test result in one skill: where the skill's score starts (#120).

    Written only while the skill has not been practised yet (services/placement.py), so taking the
    test again never changes a score the player's own messages have already earned.
    """

    __tablename__ = "placement_skills"
    __table_args__ = (
        CheckConstraint(_one_of("category", SkillCategory), name="ck_placement_skills_category"),
        CheckConstraint("total > 0 AND correct BETWEEN 0 AND total", name="ck_placement_skills_correct"),
        UniqueConstraint("user_id", "category", name="uq_placement_skills_user_category"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    category: Mapped[str] = mapped_column(String(30))
    correct: Mapped[int] = mapped_column(SmallInteger)
    total: Mapped[int] = mapped_column(SmallInteger)
    taken_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SkillObservation(Base):
    """A message gave the player a chance to use a skill, and they got it right or wrong.

    One row per category per message; a message that never touched a skill has no row for it,
    so a sentence without a past tense does not change the Past Simple score (#16).
    """

    __tablename__ = "skill_observations"
    __table_args__ = (
        CheckConstraint(_one_of("category", SkillCategory), name="ck_skill_observations_category"),
        CheckConstraint(_one_of("result", ObservationResult), name="ck_skill_observations_result"),
        Index("ix_skill_observations_user_category_created", "user_id", "category", "created_at"),
        Index("ix_skill_observations_message_id", "message_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    message_id: Mapped[int] = mapped_column(ForeignKey("dialogue_messages.id", ondelete="CASCADE"))
    category: Mapped[str] = mapped_column(String(30))
    result: Mapped[str] = mapped_column(String(9))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReviewCard(Base):
    """Where one card of the player's review deck stands (#121, engines/review.py).

    A card is a distinct mistake of the player, found by its key (category and the normalized
    wrong and corrected words); the mistakes themselves stay in language_errors. A row is written
    the first time the card is answered, so a card never reviewed has none. Reviews never change
    a skill score.
    """

    __tablename__ = "review_cards"
    __table_args__ = (
        CheckConstraint(
            "streak >= 0 AND reviews >= 1 AND correct_reviews BETWEEN 0 AND reviews",
            name="ck_review_cards_counts",
        ),
        UniqueConstraint("user_id", "card_key", name="uq_review_cards_user_key"),
        # As for language_errors: ids are never given again, also on SQLite
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    card_key: Mapped[str] = mapped_column(String(300))
    # Correct answers in a row since the last wrong one
    streak: Mapped[int] = mapped_column(SmallInteger)
    # The player's own day the card comes back; null once the card is learned
    due_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_reviewed_on: Mapped[date] = mapped_column(Date)
    reviews: Mapped[int] = mapped_column(Integer)
    correct_reviews: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
