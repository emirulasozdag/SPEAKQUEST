"""The exercise workshop's pure rules (#176): comparing answers, mixing words, choosing a round."""

import random
from itertools import permutations

import pytest

from app.engines.exercises import (
    ROUND_SIZE,
    LastAnswer,
    chosen_partners,
    clean_answer,
    fill_gap,
    has_wrong_order,
    is_readable,
    pick_round,
    replace_mistake,
    same_words,
    sentence_words,
    shown_options,
    shown_words,
    words_of,
)

IDS = [f"x_{number:02d}" for number in range(30)]


# --- comparing answers --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "answer",
    [
        "doesn't eat",
        "  DOESN'T   eat ",
        "doesn’t eat",
        "doesn´t eat",
        "doesnʼt eat",
        "doesn't eat.",
        "'doesn't eat'",
        "'doesn't eat'.",
        "‘doesn’t eat’.",
        "“doesn't eat”.",
        "('doesn't eat')",
    ],
)
def test_case_spaces_quotes_and_punctuation_do_not_matter(answer):
    assert same_words(answer, ["does not eat", "doesn't eat"])


@pytest.mark.parametrize("answer", ["", "   ", "...", "doesnt eat", "don't eat", "doesn't eats", "eat", "doesn't"])
def test_other_answers_are_wrong(answer):
    assert not same_words(answer, ["doesn't eat"])


@pytest.mark.parametrize(
    ("answer", "accepted"),
    [
        ("Everyone is coat is wet.", "Everyone's coat is wet."),
        ("I know where she's when it rains.", "I know where she is when it rains."),
        ("She is finished.", "She's finished."),
        ("does not eat", "doesn't eat"),
    ],
)
def test_short_forms_are_not_guessed(answer, accepted):
    assert not same_words(answer, [accepted])
    assert same_words(answer, [accepted, answer])


def test_words_of_drops_the_punctuation_around_words_only():
    assert words_of('Well, "Mia\'s" bus leaves at 23:45, right?') == ["well", "mia's", "bus", "leaves", "at", "23:45", "right"]


def test_filling_the_gap_and_replacing_the_mistake():
    assert fill_gap("He ___ meat.", "doesn't eat") == "He doesn't eat meat."
    assert replace_mistake("They is at this café.", "is", "are") == "They are at this café."


def test_replacing_words_that_are_not_there_is_an_error():
    with pytest.raises(ValueError, match="is not in"):
        replace_mistake("They are here.", "is", "are")


def test_a_stored_answer_is_one_clean_line():
    assert clean_answer("  I \n am\there ") == "I am here"


def test_an_answer_with_control_characters_is_not_readable():
    assert is_readable("doesn’t eat – ığüşöç")
    assert not is_readable("is\x00") and not is_readable("\x1bis")


# --- what the page shows ------------------------------------------------------------------------


def test_the_first_word_loses_its_capital_and_the_end_mark_is_apart():
    assert sentence_words("Do you work in London?") == (["do", "you", "work", "in", "London"], "?")


def test_a_name_or_i_keeps_its_capital():
    assert sentence_words("I live here.", keep_capital=True) == (["I", "live", "here"], ".")


def test_commas_are_not_shown_because_they_would_give_the_order_away():
    assert sentence_words("The more he works, the less he sleeps.")[0][3:5] == ["works", "the"]


def test_options_keep_their_order_within_a_round_and_change_between_rounds():
    options = ["is", "are", "am", "be"]
    orders = {tuple(shown_options(f"key {number}", "x", options)) for number in range(60)}

    assert shown_options("key", "x", options) == shown_options("key", "x", options)
    assert all(sorted(order) == sorted(options) for order in orders)
    # The right answer (the first one) is found at every place
    assert {order.index("is") for order in orders} == {0, 1, 2, 3}
    assert options == ["is", "are", "am", "be"]


def test_the_partners_are_read_in_the_order_of_the_items():
    partners = ["not far", "below", "it's here.", "at the back"]

    assert chosen_partners("not far / below / it's here. / at the back", partners) == partners
    # Compared like every other answer: capitals, spaces, quotes and punctuation do not count
    assert chosen_partners("Not  far./BELOW / it’s here / “at the back”", partners) == partners
    assert chosen_partners("below / not far / it's here / at the back", partners) == ["below", "not far", *partners[2:]]
    # A partner given twice is chosen twice, and something else is no partner
    assert chosen_partners("below / below / above / ", partners) == ["below", "below", None, None]


@pytest.mark.parametrize("answer", ["", "zzz", "not far", "not far / below / it's here", "not far / below / it's here / at the back / below"])
def test_an_answer_that_is_not_one_partner_for_each_item_has_none(answer):
    assert chosen_partners(answer, ["not far", "below", "it's here", "at the back"]) == [None] * 4


def test_the_words_never_come_in_a_right_order():
    words, solutions = ["Mia", "often", "swims"], ["Mia often swims.", "Often Mia swims.", "Mia swims often."]
    right = {("mia", "often", "swims"), ("often", "mia", "swims"), ("mia", "swims", "often")}

    for number in range(200):
        shown = shown_words(f"key {number}", "x", words, solutions)
        assert sorted(shown) == sorted(words)
        assert tuple(word.lower() for word in shown) not in right
    assert shown_words("key", "x", words, solutions) == shown_words("key", "x", words, solutions)


def test_the_only_wrong_order_is_found_when_nearly_every_order_is_right():
    words = ["a", "b", "c", "d", "e"]
    wrong = "e b a d c"
    solutions = [" ".join(order) for order in permutations(words) if " ".join(order) != wrong]

    assert has_wrong_order(words, solutions)
    assert {" ".join(shown_words(f"key {number}", "x", words, solutions)) for number in range(20)} == {wrong}
    assert not has_wrong_order(words, [*solutions, wrong])


def test_words_that_repeat_do_not_make_the_search_long():
    """13 times "a" and one "b": 14 different orders, but billions when each "a" counts as another."""
    words = ["b"] + ["a"] * 13
    solutions = [" ".join(["a"] * place + ["b"] + ["a"] * (13 - place)) for place in range(13)]

    assert {" ".join(shown_words(f"key {number}", "x", words, solutions)) for number in range(30)} == {"a " * 13 + "b"}


def test_words_that_only_look_different_do_not_make_the_search_long():
    """The same with 13 spellings that count as one word: wide letters, capitals, punctuation."""
    spellings = ["test", "Test", "TEST", "test,", "(test)", "ｔest", "tｅst", "teｓt", "tesｔ", "ｔｅst", "teｓｔ", "tEst", "teSt"]
    solutions = [" ".join(["test"] * place + ["b"] + ["test"] * (13 - place)) for place in range(13)]

    for number in range(30):
        shown = shown_words(f"key {number}", "x", ["b", *spellings], solutions)
        assert shown[-1] == "b" and sorted(shown) == sorted(["b", *spellings])


def test_words_without_a_wrong_order_are_noticed():
    assert not has_wrong_order(["go", "go", "go"], ["Go go go."])


# --- choosing a round ---------------------------------------------------------------------------


def answered(right=(), wrong=()) -> dict[str, LastAnswer]:
    """Latest answers, in the order given: first the right ones, then the wrong ones."""
    everything = [(name, True) for name in right] + [(name, False) for name in wrong]
    return {name: LastAnswer(order, correct) for order, (name, correct) in enumerate(everything, 1)}


def test_a_round_has_ten_different_exercises():
    chosen = pick_round(IDS, {}, random.Random(1))

    assert len(chosen) == len(set(chosen)) == ROUND_SIZE
    assert set(chosen) <= set(IDS)


def test_new_exercises_come_first():
    last = answered(right=IDS[:10], wrong=IDS[10:20])

    assert set(pick_round(IDS, last, random.Random(1))) == set(IDS[20:])


def test_then_the_wrong_ones_and_then_the_right_ones_longest_ago_first():
    # 4 new, 3 wrong, 23 right: the round takes the new and wrong ones and the 3 oldest right ones
    last = answered(right=IDS[7:], wrong=IDS[4:7])

    assert set(pick_round(IDS, last, random.Random(1))) == {*IDS[:4], *IDS[4:7], *IDS[7:10]}


def test_the_oldest_wrong_ones_win_when_there_are_too_many():
    assert set(pick_round(IDS, answered(wrong=IDS), random.Random(1))) == set(IDS[:10])


def test_the_chosen_exercises_are_mixed():
    last = answered(right=IDS[5:])

    # The five new ones are not always at the start
    rounds = [pick_round(IDS, last, random.Random(seed)) for seed in range(20)]
    assert any(set(chosen[:5]) != set(IDS[:5]) for chosen in rounds)


def test_three_rounds_show_every_exercise_once():
    last: dict[str, LastAnswer] = {}
    seen: list[str] = []
    for number in range(3):
        for name in pick_round(IDS, last, random.Random(number)):
            seen.append(name)
            last[name] = LastAnswer(len(seen), True)

    assert sorted(seen) == IDS


def test_a_small_set_gives_a_short_round():
    assert sorted(pick_round(IDS[:4], {}, random.Random(1))) == IDS[:4]
