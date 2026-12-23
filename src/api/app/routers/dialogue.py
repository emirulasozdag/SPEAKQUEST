from datetime import tzinfo

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import get_current_user, player_time_zone
from app.core.rate_limit import RateLimiter, raise_if_limited
from app.models.user import User
from app.schemas.badges import EarnedBadgeOut
from app.schemas.dialogue import (
    CorrectionOut,
    DialogueHistoryOut,
    DialogueMessageOut,
    DialogueSummaryOut,
    DialogueTurnOut,
    LineHelpOut,
    LineHelpRequest,
    ObjectiveStateOut,
    SendMessageRequest,
    StoryActionOut,
)
from app.schemas.request import RowId
from app.services import dialogue as dialogue_service
from app.services import dialogue_help as help_service
from app.services import speech as speech_service
from app.services.ai.client import AiClient, get_ai_client
from app.services.ai.speech import SpeechClient, get_speech_client
from app.services.ai.status import is_setup_problem

router = APIRouter(prefix="/dialogue", tags=["dialogue"])

# Messages per player, so one player cannot use up the shared AI quota (settings.dialogue_rate_*)
message_limiter = RateLimiter()
# New lines spoken by the AI, counted apart: listening must not use up the player's messages
speech_limiter = RateLimiter()
TOO_MANY_MESSAGES = "You are sending messages very fast. Please wait a moment and try again."
LINE_NOT_FOUND = "This line is not part of your conversations."
ONLY_NPC_LINES = "Help is only for what the characters say."

_REFUSAL_STATUS = {
    "empty": status.HTTP_422_UNPROCESSABLE_ENTITY,
    "too_long": status.HTTP_422_UNPROCESSABLE_ENTITY,
    "no_active_quest": status.HTTP_409_CONFLICT,
    "no_character": status.HTTP_409_CONFLICT,
    "quest_changed": status.HTTP_409_CONFLICT,
}


@router.post("/message", response_model=DialogueTurnOut)
def send_message(
    payload: SendMessageRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    client: AiClient | None = Depends(get_ai_client),
    zone: tzinfo = Depends(player_time_zone),
) -> DialogueTurnOut:
    """Send a message to the NPC of the active quest and get the reply and language feedback.

    422 for an empty or too long message; 409 without a character or an active quest; 429 when the
    player sent more than settings.dialogue_rate_limit messages inside the window. When the AI
    is unavailable the answer is still 200, with status "ai_unavailable", a fallback reply and
    nothing saved, so the player can send the message again.
    """
    settings = get_settings()
    key = str(current_user.id)
    window = settings.dialogue_rate_window_seconds
    raise_if_limited(message_limiter, key, settings.dialogue_rate_limit, window, detail=TOO_MANY_MESSAGES)
    # Every attempt counts, also one the AI could not answer: each of them may call the provider
    message_limiter.hit(key, window)
    try:
        turn = dialogue_service.send_message(
            db, current_user.id, payload.message, client, practice=payload.practice, zone=zone
        )
    except dialogue_service.MessageRefusedError as refused:
        raise HTTPException(status_code=_REFUSAL_STATUS[refused.reason], detail=refused.message) from None

    if turn.status != "ok":
        problem = "setup" if is_setup_problem(turn.ai_reason) else "temporary"
        return DialogueTurnOut(status=turn.status, ai_problem=problem, quest_id=turn.quest_id, npc_reply=turn.npc_reply)
    analysis = turn.analysis
    return DialogueTurnOut(
        status="ok",
        quest_id=turn.quest_id,
        npc_reply=turn.npc_reply,
        communication_success=analysis.communication_success,
        corrections=[
            CorrectionOut(
                category=e.category,
                original=e.original,
                corrected=e.corrected,
                explanation=e.explanation,
                explanation_language=turn.explanation_language,
            )
            for e in analysis.detected_errors
        ],
        feedback=turn.player_message.feedback,
        correctly_used=turn.player_message.correctly_used,
        story_action=StoryActionOut(
            suggested=turn.story.action,
            accepted=turn.story.accepted,
            reaction=turn.npc_message.reaction,
            trust_change=turn.story.trust_change,
        ),
        objectives=[ObjectiveStateOut(id=o.id, description=o.description, met=o.met) for o in turn.objectives],
        newly_met=list(turn.newly_met),
        player_message=DialogueMessageOut.model_validate(turn.player_message),
        npc_message=DialogueMessageOut.model_validate(turn.npc_message),
        badges_earned=[EarnedBadgeOut.from_badge(badge) for badge in turn.badges_earned],
    )


@router.get("/history/{quest_id}", response_model=DialogueHistoryOut)
def dialogue_history(
    quest_id: RowId,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DialogueHistoryOut:
    """The logged-in player's conversation for a quest they started, oldest first.

    404 when the quest is unknown or this player never started it, so another player's
    conversation is indistinguishable from one that does not exist.
    """
    try:
        messages = dialogue_service.get_history(db, current_user.id, quest_id)
    except dialogue_service.DialogueNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="You have not started this quest.") from None
    found = dialogue_service.get_corrections(db, current_user.id, [m.id for m in messages])
    helps = help_service.helps_for(db, [m.id for m in messages])
    out = []
    for message in messages:
        item = DialogueMessageOut.model_validate(message)
        item.corrections = [CorrectionOut.model_validate(e, from_attributes=True) for e in found.get(message.id, [])]
        item.helps = helps.get(message.id, {})
        out.append(item)
    return DialogueHistoryOut(quest_id=quest_id, messages=out)


@router.get("/summary/{quest_id}", response_model=DialogueSummaryOut)
def dialogue_summary(
    quest_id: RowId,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DialogueSummaryOut:
    """What the player's conversation for a quest showed: how often they were understood, the most
    frequent mistake category and up to three example corrections. Same 404 rule as the history."""
    try:
        summary = dialogue_service.get_summary(db, current_user.id, quest_id)
    except dialogue_service.DialogueNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="You have not started this quest.") from None
    return DialogueSummaryOut(
        quest_id=quest_id,
        messages_sent=summary.messages_sent,
        understood=summary.understood,
        mistakes=summary.mistakes,
        top_category=summary.top_category,
        examples=[CorrectionOut.model_validate(e, from_attributes=True) for e in summary.examples],
    )


@router.post("/messages/{message_id}/help", response_model=LineHelpOut)
def help_with_line(
    message_id: RowId,
    payload: LineHelpRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    client: AiClient | None = Depends(get_ai_client),
) -> LineHelpOut:
    """An NPC line of the player's conversation said more simply ("simpler") or in Turkish (#137).

    404 for a line that does not exist or is in another player's conversation; 422 for the player's
    own message. Help given before is returned without calling the AI again. A new request shares
    the dialogue's rate limit (429), because it calls the same AI. When the AI is unavailable the
    answer is 200 with status "ai_unavailable" and nothing is stored. Help never changes a score,
    trust or a quest objective.
    """
    try:
        stored = help_service.stored_help(db, current_user.id, message_id, payload.kind)
    except help_service.HelpNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=LINE_NOT_FOUND) from None
    except help_service.HelpRefusedError:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=ONLY_NPC_LINES) from None
    if stored is not None:
        return LineHelpOut(status="ok", message_id=message_id, kind=stored.kind, text=stored.text)

    settings = get_settings()
    key = str(current_user.id)
    window = settings.dialogue_rate_window_seconds
    raise_if_limited(message_limiter, key, settings.dialogue_rate_limit, window, detail=TOO_MANY_MESSAGES)
    message_limiter.hit(key, window)
    try:
        result = help_service.create_help(db, current_user.id, message_id, payload.kind, client)
    except help_service.HelpNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=LINE_NOT_FOUND) from None
    if result.status != "ok":
        problem = "setup" if is_setup_problem(result.ai_reason) else "temporary"
        return LineHelpOut(status=result.status, ai_problem=problem, message_id=message_id, kind=result.kind)
    return LineHelpOut(status="ok", message_id=message_id, kind=result.kind, text=result.text)


@router.post(
    "/messages/{message_id}/speech",
    response_class=Response,
    responses={
        200: {"content": {"audio/mp4": {}, "audio/wav": {}}},
        204: {"description": "No AI voice for this line now; the browser's own voice reads it."},
    },
)
def speak_line(
    message_id: RowId,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    client: SpeechClient | None = Depends(get_speech_client),
) -> Response:
    """An NPC line of the player's conversation as audio, in the character's voice.

    404 and 422 as for the help. 204 when there is no AI voice: not set up, over its quota or down.
    Only a line that needs a new AI call counts towards the rate limit (429). Nothing is stored in
    the database, and nothing in the game changes.
    """
    # Read now: after line_to_speak the user would be loaded again, and that connection would stay
    # open while the AI speaks
    user_id = current_user.id
    try:
        text, npc = speech_service.line_to_speak(db, user_id, message_id)
    except help_service.HelpNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=LINE_NOT_FOUND) from None
    except help_service.HelpRefusedError:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=ONLY_NPC_LINES) from None
    speech = speech_service.ready_speech(text, npc)
    if speech is None and client is not None:
        settings = get_settings()
        key = str(user_id)
        window = settings.dialogue_rate_window_seconds
        raise_if_limited(speech_limiter, key, settings.dialogue_rate_limit, window, detail=TOO_MANY_MESSAGES)
        speech_limiter.hit(key, window)
        speech = speech_service.new_speech(text, npc, client)
    if speech is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    return Response(speech.audio, media_type=speech.media_type)
