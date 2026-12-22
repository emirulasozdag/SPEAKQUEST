"""The level test (#95): serves the questions without their answers, scores a submission and keeps
the result of each skill as the skill's starting score (#120)."""

import time
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.content.schema import PlacementTest, load_placement
from app.core.config import get_settings
from app.engines.categories import SkillCategory
from app.engines.placement import PlacementResult, ScoredQuestion, SkillResult, score_placement
from app.models.learning import PlacementSkill, SkillObservation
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
        deadline = time.monotonic() + get_settings().ai_message_budget_seconds
        assessment = assess_writing(client, task.prompt, text, task.max_chars, deadline=deadline)

    scored = [ScoredQuestion(q.id, q.skill, q.level, q.answer) for q in test.questions]
    result = score_placement(scored, answers, assessment.level if assessment else None)
    return PlacementOutcome(result=result, writing=assessment, writing_checked=assessment is not None)


def save_start_scores(db: Session, user_id: int, results: tuple[SkillResult, ...]) -> list[SkillCategory]:
    """Keep the test's result of each skill as its starting score and return those skills.

    Only for skills the player has not practised yet: their own messages are better evidence than
    two questions, and taking the test again must not lift a score. Until then the latest test
    counts. The insert updates an existing row, so two submissions at once cannot clash.
    """
    practised = set(
        db.scalars(select(SkillObservation.category).where(SkillObservation.user_id == user_id).distinct())
    )
    insert = postgresql_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    saved = [result for result in results if result.skill not in practised]
    for result in saved:
        values = {"correct": result.correct, "total": result.total, "taken_at": datetime.now(timezone.utc)}
        db.execute(
            insert(PlacementSkill)
            .values(user_id=user_id, category=result.skill.value, **values)
            .on_conflict_do_update(index_elements=["user_id", "category"], set_=values)
        )
    db.commit()
    return [result.skill for result in saved]
