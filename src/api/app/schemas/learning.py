from datetime import date, datetime

from typing import Annotated

from pydantic import BaseModel, StringConstraints

from app.engines.categories import SkillCategory
from app.engines.learning import (
    LearningTarget,
    MistakeExample,
    ScoreBand,
    SkillScore,
    SkillStatus,
    TargetReason,
    example_sentence,
)
from app.engines.review import CARDS_PER_DAY, Card, Deck, find_mistake
from app.models.player import ExplanationLanguage
from app.schemas.request import RequestBody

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
    # null for a mistake made in a free chat (#139); quest_title is then "Chat with <NPC>"
    quest_id: int | None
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


# --- Review deck, My words and rule cards (#121) ----------------------------------------------

REVIEW_ANSWER_MAX_LENGTH = 500


def _utf16_length(text: str) -> int:
    """Length as JavaScript counts it (UTF-16 code units), so the page's slice() finds the same place
    even after an emoji in the sentence."""
    return len(text.encode("utf-16-le")) // 2


class ReviewCardOut(BaseModel):
    """A card of today's deck. The correction is not sent: the answer is checked on the server."""

    # The latest mistake behind the card; the answer is sent for this id
    error_id: int
    category: SkillCategory
    # The player's wrong words, and the message they were in
    original: str
    sentence: str
    quest_title: str
    # Where the wrong words are in `sentence` (start, end, in UTF-16 code units as JavaScript counts),
    # found by the same rule as the answer check; null when the AI did not quote them word for word
    mark_start: int | None
    mark_end: int | None
    is_new: bool
    # Correct answers in a row so far
    streak: int

    @classmethod
    def from_card(cls, card: Card) -> "ReviewCardOut":
        mistake = card.mistake
        mark = find_mistake(mistake.sentence, mistake.original)
        if mark:
            mark = tuple(_utf16_length(mistake.sentence[:at]) for at in mark)
        return cls(
            error_id=mistake.error_id,
            category=mistake.category,
            original=mistake.original,
            sentence=mistake.sentence,
            quest_title=mistake.quest_title,
            mark_start=mark[0] if mark else None,
            mark_end=mark[1] if mark else None,
            is_new=card.is_new,
            streak=card.state.streak if card.state else 0,
        )


class ReviewDeckOut(BaseModel):
    # Today's cards in the order to show them
    cards: list[ReviewCardOut]
    answered_today: int
    cards_per_day: int
    # Cards due on a later day, cards over today's limit (they wait for tomorrow), and learned cards
    later: int
    over_limit: int
    learned: int
    next_due_on: date | None

    @classmethod
    def from_deck(cls, deck: Deck) -> "ReviewDeckOut":
        return cls(
            cards=[ReviewCardOut.from_card(card) for card in deck.today],
            answered_today=deck.answered_today,
            cards_per_day=CARDS_PER_DAY,
            later=deck.later,
            over_limit=deck.over_limit,
            learned=deck.learned,
            next_due_on=deck.next_due_on,
        )


class ReviewAnswerIn(RequestBody):
    # Spaces alone are no answer: they would use up the card for the day
    answer: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=REVIEW_ANSWER_MAX_LENGTH)
    ]


class ReviewAnswerOut(BaseModel):
    correct: bool
    category: SkillCategory
    original: str
    corrected: str
    # The player's whole sentence with the mistake corrected; null when it cannot be rebuilt
    corrected_sentence: str | None
    # One short sentence, in the language named by explanation_language (#133)
    explanation: str
    explanation_language: ExplanationLanguage = ExplanationLanguage.TR
    streak: int
    learned: bool
    # The day the card comes back; null once it is learned
    due_on: date | None
    left_today: int


class CultureNoteWordOut(BaseModel):
    phrase: str
    note: str


class QuestWordsOut(BaseModel):
    quest_id: int
    quest_title: str
    chapter: int
    chapter_title: str | None
    location_name: str
    notes: list[CultureNoteWordOut]


class WordsOut(BaseModel):
    # The quests the player has played, in the order they were started
    quests: list[QuestWordsOut]


class RuleExampleOut(BaseModel):
    wrong: str
    right: str


class RuleCardOut(BaseModel):
    category: SkillCategory
    title: str
    rule: str
    # The same rule in Turkish
    rule_tr: str
    examples: list[RuleExampleOut]


class RulesOut(BaseModel):
    # One card per skill
    rules: list[RuleCardOut]
