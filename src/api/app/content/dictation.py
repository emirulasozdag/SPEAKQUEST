"""The sentences of "Listen and write" (#187): app/content/dictation.json.

Written by the team in the voices of the characters, for every level. The file is read and checked
when the app starts, so a mistake in it stops the tests and the start, never a player's round.
"""

import json
import re
from functools import cached_property, lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, StringConstraints, model_validator

from app.content.schema import CONTENT_DIR, _ContentModel, _require_unique
from app.engines.dictation import SHORT_FORMS, spoken_words
from app.models.player import EnglishLevel
from app.services.ai.speech import CHARACTER_VOICES

DICTATION_FILE = CONTENT_DIR / "dictation.json"
# Three rounds without a repeat
MIN_PER_LEVEL = 25
# The most words a sentence may have: a player cannot keep a longer one in mind
MAX_WORDS = {EnglishLevel.A1: 8, EnglishLevel.A2: 11, EnglishLevel.B1: 14, EnglishLevel.B2: 17}

_SHORT_FORM = re.compile(r"[a-z]+'[a-z]+")


class DictationSentence(_ContentModel):
    id: Annotated[str, StringConstraints(pattern=r"^[ab][12]_\d{2}$")]
    npc: str
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=120)]

    @model_validator(mode="after")
    def _can_be_heard_and_checked(self) -> "DictationSentence":
        if self.npc not in CHARACTER_VOICES:
            raise ValueError(f"{self.id}: unknown character {self.npc!r}")
        if self.text[-1] not in ".!?" or not self.text[0].isupper():
            raise ValueError(f"{self.id}: write a whole sentence")
        # A figure or a hyphen can be written in several ways that sound the same
        if re.search(r"[\d\-–—’]", self.text):
            raise ValueError(f"{self.id}: write numbers as words, without dashes or curly quotes")
        for word in _SHORT_FORM.findall(self.text.casefold()):
            # The check knows the long form of these; "'s" after another word is the owner's
            if word not in SHORT_FORMS and not word.endswith("'s"):
                raise ValueError(f"{self.id}: unknown short form {word!r}")
        return self


class DictationBank(_ContentModel):
    levels: dict[EnglishLevel, Annotated[tuple[DictationSentence, ...], Field(min_length=MIN_PER_LEVEL)]]

    @model_validator(mode="after")
    def _check_levels(self) -> "DictationBank":
        if set(self.levels) != set(EnglishLevel):
            raise ValueError("every level needs its sentences")
        for level, sentences in self.levels.items():
            for sentence in sentences:
                if not sentence.id.startswith(f"{level.value.lower()}_"):
                    raise ValueError(f"{sentence.id} is among the {level.value} sentences")
                if len(sentence.text.split()) > MAX_WORDS[level]:
                    raise ValueError(f"{sentence.id} is too long for {level.value}")
        everything = [sentence for sentences in self.levels.values() for sentence in sentences]
        _require_unique([sentence.id for sentence in everything], "dictation sentence")
        heard: dict[tuple[str, ...], str] = {}
        for sentence in everything:
            other = heard.setdefault(spoken_words(sentence.text), sentence.id)
            if other != sentence.id:
                raise ValueError(f"{other} and {sentence.id} sound the same")
        return self

    @cached_property
    def by_id(self) -> dict[str, DictationSentence]:
        return {sentence.id: sentence for sentences in self.levels.values() for sentence in sentences}


def load_dictation(path: Path = DICTATION_FILE) -> DictationBank:
    return DictationBank(levels=json.loads(path.read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def dictation_bank() -> DictationBank:
    """The sentences, read and checked once per process."""
    return load_dictation()
