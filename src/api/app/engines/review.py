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


def find_mistake(sentence: str, original: str, taken: Iterable[tuple[int, int]] = ()) -> tuple[int, int] | None:
    """Where the mistake's words are in the player's sentence: the first place they appear as whole
    words, case ignored; None when the AI did not quote them word for word. A place that overlaps
    one of `taken` (other mistakes of the same message) is passed over.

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
    taken = tuple(taken)
    for match in re.finditer(before + re.escape(words) + after, sentence, re.IGNORECASE):
        start, end = match.span()
        if all(end <= other_start or start >= other_end for other_start, other_end in taken):
            return start, end
    return None


def utf16_span(text: str, span: tuple[int, int]) -> tuple[int, int]:
    """The same place counted as JavaScript counts it (UTF-16 code units), so the page's slice()
    finds it even after an emoji in the text."""
    start, end = (len(text[:at].encode("utf-16-le")) // 2 for at in span)
    return start, end


def _with_corrections(sentence: str, corrections: dict[tuple[int, int], str]) -> str:
    # From the end to the start, so the places still to be replaced do not move
    for (start, end), corrected in sorted(corrections.items(), reverse=True):
        sentence = sentence[:start] + corrected.strip() + sentence[end:]
    return sentence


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
    # The other mistakes of the same message as (original, corrected), split at this one: those the
    # AI listed before it and after it
    before: tuple[tuple[str, str], ...] = ()
    after: tuple[tuple[str, str], ...] = ()


def _place(sentence: str, pairs: Sequence[tuple[str, str]], taken: Iterable[tuple[int, int]] = ()) -> dict[int, tuple[int, int]]:
    """The place in the sentence of each mistake that has one, by its position in `pairs`.

    Longer quotes choose first, so of "of" and "of take" the one that corrects more wins; quotes of
    the same length keep the AI's order: of "I go … she go", the second "go" belongs to the second
    mistake. The conversation page marks them the same way (js/components/notebook.js).
    """
    places: dict[int, tuple[int, int]] = {}
    taken = list(taken)
    for index in sorted(range(len(pairs)), key=lambda index: -len(pairs[index][0].strip())):
        found = find_mistake(sentence, pairs[index][0], taken)
        if found:
            places[index] = found
            taken.append(found)
    return places


def _places(mistake: CardMistake) -> tuple[tuple[int, int] | None, dict[tuple[int, int], str]]:
    """Where the card's own mistake is, and the places of the message's other mistakes with their
    corrections. The own mistake is never lost to an overlap: if a longer one covers it, it goes first."""
    pairs = [*mistake.before, (mistake.original, mistake.corrected), *mistake.after]
    at = len(mistake.before)
    places = _place(mistake.sentence, pairs)
    if at not in places:
        own = find_mistake(mistake.sentence, mistake.original)
        if own is None:
            return None, {}
        others = [(original, corrected) for index, (original, corrected) in enumerate(pairs) if index != at]
        return own, {place: others[index][1] for index, place in _place(mistake.sentence, others, [own]).items()}
    return places[at], {place: pairs[index][1] for index, place in places.items() if index != at}


def mistake_place(mistake: CardMistake) -> tuple[int, int] | None:
    """Where the card's mistake is in the player's sentence; None when it is not quoted word for word."""
    return _places(mistake)[0]


def corrected_sentence(mistake: CardMistake) -> str | None:
    """The player's sentence with every mistake of the message corrected, so the page never shows a
    wrong sentence as the right one; None when the card's own mistake is not quoted in it."""
    if find_mistake(mistake.sentence, mistake.original) is None:
        return None
    pairs = [*mistake.before, (mistake.original, mistake.corrected), *mistake.after]
    places = _place(mistake.sentence, pairs)
    return _with_corrections(mistake.sentence, {place: pairs[index][1] for index, place in places.items()})


def is_correct_answer(answer: str, mistake: CardMistake) -> bool:
    """Whether the player wrote the correction. The corrected words alone are enough; the whole
    sentence with the mistake corrected is accepted too, since that is also writing it correctly.
    The card asks about one mistake: the message's other mistakes may be corrected or left as they were."""
    given = normalize_answer(answer)
    if not given:
        return False
    if given == normalize_answer(mistake.corrected):
        return True
    own, others = _places(mistake)
    if own is None:
        return False
    # The sentence the page shows as the right one is always right, also when a longer mistake covers this one
    if given == normalize_answer(corrected_sentence(mistake)):
        return True
    # The sentence, read from left to right, with every way it may be written so far. Only the ways
    # the answer still agrees with are kept, so many mistakes in one message stay cheap to check.
    ways = {""}
    cursor = 0
    for (start, end), corrected in sorted({**others, own: mistake.corrected}.items()):
        between = mistake.sentence[cursor:start]
        written = {corrected.strip()} if (start, end) == own else {corrected.strip(), mistake.sentence[start:end]}
        ways = {way + between + words for way in ways for words in written}
        ways = {way for way in ways if given.startswith(normalize_answer(way))}
        cursor = end
    return any(given == normalize_answer(way + mistake.sentence[cursor:]) for way in ways)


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
