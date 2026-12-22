"""Record the opening line of every quest, then the sentences of "Listen and write" (#187), in the
character's AI voice.

    python -m scripts.record_openings

Needs AI_PROVIDER=gemini and AI_API_KEY. Records only the lines that have no recording yet, so it can
be stopped and run again, and deletes recordings no line uses any more. The free Gemini tier allows 3
lines a minute, so it waits between them. With ffmpeg or macOS's afconvert the files become small
.m4a files; without either they stay .wav, which the game plays as well.
"""

import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from app.content.dictation import dictation_bank
from app.content.schema import load_content
from app.services.ai.client import AiError
from app.services.ai.speech import CHARACTER_VOICES, Speech, get_speech_client
from app.services.speech import RECORDINGS_DIR, find_recording, recording_name

SECONDS_BETWEEN_LINES = 21


def lines_to_record() -> dict[str, tuple[str, str]]:
    """Every line that can have a recording, by the recording's name: (NPC slug, text). The opening
    lines come first: the free tier needs several days for all the sentences."""
    lines = [(quest.npc, quest.npc_opening) for quest in load_content().quests]
    lines += [(sentence.npc, sentence.text) for sentence in dictation_bank().by_id.values()]
    return {recording_name(text, CHARACTER_VOICES[npc]): (npc, text) for npc, text in lines}


def save(name: str, speech: Speech) -> Path:
    with tempfile.TemporaryDirectory() as folder:
        wav, m4a = Path(folder) / "line.wav", Path(folder) / "line.m4a"
        wav.write_bytes(speech.audio)
        if shutil.which("ffmpeg"):
            command = ["ffmpeg", "-loglevel", "error", "-i", str(wav), "-c:a", "aac", "-b:a", "64k", str(m4a)]
        elif shutil.which("afconvert"):
            command = ["afconvert", "-f", "m4af", "-d", "aac", "-b", "64000", str(wav), str(m4a)]
        else:
            command = None
        if command:
            subprocess.run(command, check=True)
        source = m4a if command else wav
        RECORDINGS_DIR.mkdir(exist_ok=True)
        target = RECORDINGS_DIR / f"{name}{source.suffix}"
        target.write_bytes(source.read_bytes())
    return target


def main() -> int:
    client = get_speech_client()
    if client is None:
        print("Set AI_PROVIDER=gemini and AI_API_KEY in .env first.")
        return 1
    lines = lines_to_record()
    missing = [(name, *line) for name, line in lines.items() if find_recording(name) is None]
    for number, (name, npc, text) in enumerate(missing):
        if number:
            time.sleep(SECONDS_BETWEEN_LINES)
        try:
            speech = client.speak(text, CHARACTER_VOICES[npc])
        except AiError as exc:
            print(f"Stopped at {npc}'s line ({exc.reason}). Run it again later for the {len(missing) - number} left.")
            return 1
        print(f"{npc}: {save(name, speech).name}")
    for path in RECORDINGS_DIR.glob("*.*"):
        if path.suffix in (".m4a", ".wav") and path.stem not in lines:
            path.unlink()
            print(f"Removed {path.name}: no line uses it any more.")
    print("Every line has a recording.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
