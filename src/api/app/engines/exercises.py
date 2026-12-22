"""Exercise workshop (#176): short rounds of exercises on one skill at one level.

The exercises are written by the team (app/content/exercises/) and checked here in Python, without
the AI, so they work when the AI is off and the same answer always gets the same result. The rules
are explained in docs/learning-engine.md ("Alıştırma atölyesi").

Exercises never change a skill score, XP, badges or the story: choosing an option or putting given
words in order is no evidence that the player uses the structure in their own sentence. Scores come
from conversations only, as with the review deck (engines/review.py).

Everything here is a pure function over values; services/exercises.py loads and stores the records.
"""

import random
import re
import unicodedata
from collections import Counter
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from math import factorial

from app.engines.review import find_mistake, normalize_answer

# Exercises in one round
ROUND_SIZE = 10
# Longer answers are refused: no exercise needs more
ANSWER_MAX_CHARS = 200
# Where the missing words of a sentence go
GAP = "___"
# Between the partners in the answer to a matching exercise, which are in the order of the items
PAIR_MARK = " / "
# How often the words of an ordering exercise are mixed again when they land in a right order
_SHUFFLE_TRIES = 20


class ExerciseType(StrEnum):
    # Pick the option that fits the gap
    CHOICE = "choice"
    # Write the words that fit the gap
    GAP = "gap"
    # Put the words in order
    ORDER = "order"
    # Write the marked words correctly
    FIX = "fix"
    # Find the partner of every item (#185)
    MATCH = "match"


class MatchKind(StrEnum):
    """What the pairs of a matching exercise are."""

    # A word and what it means
    MEANING = "meaning"
    # A question and its answer
    REPLY = "reply"
    # The two halves of a sentence
    HALVES = "halves"


# Punctuation around a word does not change the answer
_WORD_EDGES = ".,!?;:\"()"


# Other keys and letters for the apostrophe: "doesn´t"
_APOSTROPHES = str.maketrans({"´": "'", "ʼ": "'"})


def words_of(text: str) -> list[str]:
    """The words of a text as answers are compared: lower case, straight quotes, no punctuation
    around a word and no quotes around the text."""
    text, before = text.translate(_APOSTROPHES), None
    # Again until nothing is left to take off: a space can stand between the marks ("'is' .")
    while text != before:
        text, before = normalize_answer(text), text
    words = (word.strip(_WORD_EDGES) for word in text.split())
    return [word for word in words if word]


def same_anywhere(text: str) -> bool:
    """Whether the text has the same words alone and inside a sentence. "the tenants'" has not: an
    apostrophe at the end of a whole answer looks like a quote and is taken off."""
    return words_of(f"x {text} x") == ["x", *words_of(text), "x"]


def same_words(answer: str, accepted: Iterable[str]) -> bool:
    """Whether the answer is one of the accepted texts, word for word.

    Short forms are not worked out: whether "'s" is "is", "has" or the owner's, and where a short
    form can stand at all, depends on the sentence. The exercise lists the forms that are right."""
    given = words_of(answer)
    return bool(given) and given in [words_of(text) for text in accepted]


def fill_gap(sentence: str, words: str) -> str:
    """The sentence with its gap filled in."""
    return sentence.replace(GAP, words, 1)


def replace_mistake(sentence: str, mistake: str, words: str) -> str:
    """The sentence with its marked words replaced. The content check makes sure they are in it."""
    found = find_mistake(sentence, mistake)
    if found is None:
        raise ValueError(f"{mistake!r} is not in {sentence!r}")
    start, end = found
    return sentence[:start] + words + sentence[end:]


# --- What the player sees -----------------------------------------------------------------------


def _shuffler(shuffle_key: str, exercise_id: str) -> random.Random:
    # The key is the round's secret: the right option comes first in the file, so an order that
    # could be worked out from what the page knows would give the answer away. The same round shows
    # the same order after a reload; another round shows another one.
    return random.Random(f"{shuffle_key}:{exercise_id}")


def shown_options(shuffle_key: str, exercise_id: str, options: Sequence[str]) -> list[str]:
    """The options in the order this round shows them."""
    shown = list(options)
    _shuffler(shuffle_key, exercise_id).shuffle(shown)
    return shown


def chosen_partners(answer: str, partners: Sequence[str]) -> list[str | None]:
    """The partner the answer gives to each item of a matching exercise; None where it gives none of
    them. The page sends every partner once, but a request can hold anything."""
    by_words = {tuple(words_of(partner)): partner for partner in partners}
    parts = [tuple(words_of(part)) for part in answer.split(PAIR_MARK.strip())]
    # Not lined up with the items when there are too few or too many
    if len(parts) != len(partners):
        return [None] * len(partners)
    return [by_words.get(part) for part in parts]


def sentence_words(sentence: str, keep_capital: bool = False) -> tuple[list[str], str]:
    """The words of an ordering exercise and the mark that ends its sentence. The first word loses
    its capital, which would give the start away, unless it always has one ("I", a name)."""
    end = sentence[-1] if sentence[-1] in ".!?" else ""
    words = [word.strip(_WORD_EDGES) for word in sentence.split()]
    if not keep_capital:
        words[0] = words[0][:1].lower() + words[0][1:]
    return words, end


def shown_words(shuffle_key: str, exercise_id: str, words: Sequence[str], solutions: Collection[str]) -> list[str]:
    """The words mixed up, and never by chance already in a right order. The content check makes
    sure that they have a wrong order (has_wrong_order)."""
    right = {tuple(words_of(solution)) for solution in solutions}
    shuffler = _shuffler(shuffle_key, exercise_id)
    shown = list(words)
    for _ in range(_SHUFFLE_TRIES):
        shuffler.shuffle(shown)
        if tuple(words_of(" ".join(shown))) not in right:
            return shown
    # Nearly every order is right: take the first wrong one. All orders are different, so it is
    # found after as many tries as there are solutions.
    return next(order for order in _orders(words) if tuple(words_of(" ".join(order))) not in right)


def _orders(words: Sequence[str]) -> Iterator[list[str]]:
    """Every order of the words, each one once, also when words are the same for words_of."""
    copies: dict[tuple[str, ...], list[str]] = {}
    for word in words:
        copies.setdefault(tuple(words_of(word)), []).append(word)

    def orders(left: int) -> Iterator[list[str]]:
        if not left:
            yield []
        for same in copies.values():
            if same:
                word = same.pop()
                for rest in orders(left - 1):
                    yield [word, *rest]
                same.append(word)

    return orders(len(words))


def has_wrong_order(words: Sequence[str], solutions: Collection[str]) -> bool:
    """Whether the words can be put in an order that is not one of the solutions."""
    orders = factorial(len(words))
    for times in Counter(words).values():
        orders //= factorial(times)
    return orders > len({tuple(words_of(solution)) for solution in solutions})


# --- Choosing a round ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LastAnswer:
    """The player's latest answer to one exercise."""

    # Grows with time: the id of the stored answer
    order: int
    correct: bool


def pick_round(
    exercise_ids: Sequence[str],
    last_answers: Mapping[str, LastAnswer],
    rng: random.Random,
    size: int = ROUND_SIZE,
) -> list[str]:
    """The exercises of a new round: first those never answered (in a random order), then those
    answered wrong last time, then those answered right, the longest ago first in both. The chosen
    ones are mixed, so the new and the old exercises do not come in blocks."""
    new = [name for name in exercise_ids if name not in last_answers]
    rng.shuffle(new)
    seen = sorted((name for name in exercise_ids if name in last_answers), key=lambda name: last_answers[name].order)
    wrong = [name for name in seen if not last_answers[name].correct]
    right = [name for name in seen if last_answers[name].correct]
    chosen = (new + wrong + right)[:size]
    rng.shuffle(chosen)
    return chosen


def pick_mistakes(
    exercise_ids: Sequence[str],
    last_answers: Mapping[str, LastAnswer],
    rng: random.Random,
    size: int = ROUND_SIZE,
) -> list[str]:
    """The exercises of a round of mistakes (#186): only those whose latest answer was wrong, the
    longest ago first when there are too many, then mixed. Empty when no mistake is left."""
    wrong = [name for name in exercise_ids if name in last_answers and not last_answers[name].correct]
    chosen = sorted(wrong, key=lambda name: last_answers[name].order)[:size]
    rng.shuffle(chosen)
    return chosen


_SPACES = re.compile(r"\s+")


def clean_answer(answer: str) -> str:
    """The answer as it is stored and shown back: one line, no spaces around it."""
    return _SPACES.sub(" ", answer).strip()


def is_readable(answer: str) -> bool:
    """False for a text with control characters: nobody types them, and PostgreSQL cannot store
    the one with number 0."""
    return not any(unicodedata.category(character) == "Cc" for character in answer)
