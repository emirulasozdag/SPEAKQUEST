from datetime import date, datetime

from pydantic import BaseModel

from app.engines.categories import SkillCategory
from app.models.player import ExplanationLanguage
from app.engines.learning import (
    LearningTarget,
    MistakeExample,
    ScoreBand,
    SkillScore,
    SkillStatus,
    TargetReason,
    example_sentence,
)

# What each target reason means, in the player's words. The engine only returns the code. The
# sentences describe the skill itself, so they stay true for every place in the ranking, not only
# for the first one.
REASON_MESSAGES = {
    TargetReason.REPEATED_MISTAKE: "You made this mistake several times in your last messages.",
    TargetReason.WEAKEST_SKILL: "This skill needs more practice.",
    TargetReason.NOT_PRACTISED: "You have not practised this skill yet.",
    TargetReason.REVIEW: "This skill looks strong. A quick review keeps it fresh.",
}


class SkillScoreOut(BaseModel):
    category: SkillCategory
    # 0-100, see docs/learning-engine.md
    score: int
    # Where the score started: the level test's result, or the same middle value for everyone
    start_score: int
    from_level_test: bool
    status: SkillStatus
    opportunities: int
    correct_count: int
    error_count: int
    recent_mistakes: int
    repeated: bool
    last_practiced_at: datetime | None

    @classmethod
    def from_score(cls, item: SkillScore) -> "SkillScoreOut":
        return cls(
            category=item.category,
            score=item.score,
            start_score=item.start_score,
            from_level_test=item.from_level_test,
            status=item.status,
            opportunities=item.opportunities,
            correct_count=item.correct_count,
            error_count=item.error_count,
            recent_mistakes=item.recent_mistakes,
            repeated=item.repeated,
            last_practiced_at=item.last_practiced_at,
        )


class ScoreBandOut(BaseModel):
    """The scores (both ends included) a status stands for."""

    status: SkillStatus
    lowest: int
    highest: int

    @classmethod
    def from_band(cls, band: ScoreBand) -> "ScoreBandOut":
        return cls(status=band.status, lowest=band.lowest, highest=band.highest)


class SkillsOut(BaseModel):
    skills: list[SkillScoreOut]
    # What a score means, lowest band first, so the page never repeats the engine's limits
    bands: list[ScoreBandOut]
    # Categories with a repeated mistake, the most recent mistakes first
    repeated_mistakes: list[SkillCategory]


class LearningTargetOut(BaseModel):
    category: SkillCategory
    reason: TargetReason
    # Why, and the player's latest mistake in the skill when the reason is about mistakes (#120)
    message: str
    score: int

    @classmethod
    def from_target(cls, target: LearningTarget, last_mistake: MistakeExample | None = None) -> "LearningTargetOut":
        return cls(
            category=target.category,
            reason=target.reason,
            message=REASON_MESSAGES[target.reason] + example_sentence(target.reason, last_mistake),
            score=target.score,
        )


class RecommendationsOut(BaseModel):
    # The skill the next quest should practise
    target: LearningTargetOut
    # Every skill in the engine's order; the first one is the target
    ranking: list[LearningTargetOut]


class LanguageErrorOut(BaseModel):
    id: int
    category: SkillCategory
    original: str
    corrected: str
    # One short sentence, in the language named by explanation_language (#133)
    explanation: str
    explanation_language: ExplanationLanguage = ExplanationLanguage.TR
    created_at: datetime
    quest_id: int
    quest_title: str


class LanguageErrorsOut(BaseModel):
    errors: list[LanguageErrorOut]
    # All matching mistakes, for paging
    total: int


class TimelineScoreOut(BaseModel):
    category: SkillCategory
    # None until the skill was first practised
    score: int | None


class TimelinePointOut(BaseModel):
    day: date
    scores: list[TimelineScoreOut]


class TimelineOut(BaseModel):
    # One point per day with practice, oldest first (at most the last 30 such days)
    points: list[TimelinePointOut]
