"""Listen and write (#187): the player hears a sentence and writes what they heard.

compare() lines the written words up with the spoken ones and says which are right, missing, extra or
different. It checks what was heard, not how it is written: case, punctuation, a forgotten apostrophe,
British or American spelling, a number as a figure, "lunch time" for "lunchtime" and short or long forms
("doesn't", "does not") are all right. The rules are explained in docs/learning-engine.md ("Dinleyip yazma").

Nothing here changes a skill score, XP, badges, trust or the story, and nothing is stored. Everything is
a pure function over values.
"""

import random
import re
import unicodedata
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from enum import StrEnum
from functools import lru_cache

# Sentences in one round
ROUND_SIZE = 8
# Longer answers are refused: the longest sentence is far shorter
ANSWER_MAX_CHARS = 300


class WordStatus(StrEnum):
    RIGHT = "right"
    # Spoken, but not written
    MISSING = "missing"
    # Written, but not spoken
    EXTRA = "extra"
    # Another word was written in its place
    DIFFERENT = "different"


@dataclass(frozen=True)
class WordResult:
    status: WordStatus
    # The spoken words, as the sentence writes them; empty for an extra word
    expected: str
    # The player's words; empty for a missing one
    written: str


@dataclass(frozen=True)
class Comparison:
    words: tuple[WordResult, ...]
    # Of the sentence's own words
    right: int
    total: int

    @property
    def correct(self) -> bool:
        """Every word is right and there is none too many."""
        return all(word.status == WordStatus.RIGHT for word in self.words)


# --- Words that sound the same ---------------------------------------------------------------------

_NEGATED = "do does did is are was were has have had would could should must need might".split()
_PRONOUNS = "i you he she it we they".split()
_QUESTIONS = "that there here what who where when how".split()


def _short_forms() -> dict[str, frozenset[tuple[str, str]]]:
    forms: dict[str, set[tuple[str, str]]] = {
        "can't": {("can", "not")},
        "cannot": {("can", "not")},
        "won't": {("will", "not")},
        "shan't": {("shall", "not")},
        "let's": {("let", "us")},
        "i'm": {("i", "am")},
    }
    for verb in _NEGATED:
        forms[f"{verb}n't"] = {(verb, "not")}
    for verb in ("could", "should", "would", "must", "might"):
        forms[f"{verb}'ve"] = {(verb, "have")}
    for word in ("you", "we", "they"):
        forms[f"{word}'re"] = {(word, "are")}
    for word in ("i", "you", "we", "they"):
        forms[f"{word}'ve"] = {(word, "have")}
    for word in (*_PRONOUNS, "that", "there", "who"):
        forms[f"{word}'ll"] = {(word, "will")}
        forms[f"{word}'d"] = {(word, "would"), (word, "had")}
    # After any other word "'s" is the owner's: "Alex's flat" is not "Alex is flat"
    for word in ("he", "she", "it", *_QUESTIONS):
        forms[f"{word}'s"] = {(word, "is"), (word, "has")}
    return {short: frozenset(long) for short, long in forms.items()}


SHORT_FORMS = _short_forms()
# Without its apostrophe each of these is another word, which sounds different: "we're" and "were"
_OTHER_WORDS = frozenset({"hell", "id", "ill", "shed", "shell", "wed", "well", "were"})
_WITH_APOSTROPHE = {
    plain: short for short in SHORT_FORMS if (plain := short.replace("'", "")) not in {short, "its", *_OTHER_WORDS}
}

_SMALL = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty"
).split()
_NUMBERS = {str(number): word for number, word in enumerate(_SMALL)} | {
    "30": "thirty", "40": "forty", "50": "fifty", "60": "sixty", "70": "seventy", "80": "eighty", "90": "ninety",
}  # fmt: skip
# Other spellings of a word that is said the same
_SPELLINGS = {
    "apologize": "apologise", "canceled": "cancelled", "center": "centre", "color": "colour", "colors": "colours", "favorite": "favourite",
    "gray": "grey", "neighbor": "neighbour", "neighborhood": "neighbourhood", "neighbors": "neighbours",
    "ok": "okay", "organize": "organise", "organized": "organised", "practicing": "practising",
    "realize": "realise", "realized": "realised", "theater": "theatre", "traveler": "traveller",
    "travelers": "travellers",
}  # fmt: skip

_APOSTROPHES = str.maketrans({"’": "'", "‘": "'", "`": "'", "´": "'", "ʼ": "'"})
_BETWEEN_WORDS = re.compile(r"[\s\-‐‑–—/…]+|\.{2,}")
_EDGES = re.compile(r"^\W+|\W+$")


@dataclass(frozen=True)
class _Word:
    shown: str
    # What is compared
    key: str


def _words(text: str) -> list[_Word]:
    text = unicodedata.normalize("NFC", text).translate(_APOSTROPHES)
    words = []
    for part in _BETWEEN_WORDS.split(text):
        shown = _EDGES.sub("", part)
        if not shown:
            continue
        # Without accents: "cafe" is "café"
        key = "".join(letter for letter in unicodedata.normalize("NFKD", shown.casefold()) if letter.isalnum() or letter == "'")
        key = _WITH_APOSTROPHE.get(key, key)
        words.append(_Word(shown, _NUMBERS.get(key) or _SPELLINGS.get(key, key)))
    return words


def _same_word(one: str, other: str) -> bool:
    if one == other:
        return True
    if SHORT_FORMS.get(one, frozenset()) & SHORT_FORMS.get(other, frozenset()):
        return True
    # Only the apostrophe is forgotten: "neighbours" for "neighbour's", "oclock" for "o'clock"
    plain_one, plain_other = one.replace("'", ""), other.replace("'", "")
    return plain_one == plain_other and plain_one not in _OTHER_WORDS


def _same(expected: Sequence[_Word], written: Sequence[_Word]) -> bool:
    """Whether one word is another one, or two written together or as their short form."""
    if len(expected) == len(written) == 1:
        return _same_word(expected[0].key, written[0].key)
    short, long = (expected, written) if len(expected) == 1 else (written, expected)
    keys = tuple(word.key for word in long)
    # "lunch time" is "lunchtime"
    return "".join(keys) == short[0].key or keys in SHORT_FORMS.get(short[0].key, frozenset())


def spoken_words(text: str) -> tuple[str, ...]:
    """The words of a text, the same for two texts that sound the same."""
    words: list[str] = []
    for word in _words(text):
        words += min(SHORT_FORMS.get(word.key, {(word.key,)}))
    return tuple(words)


# --- Lining the words up ---------------------------------------------------------------------------

# How many spoken and written words one step takes
_STEPS_RIGHT = ((1, 1), (1, 2), (2, 1))


def compare(sentence: str, answer: str) -> Comparison:
    """The answer against the spoken sentence, word by word, with as few mistakes as possible. Between
    equally good ways the one that pairs the most similar words wins: "work" goes with "walk"."""
    expected, written = _words(sentence), _words(answer)

    @lru_cache(maxsize=None)
    def best(i: int, j: int) -> tuple[float, tuple[WordResult, ...]]:
        """The cost and the results of everything before spoken word i and written word j."""
        if i == j == 0:
            return 0.0, ()
        ways = []

        def add(a: int, b: int, cost: float, status: WordStatus) -> None:
            before_cost, before = best(i - a, j - b)
            step = WordResult(status, _text(expected[i - a : i]), _text(written[j - b : j]))
            ways.append((before_cost + cost, (*before, step)))

        for a, b in _STEPS_RIGHT:
            if i >= a and j >= b and _same(expected[i - a : i], written[j - b : j]):
                add(a, b, 0, WordStatus.RIGHT)
        if i and j:
            likeness = SequenceMatcher(None, expected[i - 1].key, written[j - 1].key).ratio()
            add(1, 1, 1.5 - likeness / 2, WordStatus.DIFFERENT)
        if i:
            add(1, 0, 1, WordStatus.MISSING)
        if j:
            add(0, 1, 1, WordStatus.EXTRA)
        return min(ways, key=lambda way: way[0])

    # From the start on, so a long answer never recurses deeper than one word
    for i in range(len(expected) + 1):
        for j in range(len(written) + 1):
            best(i, j)
    words = best(len(expected), len(written))[1]
    right = sum(len(_words(word.expected)) for word in words if word.status == WordStatus.RIGHT)
    return Comparison(words, right, len(expected))


def _text(words: Sequence[_Word]) -> str:
    return " ".join(word.shown for word in words)


# --- Choosing a round ------------------------------------------------------------------------------


def pick_round(ids: Sequence[str], skip: Collection[str], rng: random.Random, size: int = ROUND_SIZE) -> list[str]:
    """The sentences of a round in a random order. Those of the round before (skip) come only when
    there are not enough others."""
    fresh = [name for name in ids if name not in skip]
    heard = [name for name in ids if name in skip]
    rng.shuffle(fresh)
    rng.shuffle(heard)
    return (fresh + heard)[:size]
