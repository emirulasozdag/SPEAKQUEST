"""Reminder rule: when a player who has stopped playing gets a nudge, and what it says.

Pure functions over values, so tests can fix the date. services/reminder.py loads the values.
The day count is calendar days in UTC, not 24-hour periods: playing at 23:30 and coming back
at 00:30 the next day is one day away.
"""

from dataclasses import dataclass
from datetime import date, datetime, timezone

# A reminder starts at this many full days without a quest or message
REMINDER_AFTER_DAYS = 3


@dataclass(frozen=True)
class Reminder:
    days_away: int
    # The NPC and quest that are waiting; both None for the generic message
    npc_name: str | None
    quest_title: str | None
    message: str


def days_away(last_activity: datetime, today: date) -> int:
    """Full UTC calendar days between the day of the last activity and today (never negative)."""
    if last_activity.tzinfo is None:
        last_activity = last_activity.replace(tzinfo=timezone.utc)
    return max(0, (today - last_activity.astimezone(timezone.utc).date()).days)


def day_count_text(days: int) -> str:
    return f"{days} day" if days == 1 else f"{days} days"


def build_reminder(
    last_activity: datetime | None,
    today: date,
    npc_name: str | None = None,
    quest_title: str | None = None,
) -> Reminder | None:
    """The reminder for this player, or None when they played recently or never played.

    The message comes from the NPC whose quest is waiting; without one it is a general nudge.
    """
    if last_activity is None:
        return None
    away = days_away(last_activity, today)
    if away < REMINDER_AFTER_DAYS:
        return None
    count = day_count_text(away)
    if quest_title and npc_name:
        message = f"{npc_name} hasn't seen you for {count}. {quest_title} is waiting for you."
    elif quest_title:
        message = f"{quest_title} is waiting for you. You haven't practised for {count}."
    else:
        npc_name = quest_title = None
        message = f"You haven't practised for {count}. A few messages today will keep your English warm."
    return Reminder(away, npc_name, quest_title, message)
