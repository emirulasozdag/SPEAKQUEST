"""The level test (#95): serves the questions without their answers and scores a submission."""

from dataclasses import dataclass
from functools import lru_cache

from app.content.schema import PlacementTest, load_placement
from app.engines.placement import PlacementResult, ScoredQuestion, score_placement
from app.services.ai.client import AiClient
from app.services.ai.placement import WritingAssessment, assess_writing


class PlacementRefusedError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@lru_cache(maxsize=1)
def placement_test() -> PlacementTest:
    """placement.json, read and validated once per process."""
    return load_placement()


@dataclass(frozen=True)
class PlacementOutcome:
    result: PlacementResult
    # None when the player skipped the writing task or the AI could not check it
    writing: WritingAssessment | None
    writing_checked: bool


def word_count(text: str) -> int:
    return len(text.split())


def score_submission(answers: dict[str, int], writing: str | None, client: AiClient | None) -> PlacementOutcome:
    """Check the answers against the test, ask the AI about the text (if any) and score it all.

    Unknown question ids or options are refused, so a client cannot probe the answer key.
    """
    test = placement_test()
    by_id = {question.id: question for question in test.questions}
    for question_id, option in answers.items():
        question = by_id.get(question_id)
        if question is None:
            raise PlacementRefusedError(f"There is no question {question_id!r} in this test.")
        if not 0 <= option < len(question.options):
            raise PlacementRefusedError(f"Question {question_id!r} has no option {option}.")

    text = (writing or "").strip()
    assessment = None
    if text:
        task = test.writing_task
        if word_count(text) < task.min_words:
            raise PlacementRefusedError(f"Write at least {task.min_words} words, or leave the writing task empty.")
        assessment = assess_writing(client, task.prompt, text, task.max_chars)

    scored = [ScoredQuestion(q.id, q.skill, q.level, q.answer) for q in test.questions]
    result = score_placement(scored, answers, assessment.level if assessment else None)
    return PlacementOutcome(result=result, writing=assessment, writing_checked=assessment is not None)
