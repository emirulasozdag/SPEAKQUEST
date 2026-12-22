"""Listen and write (#187): hear a sentence, write it, see word by word what was missed.

Nothing is stored, neither the round nor what the player writes, and nothing in the game changes.
"""

import random
from functools import cache
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.content.dictation import DictationSentence, dictation_bank
from app.content.schema import load_content
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.engines.dictation import ROUND_SIZE, compare, pick_round
from app.models.player import EnglishLevel
from app.models.user import User
from app.schemas.dictation import DictationAnswerIn, DictationResultOut, DictationRoundOut, DictationSentenceOut
from app.services.players import get_profile
from app.services.speech import ready_speech

router = APIRouter(prefix="/dictation", tags=["dictation"])


@cache
def _npc_names() -> dict[str, str]:
    return {npc.slug: npc.name for npc in load_content().npcs}


def _sentence(sentence_id: str) -> DictationSentence:
    sentence = dictation_bank().by_id.get(sentence_id)
    if sentence is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="There is no sentence with this id.")
    return sentence


@router.get("/round", response_model=DictationRoundOut)
def new_round(
    level: EnglishLevel | None = None,
    skip: Annotated[list[str], Query(max_length=ROUND_SIZE)] = [],  # noqa: B006
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DictationRoundOut:
    """The sentences of a new round, at the player's own level unless they choose another one. `skip`:
    the sentences of the round before. 409 without a character."""
    profile = get_profile(db, current_user.id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Create your character first.")
    level = level or EnglishLevel(profile.english_level)
    bank = dictation_bank()
    picked = pick_round([sentence.id for sentence in bank.levels[level]], skip, random.Random())
    return DictationRoundOut(
        level=level,
        sentences=[
            DictationSentenceOut(id=name, npc_slug=found.npc, npc_name=_npc_names()[found.npc], text=found.text)
            for name in picked
            if (found := bank.by_id[name])
        ],
    )


@router.post("/check", response_model=DictationResultOut)
def check_answer(payload: DictationAnswerIn, _user: User = Depends(get_current_user)) -> DictationResultOut:
    """What the player heard against the sentence, word by word. 404 for an unknown sentence, 422 for
    an empty or too long answer."""
    sentence = _sentence(payload.sentence_id)
    if not payload.answer.strip():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Write what you heard first.")
    return DictationResultOut.of(sentence.text, compare(sentence.text, payload.answer))


@router.get(
    "/sentences/{sentence_id}/speech",
    response_class=Response,
    responses={
        200: {"content": {"audio/mp4": {}, "audio/wav": {}}},
        204: {"description": "No recording of this sentence; the browser's own voice reads it."},
    },
)
def sentence_speech(sentence_id: str, _user: User = Depends(get_current_user)) -> Response:
    """The sentence in the character's voice, if a recording ships with the game
    (scripts/record_openings.py). The AI is never asked: its few new lines a day are for the quests."""
    sentence = _sentence(sentence_id)
    speech = ready_speech(sentence.text, sentence.npc)
    if speech is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    return Response(speech.audio, media_type=speech.media_type)
