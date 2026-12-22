"""Review deck (#121): the player's past mistakes as cards, repeated with a simple spaced repetition.

A card is one mistake (category, the wrong words and their correction). The same mistake made in
several messages is one card. The player writes the corrected words again; the answer is checked
here in Python, without the AI, against the stored correction. The rules and their numbers are
explained in docs/learning-engine.md ("Tekrar destesi"); every number is a constant below.

Reviews never change a skill score: the card shows the player's own mistake and its correction was
already shown to them, so writing it again is no new evidence about what they know. Practice
messages (#120) are left out of the scores for the same reason.

Everything here is a pure function over values, so each rule is tested without a database;
services/review.py loads the records and stores the result of an answer.
"""

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta

from app.engines.categories import SkillCategory

# Days until the next review after 1, 2, 3, ... correct answers in a row. One more correct answer
# after the last interval and the card is learned: it leaves the deck.
REVIEW_INTERVALS_DAYS = (1, 3, 7, 14)
# A wrong answer brings the card back the next day, with the count of correct answers back at 0
RETRY_AFTER_DAYS = 1
# At most this many cards are answered per day, so a player with many mistakes is not buried
CARDS_PER_DAY = 10
# Longer mistakes make poor cards (and are not shown as examples either, engines/learning.py)
CARD_MAX_CHARS = 120

_SPACES = re.compile(r"\s+")
# Punctuation that does not change the answer: at the ends of it, and the kind of quotes
_EDGE_PUNCTUATION = ".,!?;:\"'“”‘’«»()[]"
_QUOTES = str.maketrans({"’": "'", "‘": "'", "`": "'", "“": '"', "”": '"'})


def normalize_answer(text: str) -> str:
    """The text as the check compares it: case, extra spaces, curly quotes and the punctuation at
    its ends do not count. "  I WENT home. " and "I went home" are the same answer."""
    text = unicodedata.normalize("NFKC", text).translate(_QUOTES)
    text = _SPACES.sub(" ", text).strip().strip(_EDGE_PUNCTUATION).strip()
    return text.casefold()


def card_key(category: str, original: str, corrected: str) -> str:
    """What makes two mistakes the same card. Stored with the card's review state, so it stays the
    same when the player makes the mistake again in a later message."""
    return "\x1f".join((str(category), normalize_answer(original), normalize_answer(corrected)))


def can_be_card(original: str, corrected: str) -> bool:
    """A mistake becomes a card when there is something to write: a correction that differs from
    the original, neither of them too long to read on a card."""
    wrong, right = normalize_answer(original), normalize_answer(corrected)
    # The normalized length counts too: it is what the card's key is made of
    if max(len(original), len(corrected), len(wrong), len(right)) > CARD_MAX_CHARS:
        return False
    return bool(wrong) and bool(right) and wrong != right


def find_mistake(sentence: str, original: str) -> tuple[int, int] | None:
    """Where the mistake's words are in the player's sentence: the first place they appear as whole
    words, case ignored; None when the AI did not quote them word for word.

    The match is made on the sentence itself, not on a lowercased copy, so the positions stay right
    for letters whose lowercase form is longer (the Turkish "İ"); and "is" is not found inside "This",
    nor "can" inside "can't".
    """
    words = original.strip()
    if not words:
        return None
    # A word character at the edge of the quote must not continue a longer word in the sentence,
    # and an apostrophe between letters belongs to the word: "can" is not found in "can't"
    before = r"(?<!\w)(?<!\w['’])" if re.match(r"\w", words) else ""
    after = r"(?!\w)(?!['’]\w)" if re.search(r"\w$", words) else ""
    match = re.search(before + re.escape(words) + after, sentence, re.IGNORECASE)
    return match.span() if match else None


def utf16_span(text: str, span: tuple[int, int]) -> tuple[int, int]:
    """The same place counted as JavaScript counts it (UTF-16 code units), so the page's slice()
    finds it even after an emoji in the text."""
    start, end = (len(text[:at].encode("utf-16-le")) // 2 for at in span)
    return start, end


def corrected_sentence(sentence: str, original: str, corrected: str) -> str | None:
    """The player's sentence with this one mistake corrected (find_mistake); None when the mistake
    is not quoted word for word in the sentence."""
    found = find_mistake(sentence, original)
    if found is None:
        return None
    start, end = found
    return sentence[:start] + corrected.strip() + sentence[end:]


def is_correct_answer(answer: str, corrected: str, sentence: str | None = None, original: str = "") -> bool:
    """Whether the player wrote the correction. The corrected words alone are enough; the whole
    sentence with the mistake corrected is accepted too, since that is also writing it correctly."""
    given = normalize_answer(answer)
    if not given:
        return False
    if given == normalize_answer(corrected):
        return True
    whole = corrected_sentence(sentence, original, corrected) if sentence else None
    return whole is not None and given == normalize_answer(whole)


@dataclass(frozen=True)
class ReviewState:
    """Where a card stands in the spaced repetition. A card never answered has no state yet."""

    # Correct answers in a row since the last wrong one
    streak: int
    # The day the card is shown again; None once it is learned
    due_on: date | None
    last_reviewed_on: date | None
    reviews: int
    correct_reviews: int

    @property
    def learned(self) -> bool:
        return self.due_on is None


NEW_STATE = ReviewState(streak=0, due_on=None, last_reviewed_on=None, reviews=0, correct_reviews=0)


def next_state(state: ReviewState | None, correct: bool, today: date) -> ReviewState:
    """The card's state after an answer given today.

    Correct: the next review comes later each time (REVIEW_INTERVALS_DAYS), and the answer after the
    last interval makes the card learned. Wrong: the card comes back tomorrow and starts again.
    """
    state = state or NEW_STATE
    counted = replace(state, last_reviewed_on=today, reviews=state.reviews + 1)
    if not correct:
        return replace(counted, streak=0, due_on=today + timedelta(days=RETRY_AFTER_DAYS))
    streak = state.streak + 1
    due_on = None if streak > len(REVIEW_INTERVALS_DAYS) else today + timedelta(days=REVIEW_INTERVALS_DAYS[streak - 1])
    return replace(counted, streak=streak, due_on=due_on, correct_reviews=state.correct_reviews + 1)


@dataclass(frozen=True)
class CardMistake:
    """The latest mistake behind a card, as the deck shows it."""

    error_id: int
    category: SkillCategory
    original: str
    corrected: str
    explanation: str
    # The player's message the mistake was found in
    sentence: str
    quest_title: str
    # The language the explanation was written in (#133): "tr" or "en"
    explanation_language: str = "tr"


@dataclass(frozen=True)
class Card:
    key: str
    mistake: CardMistake
    state: ReviewState | None

    @property
    def is_new(self) -> bool:
        return self.state is None


@dataclass(frozen=True)
class Deck:
    # Today's cards in the order they are shown: the ones due first (oldest due day first), then
    # new ones (oldest mistake first), at most what is left of today's CARDS_PER_DAY
    today: tuple[Card, ...]
    answered_today: int
    # Cards waiting for a later day; cards that could be reviewed today but are over CARDS_PER_DAY
    # (they wait for the next day); and cards already learned
    later: int
    over_limit: int
    learned: int
    # The first day after today with a card due; None when nothing is waiting
    next_due_on: date | None


def build_cards(mistakes: Iterable[CardMistake], states: dict[str, ReviewState]) -> list[Card]:
    """One card per distinct mistake, oldest first; each card shows its latest occurrence.

    `mistakes` must come oldest first. Mistakes that cannot be cards (can_be_card) are left out.
    """
    first_seen: dict[str, int] = {}
    latest: dict[str, CardMistake] = {}
    for mistake in mistakes:
        if not can_be_card(mistake.original, mistake.corrected):
            continue
        key = card_key(mistake.category, mistake.original, mistake.corrected)
        first_seen.setdefault(key, len(first_seen))
        latest[key] = mistake
    ordered = sorted(latest, key=first_seen.__getitem__)
    return [Card(key, latest[key], states.get(key)) for key in ordered]


def build_deck(cards: Sequence[Card], today: date) -> Deck:
    """Today's deck from every card of the player (build_cards)."""
    answered = sum(1 for card in cards if card.state and card.state.last_reviewed_on == today)
    due = sorted(
        (card for card in cards if card.state and not card.state.learned and card.state.due_on <= today),
        key=lambda card: card.state.due_on,
    )
    # A card answered today is due again tomorrow at the earliest, so it is never in `due` twice
    new = [card for card in cards if card.is_new]
    room = max(0, CARDS_PER_DAY - answered)
    shown = (due + new)[:room]
    waiting = [card.state.due_on for card in cards if card.state and not card.state.learned and card.state.due_on > today]
    return Deck(
        today=tuple(shown),
        answered_today=answered,
        later=len(waiting),
        over_limit=len(due) + len(new) - len(shown),
        learned=sum(1 for card in cards if card.state and card.state.learned),
        next_due_on=min(waiting, default=None),
    )
