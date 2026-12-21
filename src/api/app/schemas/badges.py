from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from app.content.schema import Badge
from app.engines.badges import CriterionType
from app.services.badges import BadgeOverview


class EarnedBadgeOut(BaseModel):
    """A badge the player has just earned, sent with the message or quest that earned it."""

    slug: str
    title: str
    description: str
    icon: str

    @classmethod
    def from_badge(cls, badge: Badge) -> "EarnedBadgeOut":
        return cls(slug=badge.slug, title=badge.title, description=badge.description, icon=badge.icon)


class BadgeOut(EarnedBadgeOut):
    criterion: CriterionType
    earned: bool
    earned_at: datetime | None
    # How far the player is ("3 of 10"); progress is capped at target
    progress: int
    target: int


class StreakOut(BaseModel):
    # Consecutive practice days up to today (or yesterday, if the player has not practised today yet)
    current: int
    longest: int
    practised_today: bool


class WeekDayOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    day: date
    practised: bool
    is_today: bool


class WeeklyGoalOut(BaseModel):
    """This week, Monday to Sunday, against the goal the player chose on the profile (#141)."""

    model_config = ConfigDict(from_attributes=True)

    goal: int
    days: list[WeekDayOut]
    practised_days: int
    # 0 once the goal is reached; practising more never makes it negative
    days_to_go: int
    reached: bool
    # False when fewer days are left this week than the goal still needs
    reachable: bool


class BadgesResponse(BaseModel):
    streak: StreakOut
    # None when the player has no weekly goal
    weekly_goal: WeeklyGoalOut | None
    earned_count: int
    badges: list[BadgeOut]

    @classmethod
    def from_overview(cls, overview: BadgeOverview) -> "BadgesResponse":
        streak = overview.streak
        return cls(
            streak=StreakOut(current=streak.current, longest=streak.longest, practised_today=streak.practised_today),
            weekly_goal=WeeklyGoalOut.model_validate(overview.week) if overview.week else None,
            earned_count=sum(state.earned for state in overview.badges),
            badges=[
                BadgeOut(
                    **EarnedBadgeOut.from_badge(state.badge).model_dump(),
                    criterion=state.badge.criterion.type,
                    earned=state.earned,
                    earned_at=state.earned_at,
                    progress=state.progress,
                    target=state.badge.criterion.threshold,
                )
                for state in overview.badges
            ],
        )
