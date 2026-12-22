"""The exercise workshop (#176): opens rounds, checks answers and reads a round back.

Rules (engines/exercises.py):
- one open round per player; it stays open over a reload or a new login until every exercise is
  answered or the player ends it;
- the first answer to an exercise counts: sending it again (a retry after a lost connection) gives
  the stored result back and changes nothing;
- the right answer leaves the server only together with the result of the player's own answer;
- nothing here touches skill scores, XP, badges, trust or the story.

The history (#186) reads the stored rounds back. Its numbers come from the stored answers, so they
stay as they were when a question is changed or taken out later.
"""

import random
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from typing import Literal

from psycopg.errors import UniqueViolation
from sqlalchemy import case, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.content.exercise_bank import Exercise, ExerciseBank, load_exercises
from app.engines.categories import SkillCategory
from app.engines.exercises import (
    ANSWER_MAX_CHARS,
    LastAnswer,
    clean_answer,
    is_readable,
    pick_mistakes,
    pick_round,
)
from app.models.exercise import ExerciseAnswer, ExerciseRound, RoundStatus
from app.models.player import EnglishLevel, ExplanationLanguage, PlayerProfile
from app.services.learning import get_learning_targets
from app.services.locks import lock_player
from app.services.players import get_profile


# Rounds of one skill in its chart: the latest ones, as many as can be told apart on a phone
CHART_ROUNDS = 20


class RoundNotFoundError(Exception):
    """This player has no round with that id."""


class ExerciseRefusedError(Exception):
    """The round cannot be started or answered. `reason` is stable, `message` is for the player."""

    def __init__(
        self,
        reason: Literal[
            "no_character",
            "not_open",
            "no_mistakes",
            "another_round",
            "finished",
            "not_in_round",
            "empty",
            "too_long",
            "unreadable",
        ],
        message: str,
    ) -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message


@lru_cache(maxsize=1)
def exercise_bank() -> ExerciseBank:
    """The exercise files, read and validated once per process, when the app starts (main.py)."""
    return load_exercises()


@dataclass(frozen=True)
class LevelStatus:
    """How far the player is with one skill at one level."""

    level: EnglishLevel
    total: int
    # Exercises answered at least once, and those whose latest answer was right
    tried: int
    known: int


@dataclass(frozen=True)
class SkillStatus:
    category: SkillCategory
    levels: tuple[LevelStatus, ...]


@dataclass(frozen=True)
class ExerciseOptions:
    skills: tuple[SkillStatus, ...]
    suggested_category: SkillCategory
    suggested_level: EnglishLevel
    open_round_id: int | None


@dataclass(frozen=True)
class RoundItem:
    exercise: Exercise
    # None until the player answers it
    answer: ExerciseAnswer | None


@dataclass(frozen=True)
class RoundView:
    round: ExerciseRound
    items: tuple[RoundItem, ...]
    explanation_language: ExplanationLanguage
    # Every stored answer, also to the questions that are not in `items` any more
    answers: tuple[ExerciseAnswer, ...]

    @property
    def status(self) -> RoundStatus:
        """Finished as well when nothing is left to answer: the questions still open were changed or
        taken out after the round began, so no answer will ever come to end it."""
        return RoundStatus(self.round.status) if self._has_open_items() else RoundStatus.FINISHED

    @property
    def finished_at(self) -> datetime | None:
        """None while it is open. A round that is over because its open questions are gone ended with
        its last answer: the day must not change when the next round starts."""
        if self.round.finished_at is not None or self.status == RoundStatus.ACTIVE:
            return self.round.finished_at
        return max((answer.answered_at for answer in self.answers), default=self.round.started_at)

    def _has_open_items(self) -> bool:
        return any(item.answer is None for item in self.items)

    @property
    def left_out(self) -> int:
        """The questions that were changed or taken out since, and are not in `items`."""
        return len(self.round.exercise_ids) - len(self.items)

    def item(self, exercise_id: str) -> RoundItem | None:
        return next((item for item in self.items if item.exercise.id == exercise_id), None)


@dataclass(frozen=True)
class FinishedRound:
    """A finished round in the history, counted from its stored answers."""

    id: int
    category: SkillCategory
    level: EnglishLevel
    total: int
    answered: int
    correct: int
    finished_at: datetime


@dataclass(frozen=True)
class History:
    """One page of the finished rounds."""

    rounds: tuple[FinishedRound, ...]
    # Every finished round of the player
    total: int
    # Those that come after this page
    older: int


def get_options(db: Session, user_id: int) -> ExerciseOptions | None:
    """The open skills with the player's state, and what to practise next; None without a character."""
    profile = get_profile(db, user_id)
    if profile is None:
        return None
    last = _last_answers(db, user_id)
    active = _active_round(db, user_id)
    category, level = _suggestion(db, profile)
    return ExerciseOptions(
        skills=tuple(
            SkillStatus(skill, tuple(_level_status(skill, level, last) for level in EnglishLevel))
            for skill in exercise_bank().skills
        ),
        suggested_category=category,
        suggested_level=level,
        open_round_id=active.round.id if active and active.status == RoundStatus.ACTIVE else None,
    )


def start_round(
    db: Session,
    user_id: int,
    category: SkillCategory | None = None,
    level: EnglishLevel | None = None,
    mistakes: bool = False,
) -> RoundView:
    """Open a round; without a skill or level, the suggested one. With `mistakes` it has only
    exercises whose latest answer was wrong; without a skill or level, from where most of them are."""
    lock_player(db, user_id)
    profile = get_profile(db, user_id)
    if profile is None:
        raise ExerciseRefusedError("no_character", "Create your character first.")
    if (active := _active_round(db, user_id)) is not None:
        if active.status == RoundStatus.ACTIVE:
            raise _another_round()
        _finish(active)
        db.flush()
    if mistakes:
        chosen, picked = _mistakes(_last_answers(db, user_id), category, level)
    else:
        suggested_category, suggested_level = _suggestion(db, profile)
        chosen = (category or suggested_category, level or suggested_level)
        if chosen not in exercise_bank().sets:
            raise ExerciseRefusedError("not_open", "There are no exercises for this skill yet.")
        picked = pick_round(_keys(*chosen), _last_answers(db, user_id), random.Random())
    row = ExerciseRound(
        user_id=user_id,
        category=chosen[0].value,
        level=chosen[1].value,
        status=RoundStatus.ACTIVE,
        exercise_ids=picked,
    )
    db.add(row)
    try:
        db.flush()
        # Read back before the commit lets a waiting reset go ahead and delete the row
        view = get_round(db, user_id, row.id)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if not _breaks(error, "uq_exercise_rounds_one_active_per_user", "exercise_rounds.user_id"):
            raise
        # Another request opened a round at the same moment: the unique index let only one through
        raise _another_round() from None
    return view


def get_round(db: Session, user_id: int, round_id: int) -> RoundView:
    """The round with its exercises and answers. An exercise that has since changed or left the
    content files is left out, so the rest of the round can still be finished."""
    # One statement: a round read before the last answer of another request and answers read after
    # it would show an open round without anything left to answer
    found = db.execute(
        select(ExerciseRound, ExerciseAnswer)
        .outerjoin(
            ExerciseAnswer,
            (ExerciseAnswer.round_id == ExerciseRound.id) & (ExerciseAnswer.user_id == ExerciseRound.user_id),
        )
        .where(ExerciseRound.id == round_id, ExerciseRound.user_id == user_id)
        .execution_options(populate_existing=True)
    ).all()
    if not found:
        raise RoundNotFoundError
    row = found[0][0]
    answers = {answer.exercise_id: answer for _, answer in found if answer is not None}
    by_key = exercise_bank().by_key
    profile = get_profile(db, user_id)
    return RoundView(
        round=row,
        items=tuple(RoundItem(by_key[key], answers.get(key)) for key in row.exercise_ids if key in by_key),
        explanation_language=ExplanationLanguage(profile.explanation_language if profile else ExplanationLanguage.TR),
        answers=tuple(answers.values()),
    )


def answer_exercise(db: Session, user_id: int, round_id: int, exercise_id: str, answer: str) -> RoundView:
    """Check and store the answer to one exercise; the last one ends the round. An exercise that is
    already answered keeps its first answer, and the round is returned as it is."""
    answer = clean_answer(answer)
    if not answer:
        raise ExerciseRefusedError("empty", "Write or choose an answer first.")
    if not is_readable(answer):
        raise ExerciseRefusedError("unreadable", "Your answer has characters that cannot be used. Type it again.")
    if len(answer) > ANSWER_MAX_CHARS:
        raise ExerciseRefusedError("too_long", f"Use {ANSWER_MAX_CHARS} characters or fewer.")

    lock_player(db, user_id)
    view = get_round(db, user_id, round_id)
    row = view.round
    item = view.item(exercise_id)
    if item is None:
        raise ExerciseRefusedError("not_in_round", "This exercise is not in this round.")
    if item.answer is not None:
        return view
    if view.status != RoundStatus.ACTIVE:
        raise ExerciseRefusedError("finished", "This round has ended. Start a new one to practise again.")

    db.add(
        ExerciseAnswer(
            user_id=user_id,
            round_id=row.id,
            exercise_id=exercise_bank().keys[item.exercise.id],
            answer=answer,
            correct=item.exercise.accepts(answer),
        )
    )
    if all(other.answer is not None for other in view.items if other is not item):
        _finish(view)
    try:
        db.flush()
        # Read back, so the round looks the same here and when it is opened again later
        view = get_round(db, user_id, round_id)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        view = get_round(db, user_id, round_id)
        stored = view.item(exercise_id)
        same = _breaks(error, "uq_exercise_answers_round_exercise", "exercise_answers.round_id, exercise_answers.exercise_id")
        if not same or stored is None or stored.answer is None:
            raise
        # The same answer arrived twice at the same moment: the first one counted
    return view


def finish_round(db: Session, user_id: int, round_id: int) -> RoundView:
    """End a round now, with the answers it has. Ending one that has already ended changes nothing."""
    lock_player(db, user_id)
    view = get_round(db, user_id, round_id)
    if view.round.status == RoundStatus.ACTIVE:
        _finish(view)
        db.flush()
        view = get_round(db, user_id, round_id)
    db.commit()
    return view


def get_history(db: Session, user_id: int, limit: int, before: int | None = None) -> History:
    """The player's finished rounds, the newest first. A page goes on after the round `before`: rounds
    finished in the meantime do not move it, as an offset would."""
    finished = _finished_rounds(db, user_id).subquery()
    # Counted by the query that reads the rows: a round that ends between two queries would be in only one
    counted = select(
        finished,
        func.row_number().over(order_by=finished.c.id.desc()).label("place"),
        func.count().over().label("total"),
    ).subquery()
    page = select(counted).order_by(counted.c.id.desc()).limit(limit)
    rows = db.execute(page if before is None else page.where(counted.c.id < before)).all()
    if not rows:
        total = 0 if before is None else db.scalar(select(func.count()).select_from(finished))
        return History((), total, 0)
    return History(tuple(_finished_round(row) for row in rows), rows[-1].total, rows[-1].total - rows[-1].place)


def get_progress(db: Session, user_id: int) -> dict[SkillCategory, list[FinishedRound]]:
    """The latest rounds of each skill that have an answer, the oldest first: the points of its chart."""
    finished = _finished_rounds(db, user_id).subquery()
    newest = func.row_number().over(partition_by=finished.c.category, order_by=finished.c.id.desc())
    ranked = select(finished, newest.label("place")).where(finished.c.answered > 0).subquery()
    rows = db.execute(select(ranked).where(ranked.c.place <= CHART_ROUNDS).order_by(ranked.c.id)).all()
    points: dict[SkillCategory, list[FinishedRound]] = {skill: [] for skill in SkillCategory}
    for row in rows:
        points[SkillCategory(row.category)].append(_finished_round(row))
    return points


def _finished_rounds(db: Session, user_id: int):
    """The query for the player's finished rounds with their counts."""
    answers = (
        select(
            ExerciseAnswer.round_id,
            func.count().label("answered"),
            func.sum(case((ExerciseAnswer.correct, 1), else_=0)).label("correct"),
            func.max(ExerciseAnswer.answered_at).label("last_answer_at"),
        )
        .where(ExerciseAnswer.user_id == user_id)
        .group_by(ExerciseAnswer.round_id)
        .subquery()
    )
    # Over because its open questions are gone, and only stored as finished when the next one starts
    active = _active_round(db, user_id)
    over = active.round.id if active and active.status == RoundStatus.FINISHED else None
    return (
        select(
            ExerciseRound.id,
            ExerciseRound.category,
            ExerciseRound.level,
            ExerciseRound.exercise_ids,
            func.coalesce(answers.c.answered, 0).label("answered"),
            func.coalesce(answers.c.correct, 0).label("correct"),
            func.coalesce(ExerciseRound.finished_at, answers.c.last_answer_at, ExerciseRound.started_at).label(
                "finished_at"
            ),
        )
        .outerjoin(answers, answers.c.round_id == ExerciseRound.id)
        .where(
            ExerciseRound.user_id == user_id,
            or_(ExerciseRound.status == RoundStatus.FINISHED, ExerciseRound.id == over),
        )
    )


def _finished_round(row) -> FinishedRound:
    return FinishedRound(
        id=row.id,
        category=SkillCategory(row.category),
        level=EnglishLevel(row.level),
        total=len(row.exercise_ids),
        answered=row.answered,
        correct=row.correct,
        finished_at=row.finished_at,
    )


def _finish(view: RoundView) -> None:
    ended_at = view.finished_at or datetime.now(timezone.utc)
    view.round.status = RoundStatus.FINISHED
    view.round.finished_at = ended_at


def _another_round() -> ExerciseRefusedError:
    return ExerciseRefusedError("another_round", "You are already in a round. Finish it before you start another one.")


def _suggestion(db: Session, profile: PlayerProfile) -> tuple[SkillCategory, EnglishLevel]:
    """The best learning target that has exercises, at the player's own level."""
    level = EnglishLevel(profile.english_level)
    open_skills = exercise_bank().skills
    targets = get_learning_targets(db, profile.user_id, level)
    return next(target.category for target in targets if target.category in open_skills), level


def _keys(skill: SkillCategory, level: EnglishLevel) -> list[str]:
    """What the exercises of this skill at this level are stored with."""
    return [exercise_bank().keys[exercise.id] for exercise in exercise_bank().sets[skill, level]]


def _level_status(skill: SkillCategory, level: EnglishLevel, last: dict[str, LastAnswer]) -> LevelStatus:
    keys = _keys(skill, level)
    answers = [last[key] for key in keys if key in last]
    return LevelStatus(level, len(keys), len(answers), sum(answer.correct for answer in answers))


def _mistakes(
    last: dict[str, LastAnswer], category: SkillCategory | None, level: EnglishLevel | None
) -> tuple[tuple[SkillCategory, EnglishLevel], list[str]]:
    """The skill and level with the most exercises answered wrong last time, and those exercises. A
    skill or level that is given is kept to."""
    wrong = {
        (skill, at): sum(1 for key in _keys(skill, at) if key in last and not last[key].correct)
        for skill in exercise_bank().skills
        for at in EnglishLevel
        if category in (None, skill) and level in (None, at)
    }
    # The first one when two have as many
    chosen = max(wrong, key=wrong.get, default=None)
    if chosen is None or not wrong[chosen]:
        raise ExerciseRefusedError("no_mistakes", "You have no mistakes left to practise here. Well done!")
    return chosen, pick_mistakes(_keys(*chosen), last, random.Random())


def _last_answers(db: Session, user_id: int) -> dict[str, LastAnswer]:
    latest = (
        select(func.max(ExerciseAnswer.id))
        .where(ExerciseAnswer.user_id == user_id)
        .group_by(ExerciseAnswer.exercise_id)
    )
    rows = db.execute(
        select(ExerciseAnswer.exercise_id, ExerciseAnswer.id, ExerciseAnswer.correct).where(
            ExerciseAnswer.id.in_(latest)
        )
    )
    return {exercise_id: LastAnswer(answer_id, correct) for exercise_id, answer_id, correct in rows}


def _active_round(db: Session, user_id: int) -> RoundView | None:
    """The round that is stored as open. Its view can say that it is over all the same."""
    round_id = db.scalar(
        select(ExerciseRound.id).where(ExerciseRound.user_id == user_id, ExerciseRound.status == RoundStatus.ACTIVE)
    )
    try:
        return get_round(db, user_id, round_id) if round_id is not None else None
    except RoundNotFoundError:
        # A reset deleted it between the two statements
        return None


def _breaks(error: IntegrityError, name: str, sqlite_columns: str) -> bool:
    """Whether the error is about this unique rule: PostgreSQL gives its name, SQLite its columns."""
    broken = error.orig
    if isinstance(broken, UniqueViolation):
        return broken.diag.constraint_name == name
    return str(broken) == f"UNIQUE constraint failed: {sqlite_columns}"
