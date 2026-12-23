"""The review deck's rules (#121, engines/review.py): pure functions, no database."""

from dataclasses import replace
from datetime import date, timedelta

import pytest

from app.engines.categories import SkillCategory
from app.engines.review import (
    CARD_MAX_CHARS,
    CARDS_PER_DAY,
    NEW_STATE,
    RETRY_AFTER_DAYS,
    REVIEW_INTERVALS_DAYS,
    CardMistake,
    ReviewState,
    build_cards,
    build_deck,
    can_be_card,
    card_key,
    corrected_sentence,
    find_mistake,
    is_correct_answer,
    mistake_place,
    next_state,
    normalize_answer,
)

TODAY = date(2026, 12, 21)
PAST = SkillCategory.PAST_SIMPLE


def mistake(error_id: int, original: str = "I arrive", corrected: str = "I arrived", category=PAST) -> CardMistake:
    return CardMistake(
        error_id=error_id,
        category=category,
        original=original,
        corrected=corrected,
        explanation="Geçmiş zaman için -ed eklenir.",
        sentence=f"Yesterday {original} in London.",
        quest_title="The Job Interview",
    )


def in_sentence(sentence: str, original: str, corrected: str, before=(), after=()) -> CardMistake:
    return replace(mistake(1, original, corrected), sentence=sentence, before=tuple(before), after=tuple(after))


def state(due_on: date | None, last_reviewed_on: date | None = None, streak: int = 1) -> ReviewState:
    return ReviewState(streak=streak, due_on=due_on, last_reviewed_on=last_reviewed_on, reviews=streak, correct_reviews=streak)


# --- checking an answer -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "answer",
    ["I arrived", "i arrived", "  I  arrived. ", "I arrived!", "“I arrived”", "Yesterday I arrived in London."],
)
def test_the_correction_is_accepted_whatever_the_case_spaces_and_end_punctuation(answer):
    assert is_correct_answer(answer, in_sentence("Yesterday I arrive in London.", "I arrive", "I arrived"))


@pytest.mark.parametrize("answer", ["I arrive", "I arrived yesterday", "", "   ", ".", "Yesterday I arrive in London."])
def test_a_wrong_or_empty_answer_is_not_accepted(answer):
    assert not is_correct_answer(answer, in_sentence("Yesterday I arrive in London.", "I arrive", "I arrived"))


def test_curly_and_straight_apostrophes_are_the_same_answer():
    assert is_correct_answer("I don’t like it", mistake(1, corrected="I don't like it"))
    assert normalize_answer("It’s OK") == normalize_answer("it's ok")


def test_the_whole_sentence_only_counts_when_the_mistake_is_quoted_in_it():
    # The AI quoted words that are not in the message: only the corrected words are accepted
    assert corrected_sentence(in_sentence("I go home yesterday.", "I goes", "I went")) is None
    assert not is_correct_answer("I went home yesterday.", in_sentence("I go home yesterday.", "I goes", "I went"))
    assert is_correct_answer("I went", in_sentence("I go home yesterday.", "I goes", "I went"))


def test_the_corrected_sentence_replaces_the_first_place_the_mistake_appears_case_ignored():
    assert corrected_sentence(in_sentence("My name are Deniz.", "my name are", "my name is")) == "my name is Deniz."


# --- which mistakes become cards --------------------------------------------------------------


def test_a_card_needs_a_real_correction_that_is_short_enough():
    assert can_be_card("in Monday", "on Monday")
    assert not can_be_card("I go", "i go.")
    assert not can_be_card("", "on Monday")
    assert not can_be_card("x" * (CARD_MAX_CHARS + 1), "on Monday")


def test_the_same_mistake_in_several_messages_is_one_card_showing_the_latest():
    cards = build_cards([mistake(1), mistake(2, "in Monday", "on Monday"), mistake(3, "i ARRIVE", "I arrived.")], {})

    assert [card.mistake.error_id for card in cards] == [3, 2]
    assert cards[0].key == card_key(PAST, "I arrive", "I arrived")


def test_a_card_finds_its_review_state_by_key():
    key = card_key(PAST, "I arrive", "I arrived")
    cards = build_cards([mistake(1)], {key: state(TODAY)})

    assert cards[0].state == state(TODAY)
    assert not cards[0].is_new


def test_the_same_words_in_another_skill_are_another_card():
    cards = build_cards([mistake(1), mistake(2, category=SkillCategory.VOCABULARY_USAGE)], {})

    assert len(cards) == 2


# --- spaced repetition ------------------------------------------------------------------------


def test_each_correct_answer_waits_longer_and_the_last_one_makes_the_card_learned():
    current, day, waits = None, TODAY, []
    for _ in REVIEW_INTERVALS_DAYS:
        current = next_state(current, True, day)
        waits.append((current.due_on - day).days)
        day = current.due_on

    assert waits == list(REVIEW_INTERVALS_DAYS)
    learned = next_state(current, True, day)
    assert learned.learned and learned.due_on is None
    assert (learned.reviews, learned.correct_reviews) == (len(REVIEW_INTERVALS_DAYS) + 1,) * 2


def test_a_wrong_answer_brings_the_card_back_tomorrow_and_starts_again():
    after = next_state(state(TODAY, streak=3), False, TODAY)

    assert after.due_on == TODAY + timedelta(days=RETRY_AFTER_DAYS)
    assert (after.streak, after.last_reviewed_on) == (0, TODAY)
    assert (after.reviews, after.correct_reviews) == (4, 3)


def test_a_first_answer_starts_from_a_new_state():
    assert next_state(None, True, TODAY) == next_state(NEW_STATE, True, TODAY)
    assert next_state(None, True, TODAY).due_on == TODAY + timedelta(days=REVIEW_INTERVALS_DAYS[0])


# --- today's deck -----------------------------------------------------------------------------


def cards_with(states: list[ReviewState | None]):
    mistakes = [mistake(index + 1, f"I arrive {index}", f"I arrived {index}") for index in range(len(states))]
    keyed = {
        card_key(m.category, m.original, m.corrected): s for m, s in zip(mistakes, states, strict=True) if s is not None
    }
    return build_cards(mistakes, keyed)


def test_cards_due_come_first_oldest_due_first_then_new_ones():
    cards = cards_with([None, state(TODAY), state(TODAY - timedelta(days=2)), state(TODAY + timedelta(days=3))])

    deck = build_deck(cards, TODAY)

    assert [card.mistake.error_id for card in deck.today] == [3, 2, 1]
    assert (deck.later, deck.over_limit, deck.learned) == (1, 0, 0)
    assert deck.next_due_on == TODAY + timedelta(days=3)


def test_a_learned_card_leaves_the_deck():
    deck = build_deck(cards_with([state(None, TODAY - timedelta(days=5), streak=5)]), TODAY)

    assert (deck.today, deck.learned, deck.later, deck.next_due_on) == ((), 1, 0, None)


def test_at_most_cards_per_day_are_shown_and_the_answers_of_today_count():
    new_ones = [None] * (CARDS_PER_DAY + 3)
    deck = build_deck(cards_with(new_ones), TODAY)
    assert (len(deck.today), deck.over_limit) == (CARDS_PER_DAY, 3)

    answered = [state(TODAY + timedelta(days=1), TODAY)] * 4
    deck = build_deck(cards_with(answered + new_ones), TODAY)
    assert (deck.answered_today, len(deck.today)) == (4, CARDS_PER_DAY - 4)
    assert deck.later == 4


def test_a_card_answered_today_is_never_in_todays_deck_again():
    deck = build_deck(cards_with([state(TODAY + timedelta(days=1), TODAY, streak=0)]), TODAY)

    assert deck.today == ()
    assert deck.answered_today == 1


# --- where the mistake is (GPT review, round 1) ------------------------------------------------


def test_the_mistake_is_found_as_whole_words_not_inside_another_word():
    assert find_mistake("This morning they is late.", "is") == (18, 20)
    assert corrected_sentence(in_sentence("This morning they is late.", "is", "are")) == "This morning they are late."
    assert is_correct_answer("This morning they are late", in_sentence("This morning they is late.", "is", "are"))
    assert not is_correct_answer("Thare morning they is late", in_sentence("This morning they is late.", "is", "are"))


def test_a_quote_that_is_only_part_of_a_word_is_not_found():
    assert find_mistake("I goed home.", "go") is None
    assert corrected_sentence(in_sentence("I goed home.", "go", "went")) is None


def test_letters_with_a_longer_lowercase_form_do_not_move_the_place():
    # "İ".casefold() is two characters: positions are taken on the sentence itself
    assert corrected_sentence(in_sentence("İpek go home.", "go", "goes")) == "İpek goes home."
    assert corrected_sentence(in_sentence("Straße ist go", "go", "goes")) == "Straße ist goes"


def test_a_quote_with_punctuation_at_its_ends_is_still_found():
    assert find_mistake('"Hi" he say.', '"Hi" he say') == (0, 11)
    assert find_mistake("Where you live?", "Where you live?") == (0, 15)


def test_a_word_is_not_found_inside_a_word_with_an_apostrophe():
    # "can" in "can't" (straight and curly apostrophe) is part of another word (GPT review, round 2)
    assert corrected_sentence(in_sentence("I can't run now, but I can last year.", "can", "could")) == (
        "I can't run now, but I could last year."
    )
    assert corrected_sentence(in_sentence("I can’t run now, but I can last year.", "can", "could")) == (
        "I can’t run now, but I could last year."
    )
    # A quote mark next to the words does not hide them
    assert corrected_sentence(in_sentence("She say 'hello'", "She say", "She says")) == "She says 'hello'"
    assert find_mistake("'Where you live?' I ask", "Where you live?") == (1, 16)


# --- several mistakes in one message ----------------------------------------------------------

TWO = "Every morning I drinks tea and I goes to work by bus."
DRINKS, GOES = ("I drinks", "I drink"), ("I goes", "I go")


@pytest.mark.parametrize(
    "card",
    [in_sentence(TWO, *DRINKS, after=[GOES]), in_sentence(TWO, *GOES, before=[DRINKS])],
    ids=["first mistake", "second mistake"],
)
def test_the_whole_sentence_has_every_mistake_of_the_message_corrected(card):
    right = "Every morning I drink tea and I go to work by bus."

    assert corrected_sentence(card) == right
    assert is_correct_answer(right, card)


def test_the_other_mistakes_may_be_left_but_not_the_one_the_card_asks_about():
    card = in_sentence(TWO, *DRINKS, after=[GOES])

    assert is_correct_answer("Every morning I drink tea and I goes to work by bus.", card)
    assert not is_correct_answer("Every morning I drinks tea and I go to work by bus.", card)
    assert not is_correct_answer(TWO, card)
    assert not is_correct_answer("Every morning I drink tea and I went to work by bus.", card)


def test_the_same_words_twice_belong_to_one_mistake_each():
    sentence = "Yesterday I go home and she go home."
    went, goes = ("go", "went"), ("go", "goes")

    first, second = in_sentence(sentence, *went, after=[goes]), in_sentence(sentence, *goes, before=[went])

    assert corrected_sentence(first) == corrected_sentence(second) == "Yesterday I went home and she goes home."
    assert (mistake_place(first), mistake_place(second)) == ((12, 14), (28, 30))


def test_a_mistake_inside_a_longer_one_shows_the_longer_correction():
    sentence = "I was responsible of take orders."
    narrow, wide = ("of", "for"), ("of take", "for taking")
    card = in_sentence(sentence, *narrow, after=[wide])

    assert mistake_place(card) == (18, 20)
    for mistake_card in (card, in_sentence(sentence, *wide, before=[narrow])):
        assert corrected_sentence(mistake_card) == "I was responsible for taking orders."
        assert is_correct_answer("I was responsible for taking orders.", mistake_card)
    # The card's own words corrected and nothing else is still a right answer
    assert is_correct_answer("I was responsible for take orders.", card)


def test_a_mistake_the_ai_did_not_quote_does_not_change_the_sentence():
    card = in_sentence("She go home.", "go", "goes", before=[("we was", "we were")])

    assert corrected_sentence(card) == "She goes home."


def test_many_mistakes_in_one_message_are_checked_quickly():
    words = [(f"bad{index}", f"good{index}") for index in range(40)]
    sentence = " ".join(original for original, _ in words)
    card = in_sentence(sentence, *words[0], after=words[1:])

    assert is_correct_answer(corrected_sentence(card), card)
    assert not is_correct_answer(sentence, card)
