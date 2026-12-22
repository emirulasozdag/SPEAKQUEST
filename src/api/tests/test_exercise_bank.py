"""The exercise files (#176): every exercise can be answered, and wrong content is refused."""

import json
import re
import shutil
from difflib import SequenceMatcher

import pytest
from pydantic import ValidationError

from app.content.exercise_bank import (
    EXERCISES_DIR,
    EXERCISES_PER_LEVEL,
    ChoiceExercise,
    FixExercise,
    GapExercise,
    OrderExercise,
    file_name,
    load_exercises,
    public_id,
)
from app.content.schema import load_placement
from app.engines.categories import SkillCategory
from app.engines.exercises import GAP, shown_words, words_of
from app.models.player import EnglishLevel
from tests.repo_files import repo_file

BANK = load_exercises()
EXERCISES = list(BANK.by_key.values())
TEXTS = {"explanation": "It is one thing, so use is.", "explanation_tr": "Tek bir şeydir, bu yüzden is kullanılır."}
# Signs of Turkish: its own letters, or a word that is no English word
TURKISH_LETTERS = set("çğışöüÇĞİŞÖÜ")
TURKISH_WORDS = {"ile", "olur", "gelir", "demektir", "tekildir", "sonra", "ise", "da"}
FIRST_FILE = file_name(SkillCategory.PRESENT_SIMPLE, EnglishLevel.A1)


# --- the written exercises ----------------------------------------------------------------------


def test_present_simple_is_open_at_every_level():
    assert SkillCategory.PRESENT_SIMPLE in BANK.skills
    for skill in BANK.skills:
        assert [len(BANK.sets[skill, level]) for level in EnglishLevel] == [EXERCISES_PER_LEVEL] * len(EnglishLevel)


@pytest.mark.parametrize("exercise", EXERCISES, ids=lambda exercise: exercise.id)
def test_every_exercise_accepts_its_answers_and_refuses_the_wrong_ones(exercise):
    accepted = [exercise.answer, *getattr(exercise, "also", [])]

    assert all(exercise.accepts(text) for text in accepted)
    assert GAP not in exercise.solution
    if isinstance(exercise, ChoiceExercise):
        assert not any(exercise.accepts(text) for text in exercise.distractors)
    elif isinstance(exercise, FixExercise):
        assert not exercise.accepts(exercise.mistake)
        assert not exercise.accepts(exercise.sentence)
        assert exercise.accepts(exercise.solution)
    elif isinstance(exercise, GapExercise):
        assert exercise.accepts(exercise.solution)
    else:
        words, end = exercise.words
        assert end in ("?", ".", "!")
        assert not exercise.accepts(" ".join(shown_words("key", exercise.id, words, accepted)))


@pytest.mark.parametrize("written", ["'{}'", "'{}'.", "‘{}’.", "“{}”.", "('{}')", " {} !", "'{}' .", "‘{}’ !", "( '{}' )", "“ '{}' ”"])
def test_quotes_and_punctuation_around_a_right_answer_do_not_count(written):
    for exercise in EXERCISES:
        for text in (exercise.answer, *getattr(exercise, "also", []), exercise.solution):
            if not isinstance(exercise, ChoiceExercise) or text == exercise.answer:
                assert exercise.accepts(written.format(text)), (exercise.id, text)


def test_a_sentence_to_complete_is_one_sentence():
    """With two of them, a player who writes only the one with the gap would be told it is wrong."""
    for exercise in EXERCISES:
        if isinstance(exercise, GapExercise | FixExercise):
            assert not re.search(r"[.!?]\s", exercise.sentence), exercise.id


# Short forms and what they always stand for. The 's is left out: it can be "is", "has" or the owner's.
SHORT_FORMS = {f"{verb}n't": f"{verb} not" for verb in "is are was were do does did have has had could would should must".split()}
SHORT_FORMS |= {"can't": "cannot", "won't": "will not", "i'm": "i am"}
SHORT_FORMS |= {
    f"{who}'{end}": f"{who} {verb}"
    for who in ("i", "you", "we", "they")
    for end, verb in (("re", "are"), ("ve", "have"), ("ll", "will"))
    if (who, end) != ("i", "re")
}
# Forms that are left out on purpose. "I have not a car" is not said any more, although "I haven't a
# car" can still be heard. A form that cannot stand where the gap is ("where they're") goes here too.
LEFT_OUT = {("ps_a1_15", "have not")}
# The forms with 's, which no rule can find
WITH_S = {
    "ps_a1_16": "where's",
    "ps_b1_11": "the rain's stopped",
    "ps_b1_25": "the temperature's fallen",
    "ps_b2_12": "the mayor's approved",
}


def with_form(text: str, old: str, new: str) -> set[str]:
    """The text with `old` replaced at one place, for every place where it is."""
    places = re.finditer(rf"(?<![\w']){re.escape(old)}(?![\w'])", text)
    return {text[: place.start()] + new + text[place.end() :] for place in places}


def long_form(text: str) -> str:
    text = " ".join(words_of(text))
    for short, long in SHORT_FORMS.items():
        while longer := with_form(text, short, long):
            text = min(longer)
    return text


def test_every_written_answer_is_listed_in_its_short_and_its_long_form():
    """The code compares word for word, so a forgotten form would be marked wrong."""
    missing = set()
    for exercise in EXERCISES:
        if isinstance(exercise, GapExercise | FixExercise):
            listed = {" ".join(words_of(text)) for text in (exercise.answer, *exercise.also)}
            for pair in SHORT_FORMS.items():
                for old, new in (pair, pair[::-1]):
                    found = {form for text in listed for form in with_form(text, old, new)}
                    missing |= {(exercise.id, form) for form in found - listed}
    assert missing == LEFT_OUT


def test_the_forms_with_s_stay_listed():
    by_id = {exercise.id: exercise for exercise in EXERCISES}
    assert [name for name, form in WITH_S.items() if not by_id[name].accepts(form)] == []


def test_a_form_that_is_there_twice_is_changed_one_by_one():
    assert with_form("i am here and i am", "i am", "i'm") == {"i'm here and i am", "i am here and i'm"}
    assert long_form("I'm here and I'm happy, can't you see?") == "i am here and i am happy cannot you see"


def is_turkish(text: str) -> bool:
    return bool(TURKISH_LETTERS & set(text) or TURKISH_WORDS & set(words_of(text)))


@pytest.mark.parametrize("exercise", EXERCISES, ids=lambda exercise: exercise.id)
def test_every_exercise_is_explained_in_both_languages(exercise):
    assert exercise.explanation != exercise.explanation_tr
    assert is_turkish(exercise.explanation_tr), exercise.id
    assert not is_turkish(exercise.explanation), exercise.id


def test_ordering_words_written_with_a_capital_are_marked():
    """ "i live" or "mia often" would be a mistake on the page."""
    for exercise in EXERCISES:
        if isinstance(exercise, OrderExercise):
            first = exercise.answer.split()[0]
            is_name = first in {"I", "Mia", "Alex", "Olivia", "Rosa", "Elif"}
            assert exercise.keep_capital == is_name, exercise.id


def test_the_ids_name_the_file():
    prefixes = {SkillCategory.PRESENT_SIMPLE: "ps"}
    for (skill, level), exercises in BANK.sets.items():
        expected = [f"{prefixes[skill]}_{level.lower()}_{number:02d}" for number in range(1, len(exercises) + 1)]
        assert [exercise.id for exercise in exercises] == expected


def too_close(sentence: str, others: list[str]) -> list[str]:
    return [other for other in others if SequenceMatcher(None, long_form(sentence), long_form(other)).ratio() > 0.85]


def test_no_exercise_repeats_a_question_of_the_level_test():
    """Practising must not teach the answers of the level test (#95)."""
    questions = [
        question.prompt.replace(GAP, question.options[question.answer]) for question in load_placement().questions
    ]
    assert {exercise.id: found for exercise in EXERCISES if (found := too_close(exercise.solution, questions))} == {}


def test_no_exercise_repeats_a_sentence_of_the_ai_evaluation():
    """The evaluation (#20, #126) must stay a measure of new sentences."""
    sentences = []
    for name in ("sentences.json", "holdout.json"):
        entries = json.loads(repo_file("docs", "evaluation", name).read_text(encoding="utf-8"))
        sentences += [entry["player"] for entry in entries["sentences"]]
    assert len(sentences) > 50
    assert {exercise.id: found for exercise in EXERCISES if (found := too_close(exercise.solution, sentences))} == {}


# --- wrong content is refused -------------------------------------------------------------------


def choice(**changes):
    values = {"id": "x", "type": "choice", "sentence": "It ___ late.", "answer": "is", "distractors": ["are", "be"]}
    return ChoiceExercise(**(values | TEXTS | changes))


def gap(**changes):
    values = {"id": "x", "type": "gap", "sentence": "It ___ late.", "hint": "(be)", "answer": "is"}
    return GapExercise(**(values | TEXTS | changes))


def order(**changes):
    return OrderExercise(**({"id": "x", "type": "order", "answer": "It is late now."} | TEXTS | changes))


def fix(**changes):
    values = {"id": "x", "type": "fix", "sentence": "It are late.", "mistake": "are", "answer": "is"}
    return FixExercise(**(values | TEXTS | changes))


def test_the_examples_themselves_are_right():
    assert choice() and gap() and order() and fix()


@pytest.mark.parametrize(
    ("build", "changes", "message"),
    [
        (choice, {"sentence": "It is late."}, "needs one ___"),
        (choice, {"sentence": "It ___ late ___."}, "needs one ___"),
        (choice, {"distractors": ["are", "Is"]}, "mean the same"),
        (choice, {"distractors": ["are"]}, "distractors"),
        (choice, {"hint": "(be)"}, "hint"),
        (choice, {"answer": "..."}, "empty"),
        (choice, {"answer": "isn't", "distractors": ["is not", "are"]}, "mean the same"),
        (choice, {"answer": "can't", "distractors": ["cannot", "are"]}, "mean the same"),
        (choice, {"sentence": "___ here.", "answer": "Mia is", "distractors": ["Mia's", "Mia are"]}, "mean the same"),
        (choice, {"sentence": "___ been here.", "answer": "Mia's", "distractors": ["Mia has", "Mia"]}, "mean the same"),
        (choice, {"answer": "'is'"}, "a quote"),
        (choice, {"distractors": ["are", "‘is’"]}, "a quote"),
        (gap, {"sentence": "It is ___ car.", "answer": "the tenants'"}, "a quote"),
        (gap, {"sentence": "It is ___ car.", "answer": "the tenants＇"}, "a quote"),
        (gap, {"sentence": "It is ___ car.", "answer": "(the tenants')"}, "a quote"),
        (fix, {"also": ["is’."]}, "a quote"),
        (order, {"answer": "Test test' test test."}, "plain word"),
        (order, {"answer": "It is late now - ."}, "plain word"),
        (order, {"answer": "It is late , now."}, "plain word"),
        (choice, {"answer": "is", "distractors": ["are", "?"]}, "empty"),
        (gap, {"also": ["IS"]}, "answer"),
        (gap, {"also": ["!"]}, "empty"),
        (gap, {"sentence": "It ___ late" + " and late" * 16, "answer": "is " * 19 + "is"}, "too long"),
        (gap, {"answer": "is\x00"}, "not readable"),
        (gap, {"explanation": "Short"}, "explanation"),
        (order, {"answer": "It is late."}, "4 to 14 words"),
        (order, {"answer": "It is late now"}, "end mark"),
        (order, {"also": ["Now it is early."]}, "same words"),
        (order, {"also": ["It is late, now."]}, "answer"),
        (order, {"answer": "Go go go go."}, "every order"),
        (fix, {"mistake": "be"}, "once"),
        (fix, {"sentence": "It are late, are it?"}, "once"),
        (fix, {"answer": "are"}, "mistake is accepted"),
        (fix, {"mistake": "It are", "answer": "it are"}, "mistake is accepted"),
        (fix, {"answer": "?"}, "empty"),
        (fix, {"also": ["Are"]}, "mistake is accepted"),
    ],
)
def test_a_wrong_exercise_is_refused(build, changes, message):
    with pytest.raises(ValidationError, match=message):
        build(**changes)


@pytest.fixture
def folder(tmp_path):
    copy = tmp_path / "exercises"
    shutil.copytree(EXERCISES_DIR, copy)
    return copy


def rewrite(folder, change, name=FIRST_FILE) -> None:
    exercises = json.loads((folder / name).read_text(encoding="utf-8"))
    change(exercises)
    (folder / name).write_text(json.dumps(exercises), encoding="utf-8")


def test_a_changed_question_is_a_new_exercise_and_a_better_explanation_is_not():
    old = gap()

    assert old.key.startswith("x.") and gap().key == old.key
    assert gap(explanation="It is one thing here, so use is.", explanation_tr="Tek bir şeydir; is kullanılır.").key == old.key
    changes = {"sentence": "It ___ early.", "hint": "(is)", "answer": "was", "also": ["was"]}
    # Also for a copy, which takes along what the old one had worked out
    assert old.model_copy(update={"answer": "was"}).key != old.key
    assert public_id(old.key) == "x"
    assert len({old.key, *(gap(**{field: value}).key for field, value in changes.items())}) == 5


def test_the_same_question_with_its_answers_the_other_way_round_is_refused(folder):
    def twice(exercises):
        exercises[8:10] = [
            {**exercises[9], "id": "ps_a1_09", "answer": "I'm", "also": ["I am"]},
            {**exercises[9], "id": "ps_a1_10", "answer": "I am", "also": ["I'm"]},
        ]

    rewrite(folder, twice)
    with pytest.raises(ValueError, match="exercise sentence"):
        load_exercises(folder)


def test_a_folder_without_exercises_is_refused(tmp_path):
    with pytest.raises(ValueError, match="no exercise files"):
        load_exercises(tmp_path)


def test_a_file_with_an_unknown_name_is_refused(folder):
    (folder / "present_simple_c1.json").write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown exercise files"):
        load_exercises(folder)


def test_a_skill_needs_a_file_for_every_level(folder):
    (folder / FIRST_FILE).unlink()
    with pytest.raises(ValueError, match="no exercises at \\['A1'\\]"):
        load_exercises(folder)


def test_a_file_needs_exactly_its_number_of_exercises(folder):
    rewrite(folder, lambda exercises: exercises.pop())
    with pytest.raises(ValueError, match="has 29 exercises"):
        load_exercises(folder)


def test_a_file_needs_every_type(folder):
    def without_orders(exercises):
        for number, exercise in enumerate(exercises):
            if exercise["type"] == "order":
                exercises[number] = {"id": exercise["id"], "type": "gap", "sentence": f"Bus {number} ___ late.",
                                     "hint": "(be)", "answer": "is"} | TEXTS

    rewrite(folder, without_orders)
    with pytest.raises(ValueError, match="of each type: \\['order'\\]"):
        load_exercises(folder)


def test_the_same_id_in_two_files_is_refused(folder):
    rewrite(folder, lambda exercises: exercises[0].update(id="ps_a2_01"))
    with pytest.raises(ValueError, match="exercise"):
        load_exercises(folder)


def test_the_same_sentence_twice_is_refused(folder):
    other = json.loads((folder / file_name(SkillCategory.PRESENT_SIMPLE, EnglishLevel.A2)).read_text(encoding="utf-8"))
    rewrite(folder, lambda exercises: exercises.__setitem__(0, other[0] | {"id": "ps_a1_01"}))
    with pytest.raises(ValueError, match="exercise sentence"):
        load_exercises(folder)
