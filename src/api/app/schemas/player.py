from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, computed_field, field_validator

from app.engines.categories import SkillCategory
from app.engines.learning import SkillStatus
from app.engines.progression import progress_in_level
from app.models.player import (
    AVATAR_COUNT,
    CHARACTER_NAME_MAX_LENGTH,
    EnglishLevel,
    ExplanationLanguage,
    LearningGoal,
    WeeklyGoal,
)
from app.schemas.request import RequestBody, require_visible

CharacterName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=CHARACTER_NAME_MAX_LENGTH)
]
# strict=True so values like "2" or true are rejected instead of being turned into a number
Avatar = Annotated[int, Field(strict=True, ge=1, le=AVATAR_COUNT)]


class ProfileUpdateRequest(RequestBody):
    # Unknown fields such as xp or level are rejected: only the backend changes them
    model_config = ConfigDict(extra="forbid")

    character_name: CharacterName
    avatar: Avatar
    english_level: EnglishLevel
    learning_goal: LearningGoal
    # Left out: a new character explains in Turkish and an existing one keeps its choice (#133)
    explanation_language: ExplanationLanguage | None = None
    # Left out: the saved goal stays. An explicit null removes it, because "no goal" is a choice (#141)
    weekly_goal: WeeklyGoal | None = None

    @field_validator("character_name")
    @classmethod
    def can_be_seen(cls, value: str) -> str:
        return require_visible(value, "Give your character a name you can see.")


class ProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    character_name: str
    avatar: int
    english_level: EnglishLevel
    learning_goal: LearningGoal
    explanation_language: ExplanationLanguage
    # Practice days a week; None when the player has no weekly goal
    weekly_goal: WeeklyGoal | None
    xp: int
    level: int
    created_at: datetime
    updated_at: datetime

    # For the XP bar: worked out by the progression rules, so the client never calculates levels
    @computed_field
    @property
    def xp_into_level(self) -> int:
        return progress_in_level(self.xp).xp_into_level

    @computed_field
    @property
    def xp_needed_for_next(self) -> int | None:
        """XP between this level and the next; None at the highest level."""
        return progress_in_level(self.xp).xp_needed_for_next


class WeakestSkillOut(BaseModel):
    category: SkillCategory
    # 0-100 from the Learning Engine (docs/learning-engine.md)
    score: int
    status: SkillStatus


class ReminderOut(BaseModel):
    """A nudge for a player who has not played for a few days, in the waiting NPC's voice."""

    days_away: int
    npc_name: str | None
    quest_title: str | None
    message: str


class ProgressResponse(BaseModel):
    """A short summary of the player's progress, for the dashboard and the progress page."""

    level: int
    xp: int
    xp_into_level: int
    # None at the highest level
    xp_needed_for_next: int | None
    completed_quests: int
    total_quests: int
    # The latest quest start, quest completion or message; None before the first quest
    last_activity_at: datetime | None
    # The practised skill with the lowest score; None until the player has practised one
    weakest_skill: WeakestSkillOut | None
    # Set when the last activity is REMINDER_AFTER_DAYS or more of the player's days ago; else None
    reminder: ReminderOut | None
