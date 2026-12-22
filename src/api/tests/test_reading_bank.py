"""The texts of the reading corner (#188): the files that ship with the game, and what the loader refuses."""

import copy
import json
from collections import Counter

import pytest

import app.models  # noqa: F401  (the models load before the content that names a level)
from app.content.reading import (
    MIN_KINDS_PER_LEVEL,
    MIN_QUESTIONS,
    MIN_TEXTS_PER_LEVEL,
    READING_DIR,
    TEXT_WORDS,
    FindQuestion,
    QuestionType,
    ReadingText,
    Statement,
    load_reading,
    public_question_id,
)
from app.content.schema import load_content
from app.engines.reading import count_words, has_word, sentences_of
from app.models.player import EnglishLevel

BANK = load_reading()
QUESTIONS = [(text, question) for text in BANK.texts for question in text.questions]


# --- the rules ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("paragraph", "sentences"),
    [
        ("One. Two! Three?", ["One.", "Two!", "Three?"]),
        ("The train leaves at 10.04 and arrives at 3 p.m. at the latest.", None),
        ('"Come in," she said. "It is cold."', ['"Come in," she said.', '"It is cold."']),
        ('"It is cold." She closed the door.', ['"It is cold."', "She closed the door."]),
        ("Toast: £3. £1 more with ham.", ["Toast: £3.", "£1 more with ham."]),
    ],
)
def test_a_paragraph_is_cut_after_its_sentences(paragraph, sentences):
    assert sentences_of(paragraph) == (sentences or [paragraph])


def test_words_are_counted_as_a_reader_does():
    assert count_words("Tea – or coffee: £2.50") == 4


def test_a_word_is_found_only_as_a_whole():
    assert has_word("Roses last a week.", "last") and has_word("Sleep on it!", "Sleep on it")
    assert not has_word("A blast, a lasting one.", "last")


# --- the files ----------------------------------------------------------------------------------


@pytest.mark.parametrize("level", EnglishLevel)
def test_every_level_has_enough_texts_of_the_right_length(level):
    texts = BANK.levels[level]
    shortest, longest = TEXT_WORDS[level]

    assert len(texts) >= MIN_TEXTS_PER_LEVEL >= 8
    assert len({text.kind for text in texts}) >= MIN_KINDS_PER_LEVEL
    for text in texts:
        assert text.level == level
        assert shortest <= text.word_count <= longest, text.id
        assert len(text.questions) >= MIN_QUESTIONS >= 5
        assert {question.type for question in text.questions} == set(QuestionType)


@pytest.mark.parametrize("level", EnglishLevel)
def test_guessing_the_same_answer_every_time_does_not_work(level):
    questions = [question for text in BANK.levels[level] for question in text.questions]
    statements = Counter(question.answer for question in questions if question.type == QuestionType.TRUE_FALSE)
    assert all(statements[statement] >= 4 for statement in Statement), statements

    choices = [question for question in questions if question.type == QuestionType.CHOICE]
    places = Counter(question.options.index(question.answer) for question in choices)
    assert max(places.values()) <= len(choices) / 2, places
    longest = [q for q in choices if len(q.answer) > max(len(option) for option in q.distractors)]
    assert len(longest) <= len(choices) / 3, [q.question for q in longest]


def test_the_sentences_to_choose_from_are_in_the_order_of_the_text():
    for text, question in QUESTIONS:
        if isinstance(question, FindQuestion):
            places = [text.sentences.index(option) for option in text.options(question)]
            assert places == sorted(places) and len(places) == 4


def test_a_title_does_not_repeat_what_a_question_asks():
    """The answer has to be found in the text."""
    for text, question in QUESTIONS:
        if question.type == QuestionType.CHOICE:
            assert question.answer.casefold() not in text.title.casefold(), (text.id, question.question)


def test_nothing_that_happens_in_the_story_is_told_before_the_player_plays_it():
    """The texts are open from the first day: no festival, no lost backpack, no empty flat, no new job,
    and no name of an ending."""
    secrets = ["festival", "backpack", "4B", "Patel", "Grace", "Mrs Green", "house meeting"]
    secrets += [ending.title for ending in load_content().endings]
    for text in BANK.texts:
        everything = json.dumps(text.model_dump(mode="json"), ensure_ascii=False).casefold()
        assert not [secret for secret in secrets if secret.casefold() in everything], text.id


def test_a_key_says_which_question_it_is_and_changes_with_it():
    text = BANK.texts[0]
    keys = list(text.keys.values())

    assert [public_question_id(key) for key in keys] == [f"q{n}" for n in range(1, len(keys) + 1)]
    assert len(set(keys)) == len(keys) and all(len(key) <= 20 for key in keys)

    raw = text.model_dump(mode="json")
    raw["questions"][0]["question"] += " Really?"
    changed = ReadingText.model_validate(raw)
    assert changed.keys["q1"] != text.keys["q1"] and changed.keys["q2"] == text.keys["q2"]


def test_a_better_note_keeps_the_answers_of_the_players():
    text = next(text for text, question in QUESTIONS if question.answer == Statement.NOT_GIVEN)
    raw = text.model_dump(mode="json")
    for question in raw["questions"]:
        if question.get("note"):
            question["note"] = "Another note."
    assert ReadingText.model_validate(raw).keys == text.keys


# --- what the loader refuses ----------------------------------------------------------------------


def _files(tmp_path, change=lambda levels: None):
    levels = {level: json.loads((READING_DIR / f"{level}.json").read_text(encoding="utf-8")) for level in ("a1", "a2", "b1", "b2")}
    change(levels)
    for level, texts in levels.items():
        (tmp_path / f"{level}.json").write_text(json.dumps(texts), encoding="utf-8")
    return tmp_path


def _first(levels, kind: str) -> dict:
    return next(question for question in levels["a1"][0]["questions"] if question["type"] == kind)


def test_the_files_pass_as_they_are(tmp_path):
    assert len(load_reading(_files(tmp_path)).texts) == len(BANK.texts)


BROKEN = {
    "a text too few": (lambda levels: levels["a1"].pop(), "A1 has 7 texts"),
    "a text of another level": (lambda levels: levels["a1"].append(levels["a2"][0]), "is among the A1 texts"),
    "the same text twice": (lambda levels: levels["b1"].append(copy.deepcopy(levels["b1"][0])), "duplicate reading text"),
    "a text that is too short": (lambda levels: levels["b2"][0].update(id="b1_moved") or levels["b1"].append(levels["b2"][0]), "b1_moved has"),
    "a misspelled field": (lambda levels: levels["a1"][0].update(tittle="x"), "tittle"),
    "a hard word that is not there": (lambda levels: levels["a1"][0]["words"][0].update(word="xylophone"), "'xylophone' is not in the text"),
    "a proof that is not there": (lambda levels: _first(levels, "choice").update(evidence="No such sentence."), "not a sentence of the text"),
    "a sentence to choose that is not there": (
        lambda levels: _first(levels, "find")["distractors"].__setitem__(0, "No such sentence."),
        "not a sentence of the text",
    ),
    "an option twice": (
        lambda levels: _first(levels, "choice")["distractors"].__setitem__(0, _first(levels, "choice")["answer"]),
        "duplicate option",
    ),
    "true without a proof": (
        lambda levels: _first(levels, "true_false").update(answer="true", evidence=None),
        "true and false need evidence",
    ),
    "not given without a note": (
        lambda levels: _first(levels, "true_false").update(answer="not_given", evidence=None),
        "not_given needs both notes",
    ),
    "a kind of question missing": (
        lambda levels: levels["a1"][0].update(questions=[q for q in levels["a1"][1]["questions"] if q["type"] != "find"] * 2),
        "a1_",
    ),
}


@pytest.mark.parametrize("name", BROKEN)
def test_a_mistake_in_a_file_stops_the_start(tmp_path, name):
    change, message = BROKEN[name]
    with pytest.raises(ValueError, match=message):
        load_reading(_files(tmp_path, change))


def test_every_level_needs_its_file(tmp_path):
    (_files(tmp_path) / "b2.json").unlink()
    with pytest.raises(FileNotFoundError):
        load_reading(tmp_path)
