from datetime import datetime
from enum import StrEnum

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, ForeignKey, String, Text, false, func
from sqlalchemy import text as sql_text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

PLAYER_MESSAGE_MAX_LENGTH = 500


class MessageRole(StrEnum):
    PLAYER = "player"
    NPC = "npc"


class DialogueMessage(Base):
    """One line of a quest's conversation. The quest_progress row is the dialogue session."""

    __tablename__ = "dialogue_messages"
    __table_args__ = (
        CheckConstraint(
            f"role IN ({', '.join(repr(r.value) for r in MessageRole)})",
            name="ck_dialogue_messages_role",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    quest_progress_id: Mapped[int] = mapped_column(
        ForeignKey("quest_progress.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(6))
    text: Mapped[str] = mapped_column(Text)
    # Set only on player messages: did the NPC understand what the player meant (grammar aside)
    communication_success: Mapped[bool | None] = mapped_column(Boolean)
    # The AI's one-sentence comment on a player message, and the skills it used without a mistake
    # (#120). Empty on NPC lines and on messages from before these columns existed.
    feedback: Mapped[str] = mapped_column(Text, default="", server_default="")
    correctly_used: Mapped[list[str]] = mapped_column(JSON, default=list, server_default=sql_text("'[]'"))
    # The player sent a corrected sentence again to practise it: not counted in any skill score
    practice: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
