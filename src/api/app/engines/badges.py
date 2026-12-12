"""Badges and the daily streak (#93): pure rules, no database.

The service (services/badges.py) collects a player's numbers into PlayerStats; these functions
decide which badges they have earned and how long their streak is. Badges never pay XP, so the
quest XP rules stay the only source of levels.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum


class CriterionType(StrEnum):
    """What a badge counts. Each one maps to one field of PlayerStats."""

    MESSAGES_SENT = "messages_sent"
    # Understood by the NPC and without a single detected mistake; practice messages (#120) do not count
    CLEAN_MESSAGES = "clean_messages"
    QUESTS_COMPLETED = "quests_completed"
    # The longest run of consecutive practice days, so a streak badge stays earned after a break
    STREAK_DAYS = "streak_days"
    # The highest trust any one NPC has in the player
    NPC_TRUST = "npc_trust"
    # 1 once the story has reached an ending, else 0
    ENDING_REACHED = "ending_reached"


@dataclass(frozen=True)
class Streak:
    current: int
    longest: int
    practised_today: bool


@dataclass(frozen=True)
class PlayerStats:
    messages_sent: int = 0
    clean_messages: int = 0
    quests_completed: int = 0
    streak: Streak = Streak(0, 0, False)
    best_npc_trust: int = 0
    ending_reached: bool = False

    def value(self, criterion: CriterionType) -> int:
        match criterion:
            case CriterionType.MESSAGES_SENT:
                return self.messages_sent
            case CriterionType.CLEAN_MESSAGES:
                return self.clean_messages
            case CriterionType.QUESTS_COMPLETED:
                return self.quests_completed
            case CriterionType.STREAK_DAYS:
                return self.streak.longest
            case CriterionType.NPC_TRUST:
                return self.best_npc_trust
            case CriterionType.ENDING_REACHED:
                return int(self.ending_reached)
        raise ValueError(f"unknown criterion {criterion!r}")


def streak_of(days: Iterable[date], today: date) -> Streak:
    """The current and the longest run of consecutive practice days.

    A streak is still alive on a day the player has not practised yet: it only breaks when a whole
    day passes without practice. So practising yesterday keeps the current streak until tonight.
    """
    practised = set(days)
    longest = run = 0
    previous: date | None = None
    for day in sorted(practised):
        run = run + 1 if previous is not None and day - previous == timedelta(days=1) else 1
        longest = max(longest, run)
        previous = day

    practised_today = today in practised
    day = today if practised_today else today - timedelta(days=1)
    current = 0
    while day in practised:
        current += 1
        day -= timedelta(days=1)
    return Streak(current=current, longest=longest, practised_today=practised_today)


def progress_towards(stats: PlayerStats, criterion: CriterionType, threshold: int) -> int:
    """How far the player is, capped at the threshold so the UI can show "3 / 10"."""
    return min(stats.value(criterion), threshold)


def is_earned(stats: PlayerStats, criterion: CriterionType, threshold: int) -> bool:
    return stats.value(criterion) >= threshold
