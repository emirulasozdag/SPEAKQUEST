"""The characters' AI voices: one NPC line in, its audio out.

Only Gemini can do this here. With another provider, without a key or with AI_VOICES=false there is
no speech client, and the browser's own voice reads the lines as before. A failure is an AiError
with a safe reason. It is not retried, because the browser's voice is a good enough second choice
and the player is waiting; only a used-up quota, which is answered at once, moves on to the next model. Logs hold no line, no audio and no key.
"""

import base64
import binascii
import json
import logging
import time
from dataclasses import dataclass
from typing import Protocol

from app.core.config import get_settings
from app.services.ai.client import AiError, Transport, _error_for_status, urllib_transport

logger = logging.getLogger("speakquest.ai")

# The faster model first. Each has a quota of its own: 3 lines a minute and 10 a day on the free tier
DEFAULT_SPEECH_MODELS = ("gemini-3.8-flash-lite-tts", "gemini-3.8-flash-tts")
SPEECH_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
# A few seconds are normal; after this the browser's voice reads the line instead
SPEECH_TIMEOUT_SECONDS = 15.0


@dataclass(frozen=True)
class CharacterVoice:
    """voice: a name from Gemini's voice library; style: how the character speaks."""

    voice: str
    style: str


# By NPC slug. All four are British voices, as the game is set in London
CHARACTER_VOICES = {
    "alex": CharacterVoice("en-gb-csagent-7", "friendly, relaxed, speaking a little slowly and clearly"),
    "mia": CharacterVoice("en-gb-commercial-5", "cheerful and warm, speaking a little slowly and clearly"),
    "olivia": CharacterVoice("en-gb-assistant-1", "calm, professional and encouraging, speaking a little slowly and clearly"),
    "rosa": CharacterVoice("en-gb-tutor-6", "lively and direct, speaking clearly"),
}


@dataclass(frozen=True)
class Speech:
    audio: bytes
    media_type: str


class SpeechClient(Protocol):
    def speak(self, text: str, voice: CharacterVoice) -> Speech:
        """The line as audio. Raises AiError."""
        ...


class GeminiSpeechClient:
    def __init__(
        self,
        api_key: str,
        models: tuple[str, ...] = DEFAULT_SPEECH_MODELS,
        timeout: float = SPEECH_TIMEOUT_SECONDS,
        transport: Transport = urllib_transport,
    ) -> None:
        self._api_key = api_key
        self._models = models
        self._timeout = timeout
        self._transport = transport

    def speak(self, text: str, voice: CharacterVoice) -> Speech:
        *earlier, last = self._models
        for model in earlier:
            try:
                return self._speak(model, text, voice)
            except AiError as exc:
                if exc.reason != "rate_limited":
                    raise
        return self._speak(last, text, voice)

    def _speak(self, model: str, text: str, voice: CharacterVoice) -> Speech:
        style = {"type": "speech_metadata", "style": voice.style}
        body = json.dumps(
            {
                "model": model,
                "input": [{"type": "user_input", "content": [{"type": "text", "text": text, "annotations": [style]}]}],
                "response_format": {"type": "audio"},
                "generation_config": {"speech_config": [{"voice": voice.voice}]},
            }
        ).encode()
        headers = {"Content-Type": "application/json", "x-goog-api-key": self._api_key}
        started = time.perf_counter()
        outcome = "ok"
        try:
            try:
                status, payload = self._transport(SPEECH_URL, headers, body, self._timeout)
            except TimeoutError:
                raise AiError("timeout") from None
            if status != 200:
                raise _error_for_status(status, payload)
            return _extract_speech(payload)
        except AiError as exc:
            outcome = exc.reason
            raise
        finally:
            # Not reported to ai_status_tracker: without a voice the game itself still works
            ms = (time.perf_counter() - started) * 1000
            logger.info("ai speech provider=gemini model=%s outcome=%s ms=%d", model, outcome, ms)


def _extract_speech(payload: bytes) -> Speech:
    try:
        parts = [part for step in json.loads(payload)["steps"] for part in step.get("content") or []]
        part = next(part for part in parts if part.get("type") == "audio")
        audio = base64.b64decode(part["data"], validate=True)
    except (ValueError, KeyError, TypeError, AttributeError, StopIteration, binascii.Error):
        raise AiError("bad_response") from None
    # The browser can only play a complete WAV file, not bare samples
    if not audio.startswith(b"RIFF"):
        raise AiError("bad_response", "not a WAV file")
    return Speech(audio, "audio/wav")


def get_speech_client() -> SpeechClient | None:
    """FastAPI dependency: the speech client, or None when the characters have no AI voices."""
    settings = get_settings()
    if not settings.ai_voices or settings.ai_provider.strip().lower() != "gemini" or not settings.ai_api_key:
        return None
    models = (settings.ai_voice_model,) if settings.ai_voice_model else DEFAULT_SPEECH_MODELS
    return GeminiSpeechClient(settings.ai_api_key, models)
