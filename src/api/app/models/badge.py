from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PlayerBadge(Base):
    """A badge one player has earned (#93). Each badge is earned once: the unique constraint keeps
    two requests that finish at the same moment from storing it twice."""

    __tablename__ = "player_badges"
    __table_args__ = (UniqueConstraint("user_id", "badge_slug", name="uq_player_badges_user_badge"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # The slug in app/content/badges.json; the catalog lives in the file, not in the database
    badge_slug: Mapped[str] = mapped_column(String(40))
    earned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
