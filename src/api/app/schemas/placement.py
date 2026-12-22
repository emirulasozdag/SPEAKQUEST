from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.content.schema import PlacementTest
from app.engines.categories import SkillCategory
from app.engines.placement import WritingLevel
from app.models.player import EnglishLevel
from app.schemas.request import RequestBody
from app.services.placement import PlacementOutcome

# Generous upper bound for the request; the content file sets the real limit shown to the player
MAX_WRITING_REQUEST_CHARS = 1000


class QuestionOut(BaseModel):
    """A test question as the player sees it: never the answer, never the level it tests."""

    id: str
    skill: SkillCategory
    prompt: str
    options: list[str]


class WritingTaskOut(BaseModel):
    prompt: str
    min_words: int
    max_chars: int


class PlacementTestOut(BaseModel):
    questions: list[QuestionOut]
    writing_task: WritingTaskOut

    @classmethod
    def from_test(cls, test: PlacementTest) -> "PlacementTestOut":
        task = test.writing_task
        return cls(
            questions=[QuestionOut(id=q.id, skill=q.skill, prompt=q.prompt, options=list(q.options)) for q in test.questions],
            writing_task=WritingTaskOut(prompt=task.prompt, min_words=task.min_words, max_chars=task.max_chars),
        )


class PlacementSubmitRequest(RequestBody):
    model_config = ConfigDict(extra="forbid")

    # question id -> index of the chosen option; a missing question counts as wrong
    answers: dict[Annotated[str, StringConstraints(max_length=60)], int] = Field(max_length=50)
    writing: Annotated[str, StringConstraints(max_length=MAX_WRITING_REQUEST_CHARS)] | None = None


class SkillResultOut(BaseModel):
    skill: SkillCategory
    correct: int
    total: int


class WritingCorrectionOut(BaseModel):
    original: str
    corrected: str


class WritingResultOut(BaseModel):
    level: WritingLevel
    comment: str
    corrections: list[WritingCorrectionOut]


class PlacementResultOut(BaseModel):
    suggested_level: EnglishLevel
    reason: str
    correct: int
    total: int
    skills: list[SkillResultOut]
    # The skills whose score now starts from this test: those the player has not practised yet (#120)
    starting_skills: list[SkillCategory]
    # True when the player wrote a text and the AI checked it
    writing_checked: bool
    writing: WritingResultOut | None = None
    # Set when the player wrote a text but the AI could not check it right now
    writing_note: str | None = None

    @classmethod
    def from_outcome(
        cls, outcome: PlacementOutcome, wrote_text: bool, starting_skills: list[SkillCategory]
    ) -> "PlacementResultOut":
        result, writing = outcome.result, outcome.writing
        return cls(
            suggested_level=result.suggested_level,
            reason=result.reason,
            correct=result.correct,
            total=result.total,
            skills=[SkillResultOut(skill=s.skill, correct=s.correct, total=s.total) for s in result.skills],
            starting_skills=starting_skills,
            writing_checked=outcome.writing_checked,
            writing=(
                WritingResultOut(
                    level=writing.level,
                    comment=writing.comment,
                    corrections=[WritingCorrectionOut(original=c.original, corrected=c.corrected) for c in writing.corrections],
                )
                if writing
                else None
            ),
            writing_note=(
                "Your writing could not be checked right now, so the suggestion is based on the questions only."
                if wrote_text and not outcome.writing_checked
                else None
            ),
        )
