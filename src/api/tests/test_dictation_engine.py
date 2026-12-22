"""The word check of "Listen and write" (#187): app/engines/dictation.py."""

import random

import pytest

from app.engines.dictation import ANSWER_MAX_CHARS, ROUND_SIZE, WordStatus, compare, pick_round

SENTENCE = "I walk to the market every day."
RIGHT, MISSING, EXTRA, DIFFERENT = WordStatus.RIGHT, WordStatus.MISSING, WordStatus.EXTRA, WordStatus.DIFFERENT


def mistakes(sentence: str, answer: str) -> list[tuple[WordStatus, str, str]]:
    return [
        (word.status, word.expected, word.written)
        for word in compare(sentence, answer).words
        if word.status != RIGHT
    ]


@pytest.mark.parametrize(
    ("sentence", "answer"),
    [
        (SENTENCE, SENTENCE),
        (SENTENCE, "  i WALK to the market,every day  ".replace(",", ", ")),
        (SENTENCE, '"I walk to the market every day!"'),
        ("The washing machine doesn't work.", "the washing machine does not work"),
        ("The washing machine does not work.", "The washing machine doesn't work."),
        ("The washing machine doesn't work.", "The washing machine doesn’t work."),
        ("The washing machine doesn't work.", "The washing machine doesnt work."),
        ("I can't come.", "I cannot come."),
        ("I can't come.", "I can not come."),
        ("I won't come.", "I will not come."),
        ("I'd rather stay.", "I would rather stay."),
        ("I'd already left.", "I had already left."),
        ("It's cold.", "It is cold."),
        ("It's been cold.", "It has been cold."),
        ("It's cold.", "Its cold."),
        ("Let's go.", "Let us go."),
        ("The chemist's is open.", "The chemists is open."),
        ("It opens at nine o'clock.", "It opens at 9 oclock"),
        ("It has been twenty years.", "It has been 20 years."),
        ("I like your neighbour.", "I like your neighbor."),
        ("The café is open.", "The cafe is open."),
        ("The café is open.", "The cafe\u0301 is open."),
        ("It's busy at lunchtime.", "It's busy at lunch time."),
        ("You should have come.", "You should've come."),
        ("The flight is cancelled.", "The flight is canceled."),
        ("The bus is late, but fine.", "The bus is late - but fine..."),
    ],
)
def test_what_sounds_the_same_is_right(sentence, answer):
    result = compare(sentence, answer)
    assert result.correct, result
    assert result.right == result.total


def test_a_short_form_is_shown_as_the_sentence_has_it():
    words = compare("It doesn't work.", "it does not work").words
    assert [(word.expected, word.written) for word in words] == [("It", "it"), ("doesn't", "does not"), ("work", "work")]


def test_both_words_of_a_long_form_count():
    result = compare("I will not go.", "I won't go")
    assert (result.right, result.total) == (4, 4)


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("I walk to market every day", [(MISSING, "the", "")]),
        ("I walk to the big market every day", [(EXTRA, "", "big")]),
        ("I work to the market every day", [(DIFFERENT, "walk", "work")]),
        ("I walk the market every days", [(MISSING, "to", ""), (DIFFERENT, "day", "days")]),
        ("walk to the market every day", [(MISSING, "I", "")]),
        ("I walk to the market every day now", [(EXTRA, "", "now")]),
    ],
)
def test_each_mistake_is_named(answer, expected):
    assert mistakes(SENTENCE, answer) == expected
    assert not compare(SENTENCE, answer).correct


def test_the_most_similar_words_are_paired():
    # "worked" stands for "walked", so "slowly" is the missing one
    assert mistakes("She walked slowly home.", "She worked home.") == [
        (DIFFERENT, "walked", "worked"),
        (MISSING, "slowly", ""),
    ]


@pytest.mark.parametrize(
    ("sentence", "answer"),
    [
        # These sound different, or say something else
        ("We're late.", "Were late."),
        ("I'll go.", "Ill go."),
        ("Alex's flat is big.", "Alex is flat is big."),
        ("I can come.", "I can't come."),
        ("He's here.", "She's here."),
        ("It's not open.", "It's open."),
    ],
)
def test_other_words_are_not_accepted(sentence, answer):
    assert not compare(sentence, answer).correct


def test_an_extra_word_leaves_all_words_heard_but_not_correct():
    result = compare(SENTENCE, SENTENCE[:-1] + " today")
    assert (result.right, result.total, result.correct) == (7, 7, False)


@pytest.mark.parametrize("answer", ["?!", "🙂", ""])
def test_an_answer_without_words_misses_everything(answer):
    result = compare("Good morning!", answer)
    assert [word.status for word in result.words] == [MISSING, MISSING]
    assert (result.right, result.total) == (0, 2)


def test_every_word_of_both_texts_appears_once_and_in_order():
    rng = random.Random(187)
    words = "I you we do not don't can can't the market 9 nine it it's is".split()
    for _ in range(200):
        sentence, answer = (" ".join(rng.choices(words, k=rng.randint(1, 9))) for _ in range(2))
        result = compare(sentence, answer).words
        assert " ".join(word.expected for word in result if word.expected) == sentence
        assert " ".join(word.written for word in result if word.written) == answer


def test_the_longest_answer_is_checked():
    result = compare(SENTENCE, "a " * (ANSWER_MAX_CHARS // 2))
    assert not result.correct


def test_a_round_has_no_sentence_twice_and_leaves_out_the_round_before():
    ids = [f"a1_{number:02}" for number in range(1, 26)]
    before = pick_round(ids, [], random.Random(1))
    after = pick_round(ids, before, random.Random(2))
    assert len(before) == len(set(before)) == len(after) == ROUND_SIZE
    assert not set(before) & set(after)


def test_a_round_is_full_even_when_few_sentences_are_new():
    ids = [f"a1_{number:02}" for number in range(1, 11)]
    picked = pick_round(ids, ids[:8], random.Random(1))
    assert len(set(picked)) == ROUND_SIZE
    assert set(ids[8:]) <= set(picked)
