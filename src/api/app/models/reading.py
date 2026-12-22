from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.engines.reading import ANSWER_MAX_CHARS


class ReadingAnswer(Base):
    """The player's answer to one question of a text in the reading corner (#188).

    The first answer counts; it never changes. The texts are content files (app/content/reading/).
    A text is begun with its first answer and read when every question has one, so nothing else is
    stored. Answers never change a skill score, XP, badges or the story.
    """

    __tablename__ = "reading_answers"
    __table_args__ = (
        # Also the index for a player's answers, which are always read by user_id
        UniqueConstraint("user_id", "text_id", "question_id", name="uq_reading_answers_user_question"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    text_id: Mapped[str] = mapped_column(String(40))
    # The question's key (ReadingText.keys)
    question_id: Mapped[str] = mapped_column(String(20))
    answer: Mapped[str] = mapped_column(String(ANSWER_MAX_CHARS))
    correct: Mapped[bool] = mapped_column(Boolean)
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
