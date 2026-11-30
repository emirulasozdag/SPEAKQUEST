"""The level test (#95): scores the answers and suggests A2 or B1. Pure rules, no database, no AI.

The rule, in the order it is checked:
- 8 or more of the 10 questions right: B1.
- 5 or fewer right: A2.
- 6 or 7 right is a borderline result. If the writing task was checked, it decides: writing at B1
  or above gives B1, below B1 gives A2. Without a checked text, B1 needs 7 right including at least
  3 of the 5 B1 questions; otherwise A2.
The result is only a suggestion: the player still chooses the level on the character form.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from app.engines.categories import SkillCategory
from app.models.player import EnglishLevel

CLEAR_B1 = 8
CLEAR_A2 = 5
B1_QUESTIONS_FOR_BORDERLINE = 3

# What the AI may say about the writing task; the game only knows A2 and B1
WritingLevel = Literal["A1", "A2", "B1", "B2", "C1"]
WRITING_AT_B1_OR_ABOVE = frozenset({"B1", "B2", "C1"})


@dataclass(frozen=True)
class ScoredQuestion:
    """A question as the scoring needs it: which skill and level it tests, and the right option."""

    id: str
    skill: SkillCategory
    level: EnglishLevel
    answer: int


@dataclass(frozen=True)
class SkillResult:
    skill: SkillCategory
    correct: int
    total: int


@dataclass(frozen=True)
class PlacementResult:
    suggested_level: EnglishLevel
    correct: int
    total: int
    b1_correct: int
    skills: tuple[SkillResult, ...]
    # Set when the writing task was checked; None when it was skipped or could not be checked
    writing_level: WritingLevel | None
    # One plain English sentence for the player
    reason: str


def score_placement(
    questions: Sequence[ScoredQuestion],
    answers: Mapping[str, int],
    writing_level: WritingLevel | None = None,
) -> PlacementResult:
    """Score the answers; a question without an answer counts as wrong."""
    right = {question.id for question in questions if answers.get(question.id) == question.answer}
    correct = len(right)
    b1_correct = sum(1 for q in questions if q.level == EnglishLevel.B1 and q.id in right)
    level, reason = _suggest(correct, len(questions), b1_correct, writing_level)
    return PlacementResult(
        suggested_level=level,
        correct=correct,
        total=len(questions),
        b1_correct=b1_correct,
        skills=_by_skill(questions, right),
        writing_level=writing_level,
        reason=reason,
    )


def _suggest(
    correct: int, total: int, b1_correct: int, writing_level: WritingLevel | None
) -> tuple[EnglishLevel, str]:
    score = f"You got {correct} of {total} questions right"
    if correct >= CLEAR_B1:
        return EnglishLevel.B1, f"{score}, so B1 conversations should suit you."
    if correct <= CLEAR_A2:
        return EnglishLevel.A2, f"{score}, so simpler A2 conversations are a good start."
    if writing_level is not None:
        if writing_level in WRITING_AT_B1_OR_ABOVE:
            return EnglishLevel.B1, f"{score} and your writing looks like B1, so B1 should suit you."
        return EnglishLevel.A2, f"{score} and your writing looks like {writing_level}, so A2 is a good start."
    if correct == CLEAR_B1 - 1 and b1_correct >= B1_QUESTIONS_FOR_BORDERLINE:
        return EnglishLevel.B1, f"{score}, including most of the harder ones, so B1 should suit you."
    return EnglishLevel.A2, f"{score}. A2 is a safe start, and you can change your level later in your profile."


def _by_skill(questions: Sequence[ScoredQuestion], right: set[str]) -> tuple[SkillResult, ...]:
    results = []
    for skill in SkillCategory:
        asked = [question for question in questions if question.skill == skill]
        if asked:
            results.append(SkillResult(skill, sum(1 for q in asked if q.id in right), len(asked)))
    return tuple(results)
