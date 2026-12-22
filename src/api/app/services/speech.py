"""An NPC line of the player's conversation as audio, in the character's own voice.

Looked for in this order: a recording that ships with the game (the quests' opening lines,
scripts/record_openings.py), a line spoken since the API started, and only then the AI. Audio is
never written to the database: the lines spoken while playing stay in memory, the oldest ones go
first, and a restart forgets them all.
"""

import hashlib
import logging
from collections import OrderedDict
from pathlib import Path
from threading import Lock

from sqlalchemy.orm import Session

from app.services.ai.client import AiError
from app.services.ai.speech import CHARACTER_VOICES, CharacterVoice, Speech, SpeechClient
from app.services.dialogue_help import own_line

logger = logging.getLogger("speakquest.ai")

RECORDINGS_DIR = Path(__file__).resolve().parents[1] / "content" / "speech"
MEDIA_TYPES = {".m4a": "audio/mp4", ".wav": "audio/wav"}
# About half a megabyte each
MAX_LINES_IN_MEMORY = 60


def recording_name(text: str, voice: CharacterVoice) -> str:
    """The recording's file name without its ending. It changes with the words, the voice and the
    style, so a recording never says something else than the line on the page."""
    return hashlib.sha256("\n".join([voice.voice, voice.style, text]).encode()).hexdigest()[:20]


def find_recording(name: str) -> Speech | None:
    for ending, media_type in MEDIA_TYPES.items():
        path = RECORDINGS_DIR / f"{name}{ending}"
        if path.is_file():
            return Speech(path.read_bytes(), media_type)
    return None


class SpeechMemory:
    """The lines spoken since the API started, the least recently heard one forgotten first."""

    def __init__(self, size: int = MAX_LINES_IN_MEMORY) -> None:
        self._size = size
        self._lines: OrderedDict[str, Speech] = OrderedDict()
        self._lock = Lock()

    def get(self, name: str) -> Speech | None:
        with self._lock:
            if name in self._lines:
                self._lines.move_to_end(name)
            return self._lines.get(name)

    def put(self, name: str, speech: Speech) -> None:
        with self._lock:
            self._lines[name] = speech
            self._lines.move_to_end(name)
            while len(self._lines) > self._size:
                self._lines.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._lines.clear()


speech_memory = SpeechMemory()


def ready_speech(text: str, npc: str) -> Speech | None:
    """The line's audio if no AI call is needed for it."""
    voice = CHARACTER_VOICES.get(npc)
    if voice is None:
        return None
    name = recording_name(text, voice)
    return find_recording(name) or speech_memory.get(name)


def new_speech(text: str, npc: str, client: SpeechClient | None) -> Speech | None:
    """Asks the AI once; None when it cannot say the line, and the browser's voice reads it."""
    voice = CHARACTER_VOICES.get(npc)
    if voice is None or client is None:
        return None
    try:
        speech = client.speak(text, voice)
    except AiError as exc:
        logger.warning("ai speech failed reason=%s", exc.reason)
        return None
    speech_memory.put(recording_name(text, voice), speech)
    return speech


def line_to_speak(db: Session, user_id: int, message_id: int) -> tuple[str, str]:
    """The line's text and its NPC's slug. Raises HelpNotFoundError or HelpRefusedError, as the help does."""
    line = own_line(db, user_id, message_id)
    found = line.message.text, line.npc_slug
    # Read-only: no connection is held while the AI speaks
    db.rollback()
    return found
