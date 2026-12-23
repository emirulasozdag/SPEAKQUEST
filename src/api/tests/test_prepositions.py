"""A message without a preposition earns no credit for prepositions (#172)."""

import json

import pytest

from app.engines.categories import SkillCategory
from app.engines.prepositions import PREPOSITIONS, has_preposition
from app.engines.questions import has_question
from app.services.ai.schemas import DialogueAnalysis, parse_analysis
from app.services.demo import DEMO_PLAYERS
from app.services.dialogue import learnable_analysis
from scripts.evaluate_analysis import load_dataset, main, rescore
from tests.ai_fakes import reply_json
from tests.repo_files import repo_file

EVALUATION = ("docs", "evaluation")
# The run of the prompt the game uses, on the main and the held-out sentences
RUNS = (("sentences.json", "current-v3.json"), ("holdout.json", "holdout-current-v3.json"))


def saved(*path: str) -> dict:
    return json.loads(repo_file(*EVALUATION, *path).read_text(encoding="utf-8"))


def sentences(name: str):
    return load_dataset(saved(name), min_sentences=1)


@pytest.mark.parametrize(
    "text",
    [
        # The five sentences of the issue
        "Why Mia left the bag there?",
        "I arrive two days ago.",
        "Because I make my homework every evening.",
        "I took the subway, and then I walked.",
        "How much is the rent, and are the bills included?",
        # An amount, not a preposition
        "I have a lot of friends.",
        "She has lots of books.",
        # "like" as a verb
        "I like coffee.",
        "Would you like tea?",
        "I'd really like a job.",
        "They don't like fish, but we do.",
        "I do not like fish.",
        # A preposition inside another word
        "The office opens tomorrow.",
        "It is nine o'clock.",
        "",
        "?!",
    ],
)
def test_a_message_without_a_preposition(text):
    assert not has_preposition(text)


@pytest.mark.parametrize(
    "text",
    [
        "I live in London.",
        "IN THE MORNING",
        "My flat is next to the café.",
        "Where are you from?",
        "The shop is opposite.",
        "I have a lot of friends in London.",
        "She looks like my sister.",
        "I need someone like you.",
        "It's like my old flat.",
        # A Turkish keyboard
        "İn the morning.",
        "I came wıth my sister.",
        "What’s in the bag?",
        # Not told apart from a preposition: the AI's answer stands
        "I want to eat.",
        "I wake up early.",
    ],
)
def test_a_message_that_may_have_a_preposition(text):
    assert has_preposition(text)


@pytest.mark.parametrize("word", sorted(PREPOSITIONS))
def test_every_preposition_counts(word):
    assert has_preposition(f"The bag is {word} the table.")


@pytest.mark.parametrize("name", ["sentences.json", "holdout.json"])
def test_every_sentence_labelled_with_a_correct_preposition_has_one(name):
    labelled = [s.player for s in sentences(name) if SkillCategory.PREPOSITIONS in s.correctly_used]
    assert labelled and all(map(has_preposition, labelled))


def test_the_demo_players_keep_their_credits():
    turns = [turn.text for player in DEMO_PLAYERS for quest in player.quests for turn in quest.turns
             if SkillCategory.PREPOSITIONS in turn.correctly_used]
    assert turns and all(map(has_preposition, turns))


def parsed(**reply) -> DialogueAnalysis:
    return parse_analysis(reply_json(**reply))


# --- what the game keeps of the AI's answer ---------------------------------------------------


def test_only_the_credit_for_prepositions_is_dropped():
    analysis = parsed(detected_errors=[], correctly_used=["past_simple", "prepositions", "vocabulary_usage"])

    kept = learnable_analysis(analysis, "I took the subway.")

    assert kept.correctly_used == [SkillCategory.PAST_SIMPLE, SkillCategory.VOCABULARY_USAGE]
    assert kept.npc_reply == analysis.npc_reply
    assert learnable_analysis(analysis, "I went by train.") is analysis


def test_a_message_without_a_question_earns_no_credit_for_forming_one():
    analysis = parsed(detected_errors=[], correctly_used=["past_simple", "question_formation"])

    assert learnable_analysis(analysis, "I went home.").correctly_used == [SkillCategory.PAST_SIMPLE]
    assert learnable_analysis(analysis, "Did you go home") is analysis


def test_a_missing_preposition_is_still_a_mistake():
    mistake = {
        "category": "prepositions", "original": "listen music", "corrected": "listen to music", "explanation": "to",
    }
    analysis = parsed(detected_errors=[mistake], correctly_used=["prepositions"])

    kept = learnable_analysis(analysis, "I usually listen music.")

    assert [error.category for error in kept.detected_errors] == [SkillCategory.PREPOSITIONS]


# --- the measured answers, with the rule ------------------------------------------------------


@pytest.mark.parametrize(("labels", "run"), RUNS)
def test_the_rule_removes_only_unjustified_credits(labels, run):
    before = saved("runs", run)
    after = rescore(sentences(labels), before)

    old, new = (metrics["correct_use"] for metrics in (before["metrics"], after["metrics"]))
    assert new["prepositions"]["tp"] == old["prepositions"]["tp"]
    assert new["prepositions"]["fp"] <= old["prepositions"]["fp"]
    assert {**new, "prepositions": None} == {**old, "prepositions": None}
    others = {key: value for key, value in before["metrics"].items() if not key.startswith("correct_use")}
    assert {key: after["metrics"][key] for key in others} == others


def test_no_unjustified_credit_is_left_in_the_main_set():
    after = rescore(sentences("sentences.json"), saved("runs", "current-v3.json"))
    assert after["metrics"]["correct_use"]["prepositions"]["precision"] == 1.0


def test_a_run_made_before_correct_use_was_measured_stays_as_it_was():
    run = {"label": "old", "records": [{"id": "ok1", "status": "ok", "detected": [], "communication_success": True}]}
    assert rescore(sentences("sentences.json"), run)["records"] == run["records"]


def test_the_command_prints_the_rescored_run(capsys):
    folder = repo_file(*EVALUATION)
    assert main(["rescore", str(folder / "runs" / RUNS[0][1]), "--dataset", str(folder / RUNS[0][0])]) == 0
    out, summary = capsys.readouterr()
    assert json.loads(out)["label"] == "current-v3-rescored"
    assert "| prepositions |" in summary


def test_a_run_of_other_sentences_is_refused(capsys):
    folder = repo_file(*EVALUATION)
    with pytest.raises(SystemExit):
        main(["rescore", str(folder / "runs" / RUNS[0][1]), "--dataset", str(folder / "holdout.json")])
    assert "not a run of this sentence set" in capsys.readouterr().err


@pytest.mark.parametrize(
    "text, asks",
    [
        ("Where you work", True),
        ("Hi Alex, do you live here", True),
        ("Sorry can you say that again", True),
        ("You like tea?", True),
        ("Excuse me where is the lamp stall", True),
        ("Alex do your plants need water", True),
        ("I know where you are.", False),
        ("I am from Izmir and I like my job.", False),
        ("I think you can help me.", False),
    ],
)
def test_only_a_message_that_asks_something_has_a_question(text, asks):
    assert has_question(text) is asks
