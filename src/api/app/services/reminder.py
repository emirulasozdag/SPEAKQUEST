"""Loads what the reminder rule (engines/reminder.py) needs for one player."""

from datetime import date, datetime, tzinfo

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.days import UTC, today_in
from app.engines.reminder import Reminder, build_reminder
from app.models.content import QuestTemplate
from app.services.quests import get_active_quest, recommend_quest


def get_reminder(
    db: Session,
    user_id: int,
    last_activity_at: datetime | None,
    today: date | None = None,
    zone: tzinfo = UTC,
) -> Reminder | None:
    """The reminder for a player who has been away, or None.

    The waiting quest is the active one, else the Adaptive Quest Engine's suggestion. Opening
    the dashboard is not activity, so this never changes last_activity_at.
    """
    today = today or today_in(zone)
    # Look the quest up only when the rule says a reminder is due
    if build_reminder(last_activity_at, today, zone=zone) is None:
        return None
    active = get_active_quest(db, user_id)
    if active is not None:
        return build_reminder(last_activity_at, today, active.quest.npc.name, active.quest.title, zone)
    suggestion = recommend_quest(db, user_id)
    if suggestion is not None:
        quest = db.scalar(
            select(QuestTemplate).where(QuestTemplate.slug == suggestion.slug).options(selectinload(QuestTemplate.npc))
        )
        return build_reminder(last_activity_at, today, quest.npc.name, suggestion.title, zone)
    return build_reminder(last_activity_at, today, zone=zone)
