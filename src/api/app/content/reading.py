"""The texts of the reading corner (#188): app/content/reading/<level>.json.

Short texts from the game's London, such as a menu, a letter or a news story, each with questions
that can be answered from the text alone. The files are read and checked together when the app
starts, so a mistake in one of them stops the tests and the start, never a player who is reading.
"""

import hashlib
import json
from collections import Counter
from collections.abc import Mapping
from enum import StrEnum
from functools import cached_property, lru_cache
from pathlib import Path
from types import MappingProxyType
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, TypeAdapter, model_validator

from app.content.schema import CONTENT_DIR, _ContentModel, _require_unique
from app.engines.reading import ANSWER_MAX_CHARS, count_words, has_word, sentences_of
from app.models.player import EnglishLevel

READING_DIR = CONTENT_DIR / "reading"
MIN_TEXTS_PER_LEVEL = 8
MIN_QUESTIONS = 5
# A level is not all letters or all notices
MIN_KINDS_PER_LEVEL = 4
# How many words a text may have, without its title
TEXT_WORDS = {
    EnglishLevel.A1: (60, 90),
    EnglishLevel.A2: (100, 140),
    EnglishLevel.B1: (160, 210),
    EnglishLevel.B2: (220, 300),
}

Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=700)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Sentence = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=ANSWER_MAX_CHARS)]


class TextKind(StrEnum):
    NEWS = "news"
    LETTER = "letter"
    EMAIL = "email"
    ADVERT = "advert"
    MENU = "menu"
    NOTICE = "notice"
    LEAFLET = "leaflet"
    ARTICLE = "article"


class QuestionType(StrEnum):
    CHOICE = "choice"
    # True, false, or the text does not say
    TRUE_FALSE = "true_false"
    # Which sentence of the text answers the question?
    FIND = "find"


class Statement(StrEnum):
    TRUE = "true"
    FALSE = "false"
    NOT_GIVEN = "not_given"


class ReadingWord(_ContentModel):
    """A hard word, written as it stands in the text, with its meaning there."""

    word: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=40)]
    meaning: Short
    turkish: Short


class _Question(_ContentModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=200)]

    @property
    def mark(self) -> str:
        """Changes with the question and its answer, so a stored result is never shown next to an
        answer it was not checked against. A better note changes nothing."""
        asked = self.model_dump(mode="json", exclude={"note", "note_tr"})
        text = json.dumps(asked, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(text.encode()).hexdigest()[:8]


class ChoiceQuestion(_Question):
    type: Literal[QuestionType.CHOICE]
    answer: Short
    distractors: Annotated[list[Short], Field(min_length=2, max_length=3)]
    # The sentence of the text that proves the answer
    evidence: Sentence

    @property
    def options(self) -> list[str]:
        """In an order that says nothing about which one is right, and is the same on every visit."""
        return sorted(
            [self.answer, *self.distractors],
            key=lambda option: hashlib.sha256(f"{self.question}|{option}".encode()).hexdigest(),
        )


class TrueFalseQuestion(_Question):
    """`question` is a statement about the text."""

    type: Literal[QuestionType.TRUE_FALSE]
    answer: Statement
    evidence: Sentence | None = None
    # Nothing in the text can be shown for "not given", so a note says what the text does tell
    note: Short | None = None
    note_tr: Short | None = None

    @model_validator(mode="after")
    def _has_a_proof(self) -> "TrueFalseQuestion":
        not_given = self.answer == Statement.NOT_GIVEN
        if not_given != (self.evidence is None) or not_given != bool(self.note and self.note_tr):
            raise ValueError(f"{self.question!r}: true and false need evidence, not_given needs both notes")
        return self

    @property
    def options(self) -> list[str]:
        return [statement.value for statement in Statement]


class FindQuestion(_Question):
    """The answer is a sentence of the text, and so are the others."""

    type: Literal[QuestionType.FIND]
    answer: Sentence
    distractors: Annotated[list[Sentence], Field(min_length=3, max_length=3)]

    @property
    def evidence(self) -> str:
        return self.answer

    @property
    def options(self) -> list[str]:
        """ReadingText puts them in the order of the text."""
        return [self.answer, *self.distractors]


Question = Annotated[ChoiceQuestion | TrueFalseQuestion | FindQuestion, Field(discriminator="type")]


class ReadingText(_ContentModel):
    id: Annotated[str, StringConstraints(pattern=r"^[ab][12]_[a-z_]+$", max_length=40)]
    kind: TextKind
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=80)]
    paragraphs: Annotated[list[Line], Field(min_length=2)]
    words: Annotated[list[ReadingWord], Field(min_length=4, max_length=10)]
    questions: Annotated[list[Question], Field(min_length=MIN_QUESTIONS, max_length=8)]

    @model_validator(mode="after")
    def _check_text(self) -> "ReadingText":
        # The page finds a sentence by its place, so the same one cannot be there twice
        known = _require_unique(self.sentences, f"sentence in {self.id}")
        for word in self.words:
            if self.sentence_with(word.word) is None:
                raise ValueError(f"{self.id}: {word.word!r} is not in the text")
            if any(word is not other and word.word in other.word for other in self.words):
                raise ValueError(f"{self.id}: {word.word!r} is part of another word of the list")
        _require_unique([question.question for question in self.questions], f"question in {self.id}")
        if {question.type for question in self.questions} != set(QuestionType):
            raise ValueError(f"{self.id}: every kind of question is asked at least once")
        for question in self.questions:
            _require_unique([option.casefold() for option in question.options], f"option of {question.question!r}")
            proof = question.options if isinstance(question, FindQuestion) else [question.evidence]
            if missing := [text for text in proof if text is not None and text not in known]:
                raise ValueError(f"{self.id}: not a sentence of the text: {missing}")
        return self

    @property
    def level(self) -> EnglishLevel:
        return EnglishLevel(self.id[:2].upper())

    @cached_property
    def sentences(self) -> list[str]:
        """Every sentence of the text in order; its place in this list is its number."""
        return [sentence for paragraph in self.paragraphs for sentence in sentences_of(paragraph)]

    @cached_property
    def word_count(self) -> int:
        return sum(count_words(paragraph) for paragraph in self.paragraphs)

    def sentence_with(self, word: str) -> int | None:
        """The number of the first sentence that has the word, as a whole word."""
        return next((number for number, text in enumerate(self.sentences) if has_word(text, word)), None)

    @cached_property
    def by_id(self) -> dict[str, ChoiceQuestion | TrueFalseQuestion | FindQuestion]:
        """The questions by the id the page uses: q1, q2, ..."""
        return {f"q{number}": question for number, question in enumerate(self.questions, start=1)}

    @cached_property
    def keys(self) -> dict[str, str]:
        """What an answer is stored with: the question's id and its mark. The mark is made from the
        right answer too, so a key never leaves the server; the page and the export get the id."""
        return {name: f"{name}.{question.mark}" for name, question in self.by_id.items()}

    def options(self, question: ChoiceQuestion | TrueFalseQuestion | FindQuestion) -> list[str]:
        if isinstance(question, FindQuestion):
            return sorted(question.options, key=self.sentences.index)
        return question.options


_TEXT_LIST = TypeAdapter(list[ReadingText])


class ReadingBank:
    """Every text, by level in the order of its file, and by id."""

    def __init__(self, levels: Mapping[EnglishLevel, tuple[ReadingText, ...]]) -> None:
        self.levels: Mapping[EnglishLevel, tuple[ReadingText, ...]] = MappingProxyType(dict(levels))
        self.texts: tuple[ReadingText, ...] = tuple(text for texts in levels.values() for text in texts)
        self.by_id: Mapping[str, ReadingText] = MappingProxyType({text.id: text for text in self.texts})


def public_question_id(key: str) -> str:
    """The question's id in a stored key (ReadingText.keys)."""
    return key.partition(".")[0]


def load_reading(reading_dir: Path = READING_DIR) -> ReadingBank:
    """Read and check every file. Raises pydantic.ValidationError or ValueError when something is
    wrong, FileNotFoundError when a level has no file."""
    levels = {}
    for level in EnglishLevel:
        path = reading_dir / f"{level.value.lower()}.json"
        texts = _TEXT_LIST.validate_python(json.loads(path.read_text(encoding="utf-8")))
        _check_level(level, texts)
        levels[level] = tuple(texts)
    everything = [text for texts in levels.values() for text in texts]
    _require_unique([text.id for text in everything], "reading text")
    _require_unique([text.title for text in everything], "reading title")
    return ReadingBank(levels)


def _check_level(level: EnglishLevel, texts: list[ReadingText]) -> None:
    if len(texts) < MIN_TEXTS_PER_LEVEL:
        raise ValueError(f"{level.value} has {len(texts)} texts, not {MIN_TEXTS_PER_LEVEL}")
    if len(Counter(text.kind for text in texts)) < MIN_KINDS_PER_LEVEL:
        raise ValueError(f"{level.value} needs at least {MIN_KINDS_PER_LEVEL} kinds of text")
    shortest, longest = TEXT_WORDS[level]
    for text in texts:
        if text.level != level:
            raise ValueError(f"{text.id} is among the {level.value} texts")
        if not shortest <= text.word_count <= longest:
            raise ValueError(f"{text.id} has {text.word_count} words; {level.value} has {shortest} to {longest}")


@lru_cache(maxsize=1)
def reading_bank() -> ReadingBank:
    """The texts, read and checked once per process."""
    return load_reading()
