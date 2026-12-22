from datetime import datetime
from enum import StrEnum

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, false, func
from sqlalchemy import text as sql_text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

PLAYER_MESSAGE_MAX_LENGTH = 500


class MessageRole(StrEnum):
    PLAYER = "player"
    NPC = "npc"


class HelpKind(StrEnum):
    """What the player asked for when they did not understand an NPC line (#137)."""

    SIMPLER = "simpler"
    TURKISH = "turkish"


class DialogueMessage(Base):
    """One line of a conversation. The conversation is a quest (its quest_progress row) or a free
    chat (#139); every message belongs to exactly one of them, and through it to one player."""

    __tablename__ = "dialogue_messages"
    __table_args__ = (
        CheckConstraint(
            f"role IN ({', '.join(repr(r.value) for r in MessageRole)})",
            name="ck_dialogue_messages_role",
        ),
        CheckConstraint(
            "(quest_progress_id IS NULL) <> (free_chat_id IS NULL)",
            name="ck_dialogue_messages_one_conversation",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    quest_progress_id: Mapped[int | None] = mapped_column(
        ForeignKey("quest_progress.id", ondelete="CASCADE"), index=True
    )
    free_chat_id: Mapped[int | None] = mapped_column(
        ForeignKey("free_chats.id", ondelete="CASCADE", name="fk_dialogue_messages_free_chat_id"), index=True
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
    # Only on the NPC's line in a quest: what it did when the Story Engine accepted an action, e.g.
    # "Alex smiles." (#123), and the trust that added
    reaction: Mapped[str | None] = mapped_column(Text)
    trust_change: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MessageHelp(Base):
    """An NPC line said more simply or in Turkish, for a player who did not understand it (#137).

    Stored once per line and kind, so asking again never calls the AI again. Only a reading aid:
    no score, trust or quest objective depends on it.
    """

    __tablename__ = "message_helps"
    __table_args__ = (
        CheckConstraint(f"kind IN ({', '.join(repr(k.value) for k in HelpKind)})", name="ck_message_helps_kind"),
        UniqueConstraint("message_id", "kind", name="uq_message_helps_message_kind"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("dialogue_messages.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(10))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
