from pydantic import BaseModel, Field

from app.engines.dictation import ANSWER_MAX_CHARS, Comparison, WordStatus
from app.models.player import EnglishLevel
from app.schemas.request import RequestBody


class DictationSentenceOut(BaseModel):
    id: str
    npc_slug: str
    npc_name: str
    # The browser's voice needs it to read the sentence aloud. The page keeps it hidden until the
    # player has answered or asks to see it
    text: str


class DictationRoundOut(BaseModel):
    level: EnglishLevel
    sentences: list[DictationSentenceOut]


class DictationAnswerIn(RequestBody):
    sentence_id: str = Field(max_length=10)
    answer: str = Field(max_length=ANSWER_MAX_CHARS)


class DictationWordOut(BaseModel):
    status: WordStatus
    expected: str
    written: str


class DictationResultOut(BaseModel):
    correct: bool
    # The sentence's words that were heard, and how many it has
    right: int
    total: int
    sentence: str
    words: list[DictationWordOut]

    @classmethod
    def of(cls, sentence: str, result: Comparison) -> "DictationResultOut":
        return cls(
            correct=result.correct,
            right=result.right,
            total=result.total,
            sentence=sentence,
            words=[
                DictationWordOut(status=word.status, expected=word.expected, written=word.written)
                for word in result.words
            ],
        )
