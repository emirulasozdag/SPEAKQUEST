from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.engines.categories import SkillCategory
from app.engines.free_chat import MAX_CHAT_MESSAGES
from app.models.content import Npc


class FreeChatStatus(StrEnum):
    ACTIVE = "active"
    FINISHED = "finished"


def _one_of(column: str, values: type[StrEnum]) -> str:
    return f"{column} IN ({', '.join(repr(value.value) for value in values)})"


class FreeChat(Base):
    """One free chat of one player with one NPC (#139): no quest, goals, XP, trust or decisions.

    Its messages are dialogue_messages rows with free_chat_id set, so corrections, skill scores and
    the "say it more simply" help work exactly as in quests.
    """

    __tablename__ = "free_chats"
    __table_args__ = (
        CheckConstraint(_one_of("status", FreeChatStatus), name="ck_free_chats_status"),
        CheckConstraint(_one_of("topic", SkillCategory), name="ck_free_chats_topic"),
        CheckConstraint(f"player_messages BETWEEN 0 AND {MAX_CHAT_MESSAGES}", name="ck_free_chats_player_messages"),
        # One open chat per player, decided by the database even for two requests at the same moment
        Index(
            "uq_free_chats_one_active_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
        # The chats of a player are listed newest first
        Index("ix_free_chats_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    npc_id: Mapped[int] = mapped_column(ForeignKey("npcs.id"))
    # The skill the NPC brings up (engines.learning.choose_practice_focus, or the player's choice)
    topic: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(10))
    # Player messages so far; the chat ends after engines.free_chat.MAX_CHAT_MESSAGES
    player_messages: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    npc: Mapped[Npc] = relationship()
