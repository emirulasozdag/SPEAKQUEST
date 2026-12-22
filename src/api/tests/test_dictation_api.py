"""/api/dictation (#187): a round, the check, the recordings, and what they must never change."""

import json

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from app.content.dictation import DICTATION_FILE, MIN_PER_LEVEL, DictationBank, load_dictation
from app.engines.dictation import ANSWER_MAX_CHARS, ROUND_SIZE
from app.main import app
from app.models import Base
from app.models.player import EnglishLevel
from app.services import speech as speech_service
from app.services.ai.speech import Speech, get_speech_client
from tests.test_dialogue_message import EMAIL, headers, seeded  # noqa: F401  (fixtures)
from tests.test_player_profile import VALID_PROFILE, login_headers

ROUND = "/api/dictation/round"
CHECK = "/api/dictation/check"
BANK = load_dictation()
FIRST = BANK.levels[EnglishLevel.A1][0]


def speech_url(sentence_id: str) -> str:
    return f"/api/dictation/sentences/{sentence_id}/speech"


def content() -> dict:
    return json.loads(DICTATION_FILE.read_text(encoding="utf-8"))


# --- the round ------------------------------------------------------------------------------------


def test_a_round_is_at_the_players_own_level(client, headers):  # noqa: F811
    response = client.get(ROUND, headers=headers)

    assert response.status_code == 200, response.text
    found = response.json()
    assert found["level"] == VALID_PROFILE["english_level"]
    assert len({sentence["id"] for sentence in found["sentences"]}) == ROUND_SIZE
    for sentence in found["sentences"]:
        written = BANK.by_id[sentence["id"]]
        assert (sentence["npc_slug"], sentence["text"]) == (written.npc, written.text)
        assert sentence["npc_name"].lower() == written.npc


@pytest.mark.parametrize("level", list(EnglishLevel))
def test_the_player_can_choose_a_level(client, headers, level):  # noqa: F811
    found = client.get(ROUND, params={"level": level}, headers=headers).json()
    assert found["level"] == level
    assert {sentence["id"] for sentence in found["sentences"]} <= {sentence.id for sentence in BANK.levels[level]}


def test_the_next_round_leaves_out_the_one_before(client, headers):  # noqa: F811
    first = [sentence["id"] for sentence in client.get(ROUND, headers=headers).json()["sentences"]]
    second = client.get(ROUND, params={"skip": first}, headers=headers).json()["sentences"]
    assert not set(first) & {sentence["id"] for sentence in second}


@pytest.mark.parametrize("params", [{"level": "C2"}, {"skip": ["x"] * (ROUND_SIZE + 1)}])
def test_a_wrong_choice_is_refused(client, headers, params):  # noqa: F811
    assert client.get(ROUND, params=params, headers=headers).status_code == 422


def test_a_round_needs_a_character(client):
    refused = client.get(ROUND, headers=login_headers(client, "new@example.com"))
    assert (refused.status_code, refused.json()["detail"]) == (409, "Create your character first.")


@pytest.mark.parametrize(("method", "url"), [("GET", ROUND), ("POST", CHECK), ("GET", speech_url(FIRST.id))])
def test_only_logged_in_players_get_in(client, method, url):
    assert client.request(method, url).status_code == 401


# --- the check ------------------------------------------------------------------------------------


def check(client, headers, answer: str, sentence_id: str = FIRST.id):  # noqa: F811
    return client.post(CHECK, json={"sentence_id": sentence_id, "answer": answer}, headers=headers)


def test_every_sentence_is_right_as_it_is_written(client, headers):  # noqa: F811
    for sentence in BANK.by_id.values():
        result = check(client, headers, sentence.text.lower(), sentence.id).json()
        assert result["correct"], sentence
        assert result["right"] == result["total"]


def test_the_result_names_what_was_missed(client, headers):  # noqa: F811
    words = FIRST.text.split()
    result = check(client, headers, " ".join(words[:-1])).json()
    assert result["correct"] is False
    assert result["right"] == result["total"] - 1
    assert result["sentence"] == FIRST.text
    assert result["words"][-1] == {"status": "missing", "expected": words[-1].strip(".!?"), "written": ""}


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"sentence_id": "a1_99", "answer": "Hello"}, 404),
        ({"sentence_id": FIRST.id, "answer": "   "}, 422),
        ({"sentence_id": FIRST.id, "answer": "a" * (ANSWER_MAX_CHARS + 1)}, 422),
        ({"sentence_id": FIRST.id}, 422),
    ],
)
def test_a_bad_answer_is_refused(client, headers, body, status):  # noqa: F811
    assert client.post(CHECK, json=body, headers=headers).status_code == status


def test_nothing_is_stored(client, headers, db_session):  # noqa: F811
    def rows() -> dict[str, int]:
        db_session.expire_all()
        return {
            table.name: db_session.scalar(select(func.count()).select_from(table)) for table in Base.metadata.sorted_tables
        }

    before = rows()
    client.get(ROUND, headers=headers)
    check(client, headers, FIRST.text)
    client.get(speech_url(FIRST.id), headers=headers)
    assert rows() == before


# --- the voice ------------------------------------------------------------------------------------


def test_without_a_recording_the_browser_reads_and_the_ai_is_never_asked(client, headers, monkeypatch):  # noqa: F811
    monkeypatch.setattr(speech_service, "find_recording", lambda name: None)
    speech_service.speech_memory.clear()

    def no_ai():
        raise AssertionError("The AI's few lines a day are for the quests")

    monkeypatch.setitem(app.dependency_overrides, get_speech_client, no_ai)
    response = client.get(speech_url(FIRST.id), headers=headers)
    assert (response.status_code, response.content) == (204, b"")


def test_a_recording_is_played_when_there_is_one(client, headers, monkeypatch):  # noqa: F811
    monkeypatch.setattr(speech_service, "find_recording", lambda name: Speech(b"sound", "audio/mp4"))
    response = client.get(speech_url(FIRST.id), headers=headers)
    assert (response.status_code, response.content) == (200, b"sound")
    assert response.headers["content-type"] == "audio/mp4"


def test_an_unknown_sentence_has_no_voice(client, headers):  # noqa: F811
    assert client.get(speech_url("a1_99"), headers=headers).status_code == 404


# --- the sentences --------------------------------------------------------------------------------


def test_every_level_has_enough_sentences_from_every_character():
    for level, sentences in BANK.levels.items():
        assert len(sentences) >= MIN_PER_LEVEL
        assert {sentence.npc for sentence in sentences} == {"alex", "mia", "olivia", "rosa"}, level


def changed(level: str = "A1", **fields) -> dict:
    levels = content()
    levels[level][0] |= fields
    return levels


@pytest.mark.parametrize(
    ("levels", "problem"),
    [
        (changed(npc="bob"), "unknown character"),
        (changed(text="I live in flat 3."), "write numbers as words"),
        (changed(text="I live here"), "write a whole sentence"),
        (changed(text="The bus'll come."), "unknown short form"),
        (changed(text="I live in the big house next to the old bridge."), "too long for A1"),
        (changed(id="a2_90"), "is among the A1 sentences"),
        (changed(id="a1_02"), "duplicate dictation sentence"),
        (changed(text=content()["A1"][1]["text"].upper()), "sound the same"),
        (changed(extra=1), "Extra inputs"),
        ({key: value for key, value in content().items() if key != "B2"}, "every level"),
        (content() | {"B1": content()["B1"][: MIN_PER_LEVEL - 1]}, "at least 25"),
    ],
)
def test_a_mistake_in_the_file_is_found(levels, problem):
    with pytest.raises(ValidationError, match=problem):
        DictationBank(levels=levels)
