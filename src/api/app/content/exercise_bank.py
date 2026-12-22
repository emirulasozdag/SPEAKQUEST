"""The exercises of the workshop (#176): app/content/exercises/<skill>_<level>.json.

One file holds the exercises of one skill at one level. A skill is open in the workshop when it has
a file for every level; the files are read and checked together when the app starts, so a mistake in
one of them stops the tests and the start, never a player's round.
"""

import hashlib
import json
import re
from collections import Counter
from collections.abc import Callable, Mapping
from functools import cached_property
from itertools import combinations
from pathlib import Path
from types import MappingProxyType
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, TypeAdapter, model_validator

from app.content.schema import CONTENT_DIR, _ContentModel, _require_unique
from app.engines.categories import SkillCategory
from app.engines.exercises import (
    ANSWER_MAX_CHARS,
    GAP,
    PAIR_MARK,
    ExerciseType,
    MatchKind,
    chosen_partners,
    fill_gap,
    has_wrong_order,
    is_readable,
    replace_mistake,
    same_anywhere,
    same_words,
    sentence_words,
    words_of,
)
from app.engines.review import find_mistake
from app.models.player import EnglishLevel

EXERCISES_DIR = CONTENT_DIR / "exercises"
# Every skill has this many exercises at every level: more than three rounds without a repeat
EXERCISES_PER_LEVEL = 35
# Every type appears at least this often in a file, so no round is all of one kind for long
MIN_PER_TYPE = 5
# A matching exercise has this many pairs
MIN_PAIRS, MAX_PAIRS = 4, 5
# What a pair is written with: a keyboard's characters, letters with accents ("café"), quotes and dashes
_PLAIN_TEXT = re.compile("[ -~£€À-ÖØ-öø-ÿ‘’“”–—…]+")
# What an ending can stand for; used to find options that say the same, never to check an answer
_ENDINGS = {
    "n't": (" not",),
    "'m": (" am",),
    "'re": (" are",),
    "'ve": (" have",),
    "'ll": (" will",),
    "'s": (" is", " has"),
    "'d": (" would", " had"),
}
_IRREGULAR = {"can't": "can not", "cannot": "can not", "won't": "will not", "shan't": "shall not"}
# "shouldn't've" has two; no word has more
_MAX_ENDINGS = 2
# "It's Mia's sister's" has 27 readings; an option with more than this is no option to practise with
_MAX_READINGS = 100

ExerciseId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$", max_length=30)]
Sentence = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Words = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Explanation = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=240)]


def _word_forms(word: str, endings: int = _MAX_ENDINGS) -> set[str]:
    """The word, and what it stands for. It can hold two short forms: "shouldn't've"."""
    word = _IRREGULAR.get(word, word)
    forms = {word}
    for ending, longs in _ENDINGS.items():
        if word.endswith(ending):
            if not endings:
                raise ValueError(f"{word!r} has too many short forms")
            forms |= {start + long for start in _word_forms(word.removesuffix(ending), endings - 1) for long in longs}
    return forms


def _long_forms(text: str) -> set[str]:
    """Everything the text can stand for when its short forms are written out, and the text itself."""
    readings = {""}
    for word in words_of(text):
        forms = _word_forms(word)
        if len(readings) * len(forms) > _MAX_READINGS:
            raise ValueError(f"{text!r} has too many short forms")
        readings = {f"{start} {form}".strip() for start in readings for form in forms}
    return readings


def _question_forms(text: str) -> set[str]:
    """The same for words of a question. There "not" can also stand after the subject when it is
    written out: "didn't you tell" is "did you not tell". No rule knows where the subject ends, so
    every place is tried, also the wrong ones: `read_as_wrong` is for those."""
    readings = set()
    words = words_of(text)
    for at, word in enumerate(words):
        if word.endswith("n't"):
            start = _IRREGULAR.get(word, word.removesuffix("n't")).removesuffix(" not")
            rest = words[at + 1 :]
            for place in range(1, len(rest) + 1):
                moved = [*words[:at], start, *rest[:place], "not", *rest[place:]]
                readings |= _long_forms(" ".join(moved))
    return readings | _long_forms(text)


def public_id(key: str) -> str:
    """The id in a stored key."""
    return key.partition(".")[0]


class _ExerciseBase(_ContentModel):
    id: ExerciseId
    explanation: Explanation
    explanation_tr: Explanation

    @property
    def key(self) -> str:
        """What rounds and answers are stored with: the id and a mark of the question itself. When
        the question or its answers change, it is a new exercise for every player, so a stored
        result is never shown next to an answer it was not checked against. A better explanation
        changes nothing.

        It never leaves the server: the mark is made from the right answer too, so somebody could
        try the options until the mark fits. The page and the export get the id (public_id)."""
        question = self.model_dump(mode="json", exclude={"id", "explanation", "explanation_tr"}, exclude_defaults=True)
        text = json.dumps(question, sort_keys=True, ensure_ascii=False)
        return f"{self.id}.{hashlib.sha256(text.encode()).hexdigest()[:8]}"

    def _check_accepted(self, sentences: list[str]) -> None:
        """Every right answer can be given: it has words, fits in an answer, and is listed once."""
        for text in sentences:
            if not words_of(text) or len(text) > ANSWER_MAX_CHARS or not is_readable(text):
                raise ValueError(f"exercise {self.id!r}: the answer {text!r} is empty, too long or not readable")
        _require_unique([" ".join(words_of(text)) for text in sentences], f"answer in exercise {self.id!r}")

    def _check_parts(self, parts: list[str]) -> None:
        """The words that go into a sentence. "the tenants'" has to take the next word along, because
        the apostrophe at the end of an answer does not count."""
        for text in parts:
            if not words_of(text):
                raise ValueError(f"exercise {self.id!r}: the answer {text!r} is empty")
            if not same_anywhere(text):
                raise ValueError(f"exercise {self.id!r}: the answer {text!r} starts or ends with a quote or a bracket")


class _GapSentence(_ExerciseBase):
    sentence: Sentence
    answer: Words

    @model_validator(mode="after")
    def check_gap(self):
        if self.sentence.count(GAP) != 1:
            raise ValueError(f"exercise {self.id!r}: the sentence needs one {GAP}")
        return self

    @property
    def solution(self) -> str:
        return fill_gap(self.sentence, self.answer)


class ChoiceExercise(_GapSentence):
    """Pick the option that fits the gap."""

    type: Literal[ExerciseType.CHOICE]
    distractors: list[Words] = Field(min_length=2, max_length=3)
    # Of these, the ones that are refused as another way to ask the same, although whoever wrote the
    # question knows that they are wrong: "did you call not" next to "didn't you call"
    read_as_wrong: list[Words] = []

    @model_validator(mode="after")
    def check_options(self) -> "ChoiceExercise":
        self._check_parts(self.options)
        # "Mia's" cannot be wrong next to "Mia is"
        self._check_readings(self.options, _long_forms)
        if self.sentence.endswith("?"):
            unread = [option for option in self.options if option not in self.read_as_wrong]
            self._check_readings(unread, _question_forms)
        if not set(self.read_as_wrong) <= set(self.distractors):
            raise ValueError(f"exercise {self.id!r}: `read_as_wrong` has something that is no wrong option")
        self._check_accepted([self.solution])
        return self

    def _check_readings(self, options: list[str], forms: Callable[[str], set[str]]) -> None:
        readings = [(option, forms(option)) for option in options]
        for (one, its), (other, others) in combinations(readings, 2):
            if its & others:
                raise ValueError(f"exercise {self.id!r}: the options {one!r} and {other!r} can mean the same")

    @property
    def sentences(self) -> list[str]:
        """Every right sentence; each type of exercise has them."""
        return [self.solution]

    @property
    def options(self) -> list[str]:
        return [self.answer, *self.distractors]

    def accepts(self, answer: str) -> bool:
        return same_words(answer, [self.answer])


class GapExercise(_GapSentence):
    """Write the words that fit the gap; `hint` is what is shown after it, such as "(not / work)"."""

    type: Literal[ExerciseType.GAP]
    hint: Words
    also: list[Words] = []

    @model_validator(mode="after")
    def check_answers(self) -> "GapExercise":
        self._check_parts([self.answer, *self.also])
        self._check_accepted(self.sentences)
        return self

    @property
    def sentences(self) -> list[str]:
        return [fill_gap(self.sentence, text) for text in (self.answer, *self.also)]

    def accepts(self, answer: str) -> bool:
        # The whole sentence is a right answer too
        return same_words(answer, [self.answer, *self.also, *self.sentences])


class OrderExercise(_ExerciseBase):
    """Put the words of `answer` in order; `also` lists the other right orders."""

    type: Literal[ExerciseType.ORDER]
    answer: Sentence
    also: list[Sentence] = []
    # The first word is written with a capital anywhere in a sentence ("I", a name)
    keep_capital: bool = False

    @model_validator(mode="after")
    def check_words(self) -> "OrderExercise":
        words = words_of(self.answer)
        if not all(len(words_of(word)) == 1 and same_anywhere(word) for word in self.answer.split()):
            raise ValueError(f"exercise {self.id!r}: every part of the sentence must be one plain word")
        if not 4 <= len(words) <= 14:
            raise ValueError(f"exercise {self.id!r}: use 4 to 14 words")
        if self.answer[-1] not in ".!?":
            raise ValueError(f"exercise {self.id!r}: the sentence needs an end mark")
        for other in self.also:
            if Counter(words_of(other)) != Counter(words):
                raise ValueError(f"exercise {self.id!r}: {other!r} does not have the same words")
        self._check_accepted(self.sentences)
        if not has_wrong_order(words, self.sentences):
            raise ValueError(f"exercise {self.id!r}: every order of the words is right")
        return self

    @property
    def solution(self) -> str:
        return self.answer

    @property
    def sentences(self) -> list[str]:
        return [self.answer, *self.also]

    @cached_property
    def words(self) -> tuple[list[str], str]:
        return sentence_words(self.answer, self.keep_capital)

    def accepts(self, answer: str) -> bool:
        return same_words(answer, self.sentences)


class FixExercise(_ExerciseBase):
    """Write the marked words (`mistake`) of the sentence correctly."""

    type: Literal[ExerciseType.FIX]
    sentence: Sentence
    mistake: Words
    answer: Words
    also: list[Words] = []

    @model_validator(mode="after")
    def check_mistake(self) -> "FixExercise":
        found = find_mistake(self.sentence, self.mistake)
        if found is None or find_mistake(self.sentence[found[1] :], self.mistake) is not None:
            raise ValueError(f"exercise {self.id!r}: {self.mistake!r} must be in the sentence once")
        self._check_parts([self.answer, *self.also])
        self._check_accepted(self.sentences)
        if self.accepts(self.mistake):
            raise ValueError(f"exercise {self.id!r}: the mistake is accepted as an answer")
        return self

    @property
    def solution(self) -> str:
        return replace_mistake(self.sentence, self.mistake, self.answer)

    @property
    def sentences(self) -> list[str]:
        return [replace_mistake(self.sentence, self.mistake, text) for text in (self.answer, *self.also)]

    def accepts(self, answer: str) -> bool:
        # The whole sentence is a right answer too
        return same_words(answer, [self.answer, *self.also, *self.sentences])


class MatchPair(_ContentModel):
    item: Words
    partner: Words


class MatchExercise(_ExerciseBase):
    """Find the partner of every item (#185). The items are shown in the order of the file, the
    partners mixed up. It is one exercise: right when every pair is right."""

    type: Literal[ExerciseType.MATCH]
    kind: MatchKind
    pairs: list[MatchPair] = Field(min_length=MIN_PAIRS, max_length=MAX_PAIRS)

    @model_validator(mode="after")
    def check_pairs(self) -> "MatchExercise":
        for column in (self.items, self.partners):
            self._check_accepted(column)
            # A copied text can hold characters that cannot be seen: two partners would look the same
            if not all(_PLAIN_TEXT.fullmatch(text) for text in column):
                raise ValueError(f"exercise {self.id!r}: a pair has a character that is not plain English text")
            if any(PAIR_MARK.strip() in text for text in column):
                raise ValueError(f"exercise {self.id!r}: a pair cannot have {PAIR_MARK.strip()!r} in it")
        self._check_accepted([self.answer])
        return self

    @property
    def items(self) -> list[str]:
        return [pair.item for pair in self.pairs]

    @property
    def partners(self) -> list[str]:
        return [pair.partner for pair in self.pairs]

    @property
    def answer(self) -> str:
        """The partners in the order of the items, as the page sends them."""
        return PAIR_MARK.join(self.partners)

    @property
    def solution(self) -> str:
        return self.answer

    @property
    def sentences(self) -> list[str]:
        return [f"{pair.item} {pair.partner}" for pair in self.pairs]

    def accepts(self, answer: str) -> bool:
        return chosen_partners(answer, self.partners) == self.partners


Exercise = Annotated[
    ChoiceExercise | GapExercise | OrderExercise | FixExercise | MatchExercise,
    Field(discriminator="type"),
]
_EXERCISE_LIST = TypeAdapter(list[Exercise])

# (skill, level) -> its exercises, in the order of the file
ExerciseSets = Mapping[tuple[SkillCategory, EnglishLevel], tuple[Exercise, ...]]


class ExerciseBank:
    """Every exercise, by skill and level and by key."""

    def __init__(self, sets: ExerciseSets) -> None:
        self.sets: ExerciseSets = MappingProxyType(dict(sets))
        self.by_key: Mapping[str, Exercise] = MappingProxyType(
            {exercise.key: exercise for exercises in sets.values() for exercise in exercises}
        )
        # The key is worked out here and not again for every request
        self.keys: Mapping[str, str] = MappingProxyType({exercise.id: key for key, exercise in self.by_key.items()})

    @property
    def skills(self) -> list[SkillCategory]:
        """The open skills, in the order of SkillCategory."""
        open_skills = {skill for skill, _ in self.sets}
        return [skill for skill in SkillCategory if skill in open_skills]


def file_name(skill: SkillCategory, level: EnglishLevel) -> str:
    return f"{skill.value}_{level.value.lower()}.json"


def load_exercises(exercises_dir: Path = EXERCISES_DIR) -> ExerciseBank:
    """Read and validate every exercise file. Raises pydantic.ValidationError or ValueError when
    something is wrong."""
    expected = {file_name(skill, level): (skill, level) for skill in SkillCategory for level in EnglishLevel}
    files = {path.name: path for path in exercises_dir.glob("*.json")}
    if unknown := sorted(files.keys() - expected.keys()):
        raise ValueError(f"unknown exercise files: {unknown}")

    sets = {}
    for name, key in expected.items():
        if name in files:
            exercises = _EXERCISE_LIST.validate_python(json.loads(files[name].read_text(encoding="utf-8")))
            _check_file(name, exercises)
            sets[key] = tuple(exercises)
    if not sets:
        raise ValueError(f"there are no exercise files in {exercises_dir}")
    for skill in {skill for skill, _ in sets}:
        if missing := [level.value for level in EnglishLevel if (skill, level) not in sets]:
            raise ValueError(f"skill {skill.value!r} has no exercises at {missing}")

    everything = [exercise for exercises in sets.values() for exercise in exercises]
    _require_unique([exercise.id for exercise in everything], "exercise")
    # Also when one lists as another answer what is the answer of the other
    _require_unique(
        [text for exercise in everything for text in {" ".join(words_of(right)) for right in exercise.sentences}],
        "exercise sentence",
    )
    return ExerciseBank(sets)


def _check_file(name: str, exercises: list[Exercise]) -> None:
    if len(exercises) != EXERCISES_PER_LEVEL:
        raise ValueError(f"{name} has {len(exercises)} exercises, not {EXERCISES_PER_LEVEL}")
    types = Counter(exercise.type for exercise in exercises)
    if rare := [kind.value for kind in ExerciseType if types[kind] < MIN_PER_TYPE]:
        raise ValueError(f"{name} needs at least {MIN_PER_TYPE} exercises of each type: {rare}")
