"""POST /api/dialogue/messages/{id}/speech: an NPC line in the character's own AI voice."""

import base64
import json
import logging

import pytest
from sqlalchemy import select

from app.content.schema import load_content
from app.content.seed import seed_content
from app.core.config import Settings, get_settings
from app.main import app
from app.models.dialogue import DialogueMessage, MessageRole
from app.services import speech as speech_service
from app.services.ai import speech as ai_speech
from app.services.ai.client import AiError
from app.services.ai.speech import CHARACTER_VOICES, GeminiSpeechClient, Speech, get_speech_client
from app.services.ai.status import ai_status_tracker
from app.services.speech import SpeechMemory, find_recording, recording_name
from scripts import record_openings
from tests.ai_fakes import FakeTransport, gemini_error
from tests.test_dialogue_help import EMAIL, player
from tests.test_quest_complete import quest_by_slug

KEY = "AIza-TEST-KEY-must-not-leak"
LINE = "NPC-LINE-SECRET"
WAV = b"RIFF....WAVEfmt "
ALEX = CHARACTER_VOICES["alex"]


def spoken(audio: bytes = WAV) -> tuple[int, bytes]:
    content = [{"type": "audio", "data": base64.b64encode(audio).decode()}]
    return 200, json.dumps({"steps": [{"type": "thought"}, {"type": "model_output", "content": content}]}).encode()


class FakeSpeechClient:
    def __init__(self, error: str | None = None) -> None:
        self.calls: list[tuple] = []
        self._error = error

    def speak(self, text, voice):
        self.calls.append((text, voice))
        if self._error:
            raise AiError(self._error)
        return Speech(WAV, "audio/wav")


# --- the Gemini call ------------------------------------------------------------------------------


def test_the_line_is_sent_with_the_characters_voice_and_the_key_only_in_a_header():
    transport = FakeTransport(spoken())

    speech = GeminiSpeechClient(KEY, models=("some-model",), timeout=7, transport=transport).speak(LINE, ALEX)

    assert speech == Speech(WAV, "audio/wav")
    url, headers, body, timeout = transport.calls[0]
    sent = json.loads(body)
    assert KEY not in url and KEY not in body.decode()
    assert headers["x-goog-api-key"] == KEY
    assert timeout == 7
    assert sent["model"] == "some-model"
    assert sent["generation_config"]["speech_config"] == [{"voice": ALEX.voice}]
    [content] = sent["input"][0]["content"]
    assert content["text"] == LINE
    assert content["annotations"] == [{"type": "speech_metadata", "style": ALEX.style}]


@pytest.mark.parametrize(
    "answer, reason",
    [
        (TimeoutError(), "timeout"),
        (gemini_error(429, "RESOURCE_EXHAUSTED"), "rate_limited"),
        (gemini_error(503, "UNAVAILABLE"), "unavailable"),
        (gemini_error(404, "NOT_FOUND"), "model_not_found"),
        ((200, b"not json"), "bad_response"),
        ((200, b'{"steps": []}'), "bad_response"),
        ((200, b'{"steps": [{"content": [{"type": "audio", "data": "%%%"}]}]}'), "bad_response"),
        (spoken(b"bare samples"), "bad_response"),
    ],
)
def test_a_failure_has_a_safe_reason_is_not_retried_and_leaks_nothing(answer, reason, caplog):
    transport = FakeTransport(answer)

    with caplog.at_level(logging.INFO, logger="speakquest.ai"), pytest.raises(AiError) as failure:
        GeminiSpeechClient(KEY, models=("some-model",), transport=transport).speak(LINE, ALEX)

    assert failure.value.reason == reason
    assert len(transport.calls) == 1
    assert f"outcome={reason}" in caplog.text
    for secret in (KEY, LINE):
        assert secret not in caplog.text and secret not in str(failure.value)
    # The status badge is about the conversation, which still works
    assert ai_status_tracker.last() == "unknown"


def test_a_used_up_quota_moves_on_to_the_next_model():
    transport = FakeTransport(gemini_error(429, "RESOURCE_EXHAUSTED"), spoken())
    assert GeminiSpeechClient(KEY, transport=transport).speak(LINE, ALEX).audio == WAV
    assert [json.loads(call[2])["model"] for call in transport.calls] == list(ai_speech.DEFAULT_SPEECH_MODELS)


def test_after_another_failure_the_next_model_is_not_tried():
    transport = FakeTransport(TimeoutError(), spoken())
    with pytest.raises(AiError, match="timeout"):
        GeminiSpeechClient(KEY, transport=transport).speak(LINE, ALEX)
    assert len(transport.calls) == 1


@pytest.mark.parametrize(
    "settings, has_voices",
    [
        ({"ai_provider": "gemini", "ai_api_key": KEY}, True),
        ({"ai_provider": "gemini", "ai_api_key": KEY, "ai_voices": False}, False),
        ({"ai_provider": "gemini", "ai_api_key": ""}, False),
        ({"ai_provider": "anthropic", "ai_api_key": KEY}, False),
        ({"ai_provider": "", "ai_api_key": KEY}, False),
    ],
)
def test_only_gemini_with_a_key_has_voices(monkeypatch, settings, has_voices):
    monkeypatch.setattr(ai_speech, "get_settings", lambda: Settings(_env_file=None, **settings))
    assert (get_speech_client() is not None) == has_voices


# --- the recordings and the memory ----------------------------------------------------------------


def test_every_character_has_a_voice_of_their_own():
    npcs = {npc.slug for npc in load_content().npcs}
    assert set(CHARACTER_VOICES) == npcs
    assert len({voice.voice for voice in CHARACTER_VOICES.values()}) == len(npcs)


def test_every_quest_opens_with_a_recording_of_exactly_its_line():
    """Failed after a changed opening line or voice? Run: python -m scripts.record_openings"""
    openings = {quest.npc_opening for quest in load_content().quests}
    lines = record_openings.lines_to_record()
    assert {text for name, (_, text) in lines.items() if find_recording(name)} >= openings
    # Nothing is left over. The sentences of "Listen and write" (#187) may wait for their recording.
    recorded = {path.stem for path in speech_service.RECORDINGS_DIR.iterdir()}
    assert recorded <= set(lines)
    assert [text for _, text in lines.values()][: len(openings)] == [quest.npc_opening for quest in load_content().quests]


def test_a_recording_belongs_to_one_text_and_one_voice():
    names = {recording_name("Hello!", ALEX), recording_name("Hello.", ALEX), recording_name("Hello!", CHARACTER_VOICES["mia"])}
    assert len(names) == 3


def test_the_memory_forgets_the_line_not_heard_for_the_longest_time():
    memory = SpeechMemory(size=2)
    one, two, three = (Speech(bytes([n]), "audio/wav") for n in range(3))
    memory.put("one", one)
    memory.put("two", two)
    assert memory.get("one") == one
    memory.put("three", three)
    assert memory.get("two") is None
    assert (memory.get("one"), memory.get("three")) == (one, three)


# --- the endpoint ---------------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def seeded(db_session):
    seed_content(db_session)


@pytest.fixture
def headers(client) -> dict[str, str]:
    return player(client)


@pytest.fixture
def opening(client, headers, db_session) -> DialogueMessage:
    quest = quest_by_slug(db_session, "meet_your_neighbor")
    assert client.post(f"/api/quests/{quest.id}/start", headers=headers).status_code == 201
    return db_session.scalar(select(DialogueMessage).order_by(DialogueMessage.id.desc()))


@pytest.fixture
def reply(db_session, opening) -> DialogueMessage:
    """A line Alex says later, so there is no recording of it."""
    line = DialogueMessage(quest_progress_id=opening.quest_progress_id, role=MessageRole.NPC, text="Lovely! I like tea.")
    db_session.add(line)
    db_session.commit()
    return line


def use_voice(error: str | None = None) -> FakeSpeechClient:
    fake = FakeSpeechClient(error)
    app.dependency_overrides[get_speech_client] = lambda: fake
    return fake


def url(message: DialogueMessage) -> str:
    return f"/api/dialogue/messages/{message.id}/speech"


def test_an_opening_line_is_the_recording_and_needs_no_ai(client, headers, opening):
    voice = use_voice()
    response = client.post(url(opening), headers=headers)
    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/mp4"
    assert response.content == find_recording(recording_name(opening.text, ALEX)).audio
    assert voice.calls == []


def test_a_new_line_is_spoken_once_and_then_remembered(client, headers, reply):
    voice = use_voice()
    for _ in range(2):
        response = client.post(url(reply), headers=headers)
        assert (response.status_code, response.content) == (200, WAV)
        assert response.headers["content-type"] == "audio/wav"
    assert voice.calls == [("Lovely! I like tea.", ALEX)]


def test_without_an_ai_voice_the_answer_is_empty(client, headers, reply):
    response = client.post(url(reply), headers=headers)
    assert (response.status_code, response.content) == (204, b"")


def test_a_failed_line_is_empty_and_may_be_tried_again(client, headers, reply):
    use_voice(error="rate_limited")
    assert client.post(url(reply), headers=headers).status_code == 204
    use_voice()
    assert client.post(url(reply), headers=headers).status_code == 200


def test_no_connection_is_held_while_the_ai_speaks(client, headers, reply, db_session):
    class WatchingClient(FakeSpeechClient):
        def speak(self, text, voice):
            in_transaction.append(db_session.in_transaction())
            return super().speak(text, voice)

    in_transaction = []
    app.dependency_overrides[get_speech_client] = WatchingClient
    path = url(reply)
    # As in the running app, where the request loads the player itself
    db_session.expire_all()

    assert client.post(path, headers=headers).status_code == 200
    assert in_transaction == [False]


def test_only_npc_lines_of_the_players_own_conversations(client, headers, opening, db_session):
    voice = use_voice()
    own = DialogueMessage(quest_progress_id=opening.quest_progress_id, role=MessageRole.PLAYER, text="Hello")
    db_session.add(own)
    db_session.commit()
    assert client.post(url(own), headers=headers).status_code == 422
    assert client.post(url(opening), headers=player(client, "other-" + EMAIL)).status_code == 404
    assert client.post("/api/dialogue/messages/999999/speech", headers=headers).status_code == 404
    assert client.post(url(opening)).status_code == 401
    assert voice.calls == []


def test_only_new_lines_count_towards_their_own_limit(client, headers, opening, reply, db_session, monkeypatch):
    use_voice()
    monkeypatch.setattr(get_settings(), "dialogue_rate_limit", 1)
    assert client.post(url(reply), headers=headers).status_code == 200
    # Ready lines are always free
    assert client.post(url(reply), headers=headers).status_code == 200
    assert client.post(url(opening), headers=headers).status_code == 200
    another = DialogueMessage(quest_progress_id=opening.quest_progress_id, role=MessageRole.NPC, text="See you!")
    db_session.add(another)
    db_session.commit()
    assert client.post(url(another), headers=headers).status_code == 429
