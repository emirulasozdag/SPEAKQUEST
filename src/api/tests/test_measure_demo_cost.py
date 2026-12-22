"""scripts/measure_demo_cost.py: the offline demo run, the token arithmetic and the scenario's text."""

import json
import re

import pytest

from scripts.measure_demo_cost import (
    DEMO_PLAYERS,
    AiCall,
    PlayerRun,
    cost_usd,
    estimate_tokens,
    main,
    measure,
    summarise,
    usage_from_gemini,
)
from tests.repo_files import repo_file


@pytest.fixture(scope="module")
def offline_runs() -> list[PlayerRun]:
    return measure("offline")


def test_the_offline_demo_reaches_both_endings_without_problems(offline_runs):
    by_name = {run.name: run for run in offline_runs}

    # Five (Ayşe) or four (Burak) quests on their own path, the two Riverside Market quests, then
    # The House Meeting and A Weekend Away, which need no decision (#140)
    assert by_name["Ayşe"].ending == "home_at_last" and by_name["Ayşe"].quests_completed == 9
    assert by_name["Burak"].ending == "new_in_town" and by_name["Burak"].quests_completed == 8
    assert all(run.problems == [] for run in offline_runs)


def test_every_message_is_one_ai_request_when_the_ai_answers_well(offline_runs):
    for run in offline_runs:
        assert run.messages == run.ok_messages == len(run.calls)
        assert run.fallback_messages == 0
    assert sum(run.messages for run in offline_runs) == 53


def test_later_messages_send_more_history_so_their_prompts_grow(offline_runs):
    calls = offline_runs[0].calls
    # The third message carries one turn more than the second. Not compared with the first: by then
    # goals are met and the prompt's goal list is shorter
    assert calls[2].input_tokens > calls[1].input_tokens


def test_the_scenario_is_the_one_in_docs_demo_md():
    # The doc marks the mistakes in bold; the script sends the plain text
    doc = re.sub(r"\s+", " ", repo_file("docs", "demo.md").read_text(encoding="utf-8").replace("**", ""))
    for player in DEMO_PLAYERS:
        for quest in player.quests:
            for message in quest.messages:
                assert message in doc, f"{player.name}/{quest.slug}: {message!r} is not in docs/demo.md"


def test_cost_uses_the_price_per_million_tokens():
    assert cost_usd(1_000_000, 0, 0.25, 1.50) == pytest.approx(0.25)
    assert cost_usd(0, 1_000_000, 0.25, 1.50) == pytest.approx(1.50)
    assert cost_usd(2_000, 100, 0.25, 1.50) == pytest.approx(0.0005 + 0.00015)


def test_tokens_are_estimated_at_about_four_characters_each():
    assert estimate_tokens("") == 0
    assert estimate_tokens("abc") == 1
    assert estimate_tokens("x" * 400) == 100


def test_gemini_usage_counts_thinking_as_output():
    payload = json.dumps(
        {"usageMetadata": {"promptTokenCount": 1800, "candidatesTokenCount": 120, "thoughtsTokenCount": 30}}
    ).encode()

    assert usage_from_gemini(payload) == (1800, 150)


@pytest.mark.parametrize("payload", [b"not json", b"{}", b'{"usageMetadata": null}'])
def test_an_answer_without_usage_gives_none(payload):
    assert usage_from_gemini(payload) is None


def test_the_summary_adds_up_per_player_and_for_the_session():
    first = PlayerRun(name="A", messages=2, ok_messages=2, calls=[AiCall(1000, 100, True), AiCall(3000, 100, True)])
    second = PlayerRun(name="B", messages=1, ok_messages=1, calls=[AiCall(2000, 100, True)])

    report = summarise([first, second], input_price=0.25, output_price=1.50, mode="live", model="m")

    session = report["session"]
    assert report["exact_tokens"] is True
    assert [p["ai_requests"] for p in report["players"]] == [2, 1]
    assert session["ai_requests"] == 3 and session["requests_per_message"] == 1.0
    assert session["input_tokens"] == 6000 and session["output_tokens"] == 300
    assert session["input_tokens_per_request"] == 2000
    assert session["cost_usd"] == pytest.approx(6000 / 1e6 * 0.25 + 300 / 1e6 * 1.50)
    assert session["cost_usd_per_message"] == pytest.approx(session["cost_usd"] / 3)


def test_a_retry_counts_as_one_more_request():
    run = PlayerRun(name="A", messages=1, ok_messages=1, calls=[AiCall(0, 0, True), AiCall(1500, 80, True)])

    session = summarise([run], 0.25, 1.50, "live", "m")["session"]

    assert session["ai_requests"] == 2 and session["requests_per_message"] == 2.0


def test_estimated_tokens_are_marked_as_estimated():
    run = PlayerRun(name="A", messages=1, calls=[AiCall(10, 1, exact=False)])

    assert summarise([run], 0.25, 1.50, "offline", "scripted")["exact_tokens"] is False


def test_the_offline_command_prints_json_and_a_summary(capsys):
    assert main(["--offline"]) == 0

    out, err = capsys.readouterr()
    report = json.loads(out)
    assert report["mode"] == "offline" and report["session"]["messages"] == 53
    assert "Session: 53 requests" in err and "tokens estimated" in err
