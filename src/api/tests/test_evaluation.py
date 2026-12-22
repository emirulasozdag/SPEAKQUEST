"""The AI evaluation tooling (#20): the labelled dataset is valid and the scoring is right.

The real measurement calls the AI provider and is run by hand (scripts/evaluate_analysis.py);
these tests check, without any AI, that what it reports can be trusted.
"""

import dataclasses
import json
import random
import re
from pathlib import Path

import pytest

from app.engines.categories import SkillCategory
from app.models.player import EnglishLevel
from app.services.ai.prompts import build_prompt
from scripts.evaluate_analysis import (
    FOCUS_SCENES,
    MIN_SENTENCES,
    Sentence,
    compare_markdown,
    context_for,
    invites,
    load_dataset,
    run_analysis,
    score,
    score_focus,
    summary_markdown,
)
from tests.ai_fakes import FakeAiClient, reply_json
from tests.repo_files import repo_file

def dataset() -> dict:
    return json.loads(repo_file("docs", "evaluation", "sentences.json").read_text(encoding="utf-8"))


def holdout_dataset() -> dict:
    return json.loads(repo_file("docs", "evaluation", "holdout.json").read_text(encoding="utf-8"))


def sentence(sid, kind="error", errors=("past_simple",), understood=True, used=(), american=False) -> Sentence:
    labels = frozenset(SkillCategory(e) for e in errors)
    correct_use = frozenset(SkillCategory(e) for e in used)
    return Sentence(
        sid, kind, "the_job_interview", EnglishLevel.B1, "Hi.", "text", labels, understood, correct_use, american
    )


def record(sid, detected=(), understood=True, status="ok", credited=()) -> dict:
    if status != "ok":
        return {"id": sid, "status": status, "reason": "invalid_reply"}
    return {
        "id": sid,
        "status": "ok",
        "detected": sorted(detected),
        "communication_success": understood,
        "credited": sorted(credited),
    }


# --- the labelled dataset --------------------------------------------------------------------


def test_the_dataset_is_valid_and_large_enough():
    sentences = load_dataset(dataset())

    assert len(sentences) >= MIN_SENTENCES


def test_every_category_has_enough_error_sentences_and_there_are_clean_and_unclear_ones():
    sentences = load_dataset(dataset())

    for category in SkillCategory:
        assert sum(category in s.errors for s in sentences) >= 5, category
    assert sum(s.kind == "correct" for s in sentences) >= 5
    assert sum(s.kind == "unclear" for s in sentences) >= 3


def test_the_dataset_covers_both_levels_and_every_quest():
    sentences = load_dataset(dataset())

    # The set measures A2 and B1; A1 and B2 joined the game later (#113) and are not measured yet
    assert {s.level for s in sentences} == {EnglishLevel.A2, EnglishLevel.B1}
    assert {s.scene for s in sentences} == {
        "meet_your_neighbor",
        "morning_at_the_cafe",
        "the_flat_viewing",
        "the_job_interview",
        "the_missing_backpack",
    }


def test_every_sentence_builds_a_real_dialogue_context():
    for item in load_dataset(dataset()):
        context = context_for(item)
        assert context.history[0].text == item.npc_line
        assert context.level == item.level


def test_the_held_out_set_is_valid_and_shares_no_sentence_with_the_main_set():
    holdout = load_dataset(holdout_dataset(), min_sentences=10)
    main_set = load_dataset(dataset())

    assert {s.kind for s in holdout} == {"error", "correct", "unclear"}
    assert not {s.id for s in holdout} & {s.id for s in main_set}
    assert not {s.player.lower() for s in holdout} & {s.player.lower() for s in main_set}


def test_the_labelling_status_is_recorded():
    labelling = dataset()["labelling"]

    assert labelling["drafted_by"]
    assert "reviewed_by" in labelling


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"kind": "error", "errors": []}, "at least one error"),
        ({"kind": "correct", "errors": ["past_simple"]}, "no errors"),
        ({"kind": "unclear", "understood": True, "errors": []}, "not understood"),
        ({"errors": ["spelling"]}, "spelling"),
        ({"level": "C2"}, "C2"),
        ({"kind": "joke"}, "kind must be"),
        ({"understood": "false"}, "true or false"),
        ({"scene": "the_space_station"}, "unknown scene"),
        ({"correctly_used": ["spelling"]}, "spelling"),
        ({"correctly_used": ["present_simple"]}, "cannot also be correctly used"),
        ({"kind": "unclear", "understood": False, "errors": [], "correctly_used": ["prepositions"]}, "no correct use"),
        ({"american": True}, "only on a 'correct' sentence"),
        ({"american": "yes"}, "only on a 'correct' sentence"),
    ],
)
def test_wrong_labels_are_rejected(change, problem):
    data = dataset()
    data["sentences"][0] = {**data["sentences"][0], **change}

    with pytest.raises(ValueError, match=problem):
        load_dataset(data)


def test_a_sentence_without_a_correct_use_label_is_rejected():
    data = dataset()
    del data["sentences"][0]["correctly_used"]

    with pytest.raises(ValueError, match="correctly_used"):
        load_dataset(data)


def test_every_category_has_correct_use_labels_and_there_are_american_sentences():
    sentences = load_dataset(dataset())

    for category in SkillCategory:
        assert sum(category in s.correctly_used for s in sentences) >= 5, category
    assert sum(s.american for s in sentences) >= 5


def test_duplicate_ids_and_a_too_small_set_are_rejected():
    data = dataset()
    data["sentences"][1] = {**data["sentences"][1], "id": data["sentences"][0]["id"]}
    with pytest.raises(ValueError, match="duplicate"):
        load_dataset(data)

    with pytest.raises(ValueError, match=f"at least {MIN_SENTENCES}"):
        load_dataset({"sentences": dataset()["sentences"][:10]})


# Function words that two unrelated sentences share all the time
_STOPWORDS = frozenset(
    "a an the i you he she it we they my your his her our their me him us them is am are was were be "
    "do does did don't didn't to of in on at for with and but or so not no yes this that there here "
    "very too can could will would have has had what where when why how who every some any lot much many".split()
)


def content_bigrams(text: str) -> set[str]:
    """Pairs of content words that follow each other once function words are left out, so
    'make my homework' and 'make homework' share 'make homework'."""
    words = [w for w in re.findall(r"[a-z][a-z']+", text.lower()) if w not in _STOPWORDS]
    return {f"{a} {b}" for a, b in zip(words, words[1:])}


def test_the_prompt_never_contains_the_evaluation_sentences():
    # Rule examples taken from the evaluation set would measure memory, not the rule
    from app.models.player import EnglishLevel as Level

    prompts = []
    for skill in [None, *SkillCategory]:
        for level in Level:
            context = dataclasses.replace(context_for(load_dataset(dataset())[0]), level=level, practice_focus=skill)
            prompts.append(build_prompt(context, "x").system.lower())
    prompt_text = "\n".join(prompts)
    prompt_bigrams = content_bigrams(prompt_text)

    holdout = load_dataset(holdout_dataset(), min_sentences=10)
    for item in [*load_dataset(dataset()), *holdout]:
        assert item.player.lower() not in prompt_text, item.id
        shared = content_bigrams(item.player) & prompt_bigrams
        assert not shared, f"{item.id} shares {shared} with the prompt"


# --- scoring ---------------------------------------------------------------------------------


def test_category_recall_precision_and_accuracy():
    sentences = [
        sentence("a", errors=("past_simple",)),
        sentence("b", errors=("past_simple",)),
        sentence("c", errors=("prepositions",)),
        sentence("d", kind="correct", errors=()),
    ]
    records = [
        record("a", ["past_simple"]),  # found
        record("b", []),  # missed
        record("c", ["past_simple"]),  # wrong category: a false positive for past_simple
        record("d", []),
    ]

    past = score(sentences, records)["categories"]["past_simple"]

    assert (past["tp"], past["fn"], past["fp"], past["tn"]) == (1, 1, 1, 1)
    assert (past["recall"], past["precision"], past["accuracy"]) == (0.5, 0.5, 0.5)


def test_the_false_failure_rate_counts_understandable_sentences_judged_not_understood():
    sentences = [sentence("a"), sentence("b"), sentence("c"), sentence("d")]
    records = [record("a", understood=False), record("b"), record("c"), record("d")]

    metrics = score(sentences, records)

    assert metrics["minor_error_false_failure"] == {"count": 1, "of": 4, "rate": 0.25}
    assert metrics["communication_misses"][0]["id"] == "a"


def test_unclear_sentences_count_for_communication_but_not_for_categories():
    sentences = [sentence("u", kind="unclear", errors=(), understood=False), sentence("a")]
    records = [record("u", ["vocabulary_usage"], understood=False), record("a", ["past_simple"])]

    metrics = score(sentences, records)

    assert metrics["unclear_flagged"] == {"count": 1, "of": 1, "rate": 1.0}
    assert metrics["categories"]["vocabulary_usage"]["fp"] == 0
    assert metrics["exact_match"]["of"] == 1


def test_clean_sentences_with_an_invented_mistake_are_counted():
    sentences = [sentence("c1", kind="correct", errors=()), sentence("c2", kind="correct", errors=())]
    records = [record("c1", ["prepositions"]), record("c2", [])]

    assert score(sentences, records)["clean_false_positive"] == {"count": 1, "of": 2, "rate": 0.5}


def test_unanswered_records_are_counted_and_left_out_of_every_rate():
    sentences = [sentence("a"), sentence("b")]
    records = [record("a", ["past_simple"]), record("b", status="ai_unavailable")]

    metrics = score(sentences, records)

    assert metrics["unavailable"] == {"count": 1, "of": 2, "rate": 0.5}
    assert metrics["error_found"] == {"count": 1, "of": 1, "rate": 1.0}


def test_the_confusion_table_shows_where_missed_categories_went():
    sentences = [sentence("a", errors=("question_formation",)), sentence("b", errors=("question_formation",))]
    records = [record("a", ["present_simple"]), record("b", [])]

    confusion = score(sentences, records)["confusion"]["question_formation"]

    assert confusion == {"present_simple": 1, "(none)": 1}


def test_repeated_rounds_are_scored_as_separate_samples():
    sentences = [sentence("a")]
    records = [record("a", ["past_simple"]), record("a", [])]

    assert score(sentences, records)["error_found"] == {"count": 1, "of": 2, "rate": 0.5}


def test_reports_render_every_metric():
    sentences = [sentence("a"), sentence("c", kind="correct", errors=())]
    metrics = score(sentences, [record("a", ["past_simple"]), record("c")])

    summary = summary_markdown(metrics)
    comparison = compare_markdown({"label": "before", "metrics": metrics}, {"label": "after", "metrics": metrics})

    assert "past_simple" in summary and "yanlışlıkla başarısız" in summary
    assert "Önce (before)" in comparison and "| = |" in comparison


# --- correct use -----------------------------------------------------------------------------


def test_correct_use_recall_and_precision():
    sentences = [
        sentence("a", errors=(), kind="correct", used=("prepositions",)),
        sentence("b", errors=(), kind="correct", used=("prepositions",)),
        sentence("c", used=()),
        sentence("d", used=()),
    ]
    records = [
        record("a", credited=["prepositions"]),  # found
        record("b"),  # missed
        record("c", credited=["prepositions"]),  # an unjustified score rise
        record("d"),
    ]

    metrics = score(sentences, records)

    used = metrics["correct_use"]["prepositions"]
    assert (used["tp"], used["fn"], used["fp"], used["tn"]) == (1, 1, 1, 1)
    assert (used["expected"], used["recall"], used["precision"]) == (2, 0.5, 0.5)
    assert [m["id"] for m in metrics["correct_use_misses"]] == ["b", "c"]
    # Nothing expected and nothing credited: no rate, not a zero
    assert metrics["correct_use"]["past_simple"]["precision"] is None


def test_a_skill_credited_for_an_unclear_sentence_lowers_precision():
    sentences = [sentence("u", kind="unclear", errors=(), understood=False)]

    used = score(sentences, [record("u", credited=["vocabulary_usage"])])["correct_use"]["vocabulary_usage"]

    assert (used["fp"], used["precision"]) == (1, 0.0)


def test_records_of_an_older_run_are_not_graded_for_correct_use():
    sentences = [sentence("a", errors=(), kind="correct", used=("prepositions",))]
    old = record("a")
    del old["credited"]

    used = score(sentences, [old])["correct_use"]["prepositions"]

    assert (used["expected"], used["recall"]) == (0, None)


@pytest.mark.parametrize(
    ("reply", "said", "credited"),
    [
        ({"detected_errors": []}, ["past_simple", "prepositions"], ["past_simple", "prepositions"]),
        # A mistake in the category wins over its correct use (the game's own rule)
        ({}, ["past_simple", "prepositions"], ["prepositions"]),
        # A message that was not understood credits nothing
        ({"communication_success": False, "feedback": "Unclear."}, ["prepositions"], []),
    ],
)
def test_a_run_saves_what_the_model_said_and_what_the_game_would_credit(reply, said, credited):
    sentences = load_dataset(dataset())[:1]
    fake = FakeAiClient(reply_json(correctly_used=said, **reply))

    [saved] = run_analysis(fake, sentences, delay=0, repeat=1, sleep=lambda _: None)

    assert saved["correctly_used"] == said
    assert saved["credited"] == credited


def test_american_english_is_reported_on_its_own():
    sentences = [
        sentence("us1", kind="correct", errors=(), american=True),
        sentence("us2", kind="correct", errors=(), american=True),
        sentence("gb", kind="correct", errors=()),
    ]
    records = [record("us1", ["vocabulary_usage"]), record("us2", understood=False), record("gb", ["prepositions"])]

    metrics = score(sentences, records)

    assert metrics["american_false_positive"] == {"count": 1, "of": 2, "rate": 0.5}
    assert metrics["american_false_failure"] == {"count": 1, "of": 2, "rate": 0.5}
    assert metrics["clean_false_positive"]["of"] == 3


def test_reports_show_correct_use_and_american_english():
    sentences = [sentence("us", kind="correct", errors=(), used=("prepositions",), american=True)]
    metrics = score(sentences, [record("us", credited=["prepositions"])])

    summary = summary_markdown(metrics)
    comparison = compare_markdown({"label": "a", "metrics": metrics}, {"label": "b", "metrics": metrics})

    assert "| prepositions | 1 | 100% | 100% |" in summary
    assert "Amerikan İngilizcesinde hata sayılma: 0% (0/1)" in summary
    assert "| prepositions | 100% → 100% | 100% → 100% |" in comparison


def test_a_run_file_from_before_these_metrics_can_still_be_compared():
    new = score([sentence("us", kind="correct", errors=(), used=("prepositions",), american=True)],
                [record("us", credited=["prepositions"])])
    added = ("correct_use", "correct_use_misses", "american_false_positive", "american_false_failure")
    old = {key: value for key, value in new.items() if key not in added}

    comparison = compare_markdown({"label": "old", "metrics": old}, {"label": "new", "metrics": new})

    assert "| Amerikan İngilizcesinde hata sayılma | – | 0% (0/1) | – |" in comparison
    assert "| prepositions | – → 100% | – → 100% |" in comparison


# --- a run with a fake AI --------------------------------------------------------------------


def test_a_run_sends_every_sentence_through_the_real_analysis_path():
    sentences = load_dataset(dataset())[:3]
    fake = FakeAiClient(*[reply_json() for _ in sentences])

    records = run_analysis(fake, sentences, delay=0, repeat=1, sleep=lambda _: None)

    assert [r["id"] for r in records] == [s.id for s in sentences]
    assert all(r["status"] == "ok" for r in records)
    assert records[0]["detected"] == ["past_simple"]
    # The app's real prompt was used, with the sentence as the player's message
    system, user = fake.calls[0]
    assert "TEACHING RULES" in system
    assert sentences[0].player in user and sentences[0].npc_line in user


@pytest.mark.parametrize("reason", ["rate_limited", "unavailable", "timeout", "network"])
def test_a_passing_provider_problem_is_retried_after_a_pause(reason):
    from app.services.ai.client import AiError

    sentences = load_dataset(dataset())[:1]
    fake = FakeAiClient(AiError(reason), reply_json())
    pauses = []

    records = run_analysis(fake, sentences, delay=0, repeat=1, sleep=pauses.append)

    assert records[0]["status"] == "ok"
    assert pauses  # it waited before trying again


def test_a_lasting_problem_is_recorded_without_retrying():
    from app.services.ai.client import AiError

    sentences = load_dataset(dataset())[:1]
    fake = FakeAiClient(AiError("auth"))  # a second call would fail the fake: no retry allowed

    records = run_analysis(fake, sentences, delay=0, repeat=1, sleep=lambda _: None)

    assert (records[0]["status"], records[0]["reason"]) == ("ai_unavailable", "auth")


def test_a_problem_that_does_not_pass_is_recorded_after_the_last_attempt():
    from app.services.ai.client import AiError
    from scripts.evaluate_analysis import RETRY_ATTEMPTS

    sentences = load_dataset(dataset())[:1]
    fake = FakeAiClient(*[AiError("unavailable")] * RETRY_ATTEMPTS)
    pauses = []

    records = run_analysis(fake, sentences, delay=0, repeat=1, sleep=pauses.append)

    assert (records[0]["status"], records[0]["reason"]) == ("ai_unavailable", "unavailable")
    assert len(fake.calls) == RETRY_ATTEMPTS
    assert len(pauses) == RETRY_ATTEMPTS - 1  # no pointless wait after the last attempt


# --- practice focus heuristics ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("category", "reply", "expected"),
    [
        (SkillCategory.PAST_SIMPLE, "Nice! What did you do yesterday?", True),
        (SkillCategory.PAST_SIMPLE, "I did my best yesterday.", False),  # no question
        (SkillCategory.PRESENT_SIMPLE, "What do you usually do on Sundays?", True),
        (SkillCategory.QUESTION_FORMATION, "Do you have any questions for me?", True),
        (SkillCategory.PREPOSITIONS, "Which floor is your flat on?", True),
        (SkillCategory.VOCABULARY_USAGE, "How would you describe your old room?", True),
        (SkillCategory.VOCABULARY_USAGE, "Do you want sugar?", False),
    ],
)
def test_reply_signs_for_each_skill(category, reply, expected):
    assert invites(category, reply) is expected


def test_focus_scores_compare_replies_with_and_without_the_focus():
    records = [
        {"status": "ok", "skill": "past_simple", "focus": True, "npc_reply": "What did you do last week?"},
        {"status": "ok", "skill": "past_simple", "focus": True, "npc_reply": "Welcome!"},
        {"status": "ok", "skill": "past_simple", "focus": False, "npc_reply": "Welcome! Coffee?"},
        {"status": "ai_unavailable", "skill": "past_simple", "focus": False},
    ]

    past = score_focus(records)["past_simple"]

    assert past["focus_on"] == {"count": 1, "of": 2, "rate": 0.5}
    assert past["focus_off"] == {"count": 0, "of": 1, "rate": 0.0}


def test_focus_scenes_are_real_quests():
    from app.content.schema import load_content

    slugs = {q.slug for q in load_content().quests}
    assert {scene for scene, _, _ in FOCUS_SCENES} <= slugs


def test_the_compare_command_prints_a_report_from_two_run_files(tmp_path, capsys):
    from scripts.evaluate_analysis import main

    sentences = [sentence("a"), sentence("c", kind="correct", errors=())]
    before = score(sentences, [record("a", []), record("c", ["prepositions"])])
    after = score(sentences, [record("a", ["past_simple"]), record("c")])
    (tmp_path / "before.json").write_text(json.dumps({"label": "before", "metrics": before}), encoding="utf-8")
    (tmp_path / "after.json").write_text(json.dumps({"label": "after", "metrics": after}), encoding="utf-8")

    assert main(["compare", str(tmp_path / "before.json"), str(tmp_path / "after.json")]) == 0

    report = capsys.readouterr().out
    assert "daha iyi" in report and "→" in report


def test_another_prompt_file_can_be_measured_with_the_same_pipeline(tmp_path, monkeypatch):
    import scripts.evaluate_analysis as evaluation
    from app.services.ai import analysis, prompts

    # Registered so monkeypatch puts the app's own prompt back after the test
    monkeypatch.setattr(analysis, "build_prompt", analysis.build_prompt)
    monkeypatch.setattr(analysis, "build_repair_prompt", analysis.build_repair_prompt)
    monkeypatch.setattr(evaluation, "build_prompt", evaluation.build_prompt)
    source = Path(prompts.__file__).read_text(encoding="utf-8")
    other = tmp_path / "other_prompts.py"
    other.write_text(source.replace("TEACHING RULES", "TEACHING RULES (OTHER VERSION)"), encoding="utf-8")

    sentences = load_dataset(dataset())[:1]
    own_fingerprint = evaluation.prompt_fingerprint(sentences)

    evaluation.use_prompt_file(str(other))
    fake = FakeAiClient(reply_json())
    run_analysis(fake, sentences, delay=0, repeat=1, sleep=lambda _: None)

    assert "TEACHING RULES (OTHER VERSION)" in fake.calls[0][0]
    # The run records which prompt it measured
    assert evaluation.prompt_fingerprint(sentences) != own_fingerprint


def test_the_evaluation_gives_the_npc_the_same_knowledge_as_the_game():
    # The game adds the quest's own facts to what the NPC knows (services/dialogue.py); a context
    # without them would measure a different prompt from the one players get
    from app.content.schema import load_content

    content = load_content()
    for item in load_dataset(dataset()):
        quest = next(q for q in content.quests if q.slug == item.scene)
        npc = next(n for n in content.npcs if n.slug == quest.npc)
        assert context_for(item, content).npc.knows == (*npc.knows, *quest.npc_knows), item.id


# --- the story summary and the comparison on common sentences (#126) -------------------------


def test_every_context_tells_the_npc_it_has_only_just_met_the_player():
    from app.content.schema import load_content

    content = load_content()
    for item in load_dataset(dataset()):
        quest = next(q for q in content.quests if q.slug == item.scene)
        npc = next(n for n in content.npcs if n.slug == quest.npc)
        context = context_for(item, content)

        assert context.story_summary == f"Chapter {quest.chapter}. {npc.name} has only just met the player."
        assert f"Story so far: {context.story_summary}" in build_prompt(context, item.player).system


def test_the_story_summary_is_the_games_own_for_a_new_player(client, db_session):
    from sqlalchemy import select

    from app.content.seed import seed_content
    from app.models.content import Npc
    from app.models.user import User
    from app.services import dialogue as dialogue_service
    from tests.test_dialogue_message import EMAIL, VALID_PROFILE, login_headers

    seed_content(db_session)
    headers = login_headers(client, EMAIL)
    assert client.put("/api/player/profile", json=VALID_PROFILE, headers=headers).status_code == 201
    user_id = db_session.scalar(select(User.id).where(User.email == EMAIL))
    alex = db_session.scalar(select(Npc).where(Npc.slug == "alex"))
    first = next(s for s in load_dataset(dataset()) if s.scene == "meet_your_neighbor")

    assert context_for(first).story_summary == dialogue_service._story_summary(db_session, user_id, alex)


def raw_sentence(sid, **changes) -> dict:
    base = {"id": sid, "kind": "error", "scene": "the_job_interview", "level": "B1", "npc_line": "Hi.",
            "player": f"text {sid}", "errors": ["past_simple"], "understood": True, "correctly_used": []}
    return {**base, **changes}


def old_sentence(sid, **changes) -> dict:
    """A sentence of a set from before correct use was labelled."""
    return {k: v for k, v in raw_sentence(sid, **changes).items() if k != "correctly_used"}


def run_file(label, *records) -> dict:
    return {"label": label, "records": list(records)}


def test_only_unchanged_sentences_that_both_runs_have_are_compared():
    from scripts.evaluate_analysis import restrict_runs

    old = {"sentences": [old_sentence("same"), old_sentence("reworded"), old_sentence("relabelled"),
                         old_sentence("lost"), old_sentence("removed")]}
    new = {"sentences": [raw_sentence("same"), raw_sentence("reworded", player="another text"),
                         raw_sentence("relabelled", errors=["prepositions"]), raw_sentence("lost"),
                         raw_sentence("added")]}
    before = run_file("old", record("same", []), record("reworded", ["past_simple"]), record("relabelled"),
                      record("lost", ["past_simple"]))
    after = run_file("new", record("same", ["past_simple"]), record("reworded"), record("relabelled"),
                     record("added"), record("same", ["past_simple"]))

    before, after, left_out = restrict_runs(before, after, old, new)

    assert left_out == ["reworded", "relabelled", "lost", "added", "removed"]
    assert before["metrics"]["records"] == 1 and after["metrics"]["records"] == 2  # both rounds
    assert before["metrics"]["error_found"] == {"count": 0, "of": 1, "rate": 0.0}
    assert after["metrics"]["error_found"] == {"count": 2, "of": 2, "rate": 1.0}
    assert before["label"] == "old"


@pytest.mark.parametrize("field, value", [
    ("kind", "correct"), ("scene", "meet_your_neighbor"), ("level", "A2"), ("npc_line", "Hello."),
    ("player", "other"), ("errors", ["prepositions"]), ("understood", False),
])
def test_a_change_to_anything_the_ai_was_asked_or_scored_on_excludes_the_sentence(field, value):
    from scripts.evaluate_analysis import _sentence_signatures

    before = _sentence_signatures({"sentences": [old_sentence("a")]})
    after = _sentence_signatures({"sentences": [raw_sentence("a", **{field: value})]})

    assert before["a"] != after["a"]


def test_the_order_of_labels_and_later_added_labels_do_not_change_a_sentence():
    from scripts.evaluate_analysis import _sentence_signatures

    old = {"sentences": [old_sentence("a", errors=["past_simple", "prepositions"])]}
    new = {"sentences": [raw_sentence("a", errors=["prepositions", "past_simple"],
                                      correctly_used=["vocabulary_usage"], american=False)]}

    assert _sentence_signatures(old) == _sentence_signatures(new)


@pytest.mark.parametrize("old, message", [
    ({"sentences": [old_sentence("a"), old_sentence("a")]}, "duplicate"),
    ({"sentences": [{"id": "a"}]}, "not a sentence set"),
    ({"sentences": ["a"]}, "not a sentence set"),
    ({"sentences": [old_sentence("a", errors=None)]}, "not a sentence set"),
    ({"sentences": []}, "no unchanged sentence"),
    ({}, "not a sentence set"),
    ([], "not a sentence set"),
])
def test_a_broken_or_unrelated_old_set_is_refused(old, message):
    from scripts.evaluate_analysis import restrict_runs

    new = {"sentences": [raw_sentence("a")]}

    with pytest.raises(ValueError, match=message):
        restrict_runs(run_file("o", record("a")), run_file("n", record("a")), old, new)


@pytest.mark.parametrize("broken", [{}, {"records": None}, {"records": [{}]}, {"records": ["a"]}])
def test_a_run_file_without_records_is_refused(broken):
    from scripts.evaluate_analysis import restrict_runs

    data = {"sentences": [raw_sentence("a")]}

    with pytest.raises(ValueError, match="run files"):
        restrict_runs(broken, run_file("n", record("a")), data, data)


def _compare_files(tmp_path, old, new) -> list[str]:
    files = {"before": run_file("eski", record("a"), record("b")),
             "after": run_file("yeni", record("a", ["past_simple"]), record("b")),
             "old": {"sentences": old}, "new": {"sentences": new}}
    for name, data in files.items():
        if name in ("before", "after"):
            data["metrics"] = score([sentence("a"), sentence("b")], data["records"])
        (tmp_path / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
    return ["compare", str(tmp_path / "before.json"), str(tmp_path / "after.json")]


def test_the_compare_command_restricted_to_common_sentences(tmp_path, capsys):
    from scripts.evaluate_analysis import main

    command = _compare_files(tmp_path, [old_sentence("a"), old_sentence("b")],
                             [raw_sentence("a"), raw_sentence("b", player="new text")])

    assert main(command + ["--dataset", str(tmp_path / "new.json"), "--before-dataset", str(tmp_path / "old.json")]) == 0

    report = capsys.readouterr().out
    assert "(1 ve 1 cevap). Dışarıda kalan: b." in report
    assert "| Hatalıda doğru kategori | 0% (0/1) | 100% (1/1) | daha iyi |" in report


@pytest.mark.parametrize("flags", [["--dataset", "new"], ["--before-dataset", "old"]])
def test_the_compare_command_needs_both_sentence_sets_or_neither(tmp_path, capsys, flags):
    from scripts.evaluate_analysis import main

    command = _compare_files(tmp_path, [old_sentence("a")], [raw_sentence("a")])

    with pytest.raises(SystemExit):
        main(command + [flags[0], str(tmp_path / f"{flags[1]}.json")])

    assert "go together" in capsys.readouterr().err


def test_the_compare_command_reports_a_refused_comparison_as_a_usage_error(tmp_path, capsys):
    from scripts.evaluate_analysis import main

    command = _compare_files(tmp_path, [], [raw_sentence("a")])

    with pytest.raises(SystemExit):
        main(command + ["--dataset", str(tmp_path / "new.json"), "--before-dataset", str(tmp_path / "old.json")])

    assert "no unchanged sentence" in capsys.readouterr().err


def test_random_damage_to_sets_and_runs_is_either_scored_or_refused():
    from scripts.evaluate_analysis import restrict_runs

    rng = random.Random(126)
    junk = [None, True, 0, -1, 1.5, "", "x", "a", [], [1, "a"], ["past_simple"], {}, {"id": []}]

    def damage(value):
        if rng.random() < 0.08:
            return rng.choice(junk)
        if isinstance(value, dict):
            return {k: damage(v) for k, v in value.items() if rng.random() > 0.03}
        if isinstance(value, list):
            return [damage(v) for v in value]
        return value

    data = {"sentences": [raw_sentence("a"), raw_sentence("b", kind="correct", errors=[])]}
    run = run_file("r", record("a", ["past_simple"]), record("b", status="ai_unavailable"))
    outcomes = set()
    for _ in range(1500):
        try:
            restrict_runs(damage(run), damage(run), damage(data), damage(data))
            outcomes.add("scored")
        except ValueError:
            outcomes.add("refused")

    assert outcomes == {"scored", "refused"}
