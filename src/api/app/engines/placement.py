"""The level test (#95, #113): scores the answers and suggests A1, A2, B1 or B2. Pure rules, no
database, no AI.

The 16 questions: every skill once at A2 and once at B1, plus 3 at A1 and 3 at B2. The rule, in the
order it is checked (out of 16):
- 14 or more right, with at least 2 of the 3 B2 questions: B2.
- 12 or 13 right with at least 2 of the B2 questions is borderline B1/B2: writing at B2 or above
  gives B2, otherwise B1.
- 11 or more right: B1.
- 9 or 10 right is borderline A2/B1: writing at B1 or above gives B1, below B1 gives A2. Without a
  checked text, B1 needs 10 right including at least 3 of the 5 B1 questions; otherwise A2.
- 7 or 8 right: A2.
- 5 or 6 right is borderline A1/A2: writing at A2 or above gives A2, A1 writing gives A1. Without a
  checked text, A2 needs all 3 A1 questions right; otherwise A1.
- 4 or fewer right: A1.
The AI may rate the writing A1 to C1; C1 counts as B2, the highest level the game has. The result is
only a suggestion: the player still chooses the level on the character form.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from app.engines.categories import SkillCategory
from app.models.player import EnglishLevel

CLEAR_B2 = 14
BORDERLINE_B2 = 12
B2_QUESTIONS_FOR_B2 = 2
CLEAR_B1 = 11
BORDERLINE_B1 = 9
B1_QUESTIONS_FOR_BORDERLINE = 3
CLEAR_A2 = 7
BORDERLINE_A2 = 5
A1_QUESTIONS_FOR_A2 = 3

# What the AI may say about the writing task; the game's levels go from A1 to B2
WritingLevel = Literal["A1", "A2", "B1", "B2", "C1"]
_LEVELS = list(EnglishLevel)


def writing_as_game_level(writing_level: WritingLevel) -> EnglishLevel:
    """The AI's estimate as one of the game's levels: C1 counts as B2."""
    return EnglishLevel.B2 if writing_level == "C1" else EnglishLevel(writing_level)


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
    a1_correct: int
    b1_correct: int
    b2_correct: int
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

    def right_at(level: EnglishLevel) -> int:
        return sum(1 for q in questions if q.level == level and q.id in right)

    correct = len(right)
    a1_correct, b1_correct, b2_correct = right_at(EnglishLevel.A1), right_at(EnglishLevel.B1), right_at(EnglishLevel.B2)
    level, reason = _suggest(correct, len(questions), a1_correct, b1_correct, b2_correct, writing_level)
    # The page shows the writing's level too: say why it is not the suggestion
    if writing_level is not None and writing_as_game_level(writing_level) != level and "your writing" not in reason:
        reason += f" Your writing looks like {writing_level}, but your answers to the questions decide here."
    return PlacementResult(
        suggested_level=level,
        correct=correct,
        total=len(questions),
        a1_correct=a1_correct,
        b1_correct=b1_correct,
        b2_correct=b2_correct,
        skills=_by_skill(questions, right),
        writing_level=writing_level,
        reason=reason,
    )


def _suggest(
    correct: int,
    total: int,
    a1_correct: int,
    b1_correct: int,
    b2_correct: int,
    writing_level: WritingLevel | None,
) -> tuple[EnglishLevel, str]:
    score = f"You got {correct} of {total} questions right"
    writing = writing_as_game_level(writing_level) if writing_level is not None else None

    def writing_at_least(level: EnglishLevel) -> bool:
        return writing is not None and _LEVELS.index(writing) >= _LEVELS.index(level)

    def by_writing(level: EnglishLevel) -> str:
        return f"{score} and your writing looks like {writing_level}, so {level} should suit you."

    if correct >= CLEAR_B2 and b2_correct >= B2_QUESTIONS_FOR_B2:
        return EnglishLevel.B2, f"{score}, including the hardest ones, so B2 conversations should suit you."
    if correct >= BORDERLINE_B2 and b2_correct >= B2_QUESTIONS_FOR_B2:
        if writing_at_least(EnglishLevel.B2):
            return EnglishLevel.B2, by_writing(EnglishLevel.B2)
        if writing is not None:
            return EnglishLevel.B1, by_writing(EnglishLevel.B1)
        return EnglishLevel.B1, f"{score}, so B1 conversations should suit you. You can try B2 later in your profile."
    if correct >= CLEAR_B1:
        return EnglishLevel.B1, f"{score}, so B1 conversations should suit you."
    if correct >= BORDERLINE_B1:
        if writing is not None:
            level = EnglishLevel.B1 if writing_at_least(EnglishLevel.B1) else EnglishLevel.A2
            return level, by_writing(level)
        if correct == CLEAR_B1 - 1 and b1_correct >= B1_QUESTIONS_FOR_BORDERLINE:
            return EnglishLevel.B1, f"{score}, including most of the B1 ones, so B1 should suit you."
        return EnglishLevel.A2, f"{score}. A2 is a safe start, and you can change your level later in your profile."
    if correct >= CLEAR_A2:
        return EnglishLevel.A2, f"{score}, so A2 conversations are a good start."
    if correct >= BORDERLINE_A2:
        if writing is not None:
            level = EnglishLevel.A2 if writing_at_least(EnglishLevel.A2) else EnglishLevel.A1
            return level, by_writing(level)
        if a1_correct >= A1_QUESTIONS_FOR_A2:
            return EnglishLevel.A2, f"{score}, including all the easiest ones, so A2 is a good start."
        return EnglishLevel.A1, f"{score}. A1 is a safe start, and you can change your level later in your profile."
    return EnglishLevel.A1, f"{score}, so simple A1 conversations are a good start."


def _by_skill(questions: Sequence[ScoredQuestion], right: set[str]) -> tuple[SkillResult, ...]:
    results = []
    for skill in SkillCategory:
        asked = [question for question in questions if question.skill == skill]
        if asked:
            results.append(SkillResult(skill, sum(1 for q in asked if q.id in right), len(asked)))
    return tuple(results)
