from typing import Literal

from pydantic import BaseModel, Field

from app.content.reading import QuestionType, TextKind, TrueFalseQuestion
from app.engines.reading import ANSWER_MAX_CHARS, sentences_of
from app.models.player import EnglishLevel, ExplanationLanguage
from app.schemas.badges import EarnedBadgeOut
from app.schemas.request import RequestBody
from app.services.ai.retelling import Match
from app.services.reading import QuestionItem, ReadingStatus, Shelf, TextView


class ReadingSummaryOut(BaseModel):
    id: str
    level: EnglishLevel
    kind: TextKind
    title: str
    word_count: int
    status: ReadingStatus
    total: int
    answered: int
    correct: int

    @classmethod
    def of(cls, view: TextView) -> "ReadingSummaryOut":
        return cls(**_summary(view))


def _summary(view: TextView) -> dict:
    text = view.text
    return {
        "id": text.id,
        "level": text.level,
        "kind": text.kind,
        "title": text.title,
        "word_count": text.word_count,
        "status": view.status,
        "total": len(view.items),
        "answered": view.answered,
        "correct": view.correct,
    }


class ReadingShelfOut(BaseModel):
    # The player's own level
    level: EnglishLevel
    suggested_id: str | None
    texts: list[ReadingSummaryOut]

    @classmethod
    def of(cls, shelf: Shelf) -> "ReadingShelfOut":
        return cls(
            level=shelf.level,
            suggested_id=shelf.suggested_id,
            texts=[ReadingSummaryOut.of(view) for view in shelf.texts],
        )


class ReadingWordOut(BaseModel):
    word: str
    meaning: str
    turkish: str
    # The number of the sentence it is marked in
    sentence: int


class ReadingResultOut(BaseModel):
    """Sent only for a question the player has answered: it holds the right answer."""

    correct: bool
    answer: str
    right_answer: str
    # The number of the sentence that proves it; null when the text does not say
    evidence: int | None
    # Why the text does not say, in the player's language for explanations
    note: str | None
    note_language: ExplanationLanguage


class ReadingQuestionOut(BaseModel):
    """One question as the page shows it. Only `result` says anything about the right answer."""

    id: str
    type: QuestionType
    question: str
    options: list[str]
    result: ReadingResultOut | None

    @classmethod
    def of(cls, view: TextView, item: QuestionItem) -> "ReadingQuestionOut":
        return cls(
            id=item.id,
            type=item.question.type,
            question=item.question.question,
            options=view.text.options(item.question),
            result=_result(view, item) if item.answer is not None else None,
        )


def _result(view: TextView, item: QuestionItem) -> ReadingResultOut:
    question, language = item.question, view.explanation_language
    note = None
    if isinstance(question, TrueFalseQuestion):
        note = question.note_tr if language == ExplanationLanguage.TR else question.note
    return ReadingResultOut(
        correct=item.answer.correct,
        answer=item.answer.answer,
        right_answer=question.answer,
        evidence=view.text.sentences.index(question.evidence) if question.evidence is not None else None,
        note=note,
        note_language=language,
    )


class ReadingTextOut(ReadingSummaryOut):
    # The sentences of each paragraph. A sentence's number counts through the whole text, from 0.
    paragraphs: list[list[str]]
    words: list[ReadingWordOut]
    questions: list[ReadingQuestionOut]

    @classmethod
    def of(cls, view: TextView) -> "ReadingTextOut":
        text = view.text
        return cls(
            **_summary(view),
            paragraphs=[sentences_of(paragraph) for paragraph in text.paragraphs],
            words=[
                ReadingWordOut(**word.model_dump(), sentence=text.sentence_with(word.word)) for word in text.words
            ],
            questions=[ReadingQuestionOut.of(view, item) for item in view.items],
        )


class ReadingAnsweredOut(ReadingTextOut):
    # Badges this answer has just earned; only the last question of a text can bring one
    badges_earned: list[EarnedBadgeOut] = []


class ReadingAnswerIn(RequestBody):
    question_id: str = Field(max_length=10)
    # One of the question's options
    answer: str = Field(max_length=ANSWER_MAX_CHARS)


class RetellingIn(RequestBody):
    # The service says how long it may be; this only keeps out a flood
    text: str = Field(max_length=5000)


class RetellingCorrectionOut(BaseModel):
    original: str
    corrected: str
    explanation: str
    explanation_language: ExplanationLanguage


class RetellingOut(BaseModel):
    """What the AI thinks of the text in the player's own words. When it was unavailable only
    `status` and `ai_problem` say something."""

    status: Literal["ok", "ai_unavailable"]
    ai_problem: Literal["temporary", "setup"] | None = None
    match: Match | None = None
    comment: str = ""
    corrections: list[RetellingCorrectionOut] = []
