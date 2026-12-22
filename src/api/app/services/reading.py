"""The reading corner (#188): the shelf, a text with its questions, and checking an answer.

- the first answer to a question counts: sending it again (a retry after a lost connection) gives
  the stored result back and changes nothing;
- the right answer and its place in the text leave the server only together with the result of the
  player's own answer;
- the AI never checks an answer, and nothing here touches skill scores, XP, trust or the story;
- a text read well counts for a badge (services/badges.py);
- after the last question the player may tell the text in their own words. Only that goes to the
  AI, and neither the words nor its opinion are stored.
"""

import time
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.content.reading import ChoiceQuestion, FindQuestion, ReadingText, TrueFalseQuestion, reading_bank
from app.core.config import get_settings
from app.engines.reading import RETELLING_MAX_CHARS, RETELLING_MIN_WORDS, count_words
from app.models.player import EnglishLevel, ExplanationLanguage, PlayerProfile
from app.models.reading import ReadingAnswer
from app.services.ai.client import AiClient
from app.services.ai.retelling import RetellingResult, review_retelling
from app.services.locks import lock_player
from app.services.players import get_profile


class ReadingRefusedError(Exception):
    """The text cannot be opened or answered. `reason` is stable, `message` is for the player."""

    def __init__(
        self,
        reason: Literal[
            "no_character", "no_text", "no_question", "not_an_option", "not_finished", "too_short", "too_long"
        ],
        message: str,
    ) -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message


class ReadingStatus(StrEnum):
    NEW = "new"
    STARTED = "started"
    FINISHED = "finished"


@dataclass(frozen=True)
class QuestionItem:
    id: str
    question: ChoiceQuestion | TrueFalseQuestion | FindQuestion
    # None until the player answers it
    answer: ReadingAnswer | None


@dataclass(frozen=True)
class TextView:
    text: ReadingText
    items: tuple[QuestionItem, ...]
    explanation_language: ExplanationLanguage

    @property
    def answered(self) -> int:
        return sum(item.answer is not None for item in self.items)

    @property
    def correct(self) -> int:
        return sum(item.answer is not None and item.answer.correct for item in self.items)

    @property
    def status(self) -> ReadingStatus:
        if not self.answered:
            return ReadingStatus.NEW
        return ReadingStatus.FINISHED if self.answered == len(self.items) else ReadingStatus.STARTED


@dataclass(frozen=True)
class Shelf:
    level: EnglishLevel
    texts: tuple[TextView, ...]
    # None when the player has read every text of their level
    suggested_id: str | None


def get_shelf(db: Session, user_id: int) -> Shelf:
    """Every text with how far the player is, and the one to read next at their own level: a text
    they have begun comes before a new one."""
    profile = _profile(db, user_id)
    views = _views(db, profile, reading_bank().texts)
    level = EnglishLevel(profile.english_level)
    own = [view for view in views if view.text.level == level]
    waiting = [
        view.text.id
        for status in (ReadingStatus.STARTED, ReadingStatus.NEW)
        for view in own
        if view.status == status
    ]
    return Shelf(level=level, texts=views, suggested_id=waiting[0] if waiting else None)


def get_text(db: Session, user_id: int, text_id: str) -> TextView:
    return _view(db, _profile(db, user_id), _text(text_id))


def answer_question(db: Session, user_id: int, text_id: str, question_id: str, answer: str) -> TextView:
    """Check and store the answer to one question. One that is already answered keeps its first
    answer, and the text is returned as it is."""
    text = _text(text_id)
    question = text.by_id.get(question_id)
    if question is None:
        raise ReadingRefusedError("no_question", "This question is not about this text.")
    if answer not in question.options:
        raise ReadingRefusedError("not_an_option", "Choose one of the answers.")

    # A reset or a deleted account waits, or is seen here
    lock_player(db, user_id)
    profile = _profile(db, user_id)
    view = _view(db, profile, text)
    if _is_answered(view, question_id):
        return view
    db.add(
        ReadingAnswer(
            user_id=user_id,
            text_id=text.id,
            question_id=text.keys[question_id],
            answer=answer,
            correct=answer == question.answer,
        )
    )
    try:
        db.flush()
        # Read back before the commit lets a waiting reset go ahead and delete the row
        view = _view(db, profile, text)
        db.commit()
    except IntegrityError:
        db.rollback()
        view = get_text(db, user_id, text_id)
        if not _is_answered(view, question_id):
            raise
        # The same answer arrived twice at the same moment: the first one counted
    return view


def retell(
    db: Session, user_id: int, text_id: str, written: str, client: AiClient | None
) -> tuple[RetellingResult, ExplanationLanguage]:
    """What the AI thinks of the text in the player's own words. Only after the last question, so
    its comment can never give an answer away. Nothing is stored. Also returns the language the
    corrections are explained in."""
    written = written.strip()
    if len(written) > RETELLING_MAX_CHARS:
        raise ReadingRefusedError("too_long", f"Use {RETELLING_MAX_CHARS} characters or fewer.")
    if count_words(written) < RETELLING_MIN_WORDS:
        raise ReadingRefusedError("too_short", f"Write at least {RETELLING_MIN_WORDS} words.")
    view = get_text(db, user_id, text_id)
    if view.status != ReadingStatus.FINISHED:
        raise ReadingRefusedError("not_finished", "Answer all the questions first.")
    text, language = view.text, view.explanation_language
    # No database connection is held while the AI reads
    db.rollback()
    deadline = time.monotonic() + get_settings().ai_message_budget_seconds
    # Judged and answered at the text's level, which the player has chosen to read
    result = review_retelling(client, text.title, tuple(text.paragraphs), written, text.level, language, deadline)
    return result, language


def _is_answered(view: TextView, question_id: str) -> bool:
    return any(item.id == question_id and item.answer is not None for item in view.items)


def _profile(db: Session, user_id: int) -> PlayerProfile:
    profile = get_profile(db, user_id)
    if profile is None:
        raise ReadingRefusedError("no_character", "Create your character first.")
    return profile


def _text(text_id: str) -> ReadingText:
    text = reading_bank().by_id.get(text_id)
    if text is None:
        raise ReadingRefusedError("no_text", "There is no text with this id.")
    return text


def _view(db: Session, profile: PlayerProfile, text: ReadingText) -> TextView:
    return _views(db, profile, (text,))[0]


def _views(db: Session, profile: PlayerProfile, texts: tuple[ReadingText, ...]) -> tuple[TextView, ...]:
    """The answers to a question that has changed since are left out: it is a new question."""
    rows = db.scalars(
        select(ReadingAnswer).where(
            ReadingAnswer.user_id == profile.user_id, ReadingAnswer.text_id.in_([text.id for text in texts])
        )
    )
    answers = {(row.text_id, row.question_id): row for row in rows}
    return tuple(
        TextView(
            text=text,
            items=tuple(
                QuestionItem(name, question, answers.get((text.id, text.keys[name])))
                for name, question in text.by_id.items()
            ),
            explanation_language=ExplanationLanguage(profile.explanation_language),
        )
        for text in texts
    )
