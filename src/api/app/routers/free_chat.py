from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.rate_limit import raise_if_limited
from app.models.user import User
from app.routers.dialogue import TOO_MANY_MESSAGES, message_limiter
from app.schemas.dialogue import CorrectionOut, DialogueMessageOut, SendMessageRequest
from app.schemas.free_chat import (
    ChatDetailOut,
    ChatOptionsOut,
    ChatOut,
    ChatPartnerOut,
    ChatsOut,
    ChatSummaryOut,
    ChatTurnOut,
    StartChatRequest,
)
from app.schemas.request import RowId
from app.services import dialogue_help as help_service
from app.services import free_chat as chat_service
from app.services.ai.client import AiClient, get_ai_client
from app.services.ai.status import is_setup_problem

router = APIRouter(prefix="/chats", tags=["chats"])

CHAT_NOT_FOUND = "You have no chat with this id."
NO_CHARACTER = "Create your character first."

_REFUSAL_STATUS = {
    "no_character": status.HTTP_409_CONFLICT,
    "not_met": status.HTTP_409_CONFLICT,
    "quest_active": status.HTTP_409_CONFLICT,
    "another_chat": status.HTTP_409_CONFLICT,
    "finished": status.HTTP_409_CONFLICT,
    "chat_changed": status.HTTP_409_CONFLICT,
    "empty": status.HTTP_422_UNPROCESSABLE_ENTITY,
    "too_long": status.HTTP_422_UNPROCESSABLE_ENTITY,
}


def _refused(refused: chat_service.ChatRefusedError) -> HTTPException:
    return HTTPException(status_code=_REFUSAL_STATUS[refused.reason], detail=refused.message)


@router.get("/options", response_model=ChatOptionsOut)
def chat_options(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ChatOptionsOut:
    """Who the player can chat with and the suggested topic. 409 without a character."""
    options = chat_service.get_options(db, current_user.id)
    if options is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=NO_CHARACTER)
    return ChatOptionsOut(
        partners=[
            ChatPartnerOut(
                npc_slug=partner.npc.slug,
                name=partner.npc.name,
                role=partner.npc.role,
                location_name=partner.npc.location.name,
                open_chat_id=partner.open_chat_id,
            )
            for partner in options.partners
        ],
        suggested_topic=options.suggested_topic,
        quest_active=options.quest_active,
    )


@router.get("", response_model=ChatsOut)
def list_chats(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ChatsOut:
    """The logged-in player's chats, newest first, without those that ended before a message was sent."""
    return ChatsOut(chats=[ChatOut.of(chat) for chat in chat_service.list_chats(db, current_user.id)])


@router.post("", response_model=ChatOut, status_code=status.HTTP_201_CREATED)
def start_chat(
    payload: StartChatRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> ChatOut:
    """Start a chat with the NPC of a completed quest; the NPC says the first line.

    409 without a character, with an NPC the player has not finished a quest with, while a quest
    is active, or while another chat is open.
    """
    try:
        chat = chat_service.start_chat(db, current_user.id, payload.npc_slug, payload.topic)
    except chat_service.ChatRefusedError as refused:
        raise _refused(refused) from None
    return ChatOut.of(chat)


@router.get("/{chat_id}", response_model=ChatDetailOut)
def get_chat(chat_id: RowId, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ChatDetailOut:
    """One chat of the logged-in player with its messages and summary. 404 for another player's chat."""
    try:
        transcript = chat_service.get_chat(db, current_user.id, chat_id)
    except chat_service.ChatNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=CHAT_NOT_FOUND) from None
    ids = [message.id for message in transcript.messages]
    found = chat_service.get_corrections(db, current_user.id, ids)
    helps = help_service.helps_for(db, ids)
    messages = []
    for message in transcript.messages:
        item = DialogueMessageOut.model_validate(message)
        item.corrections = [CorrectionOut.model_validate(e, from_attributes=True) for e in found.get(message.id, [])]
        item.helps = helps.get(message.id, {})
        messages.append(item)
    summary = transcript.summary
    return ChatDetailOut(
        chat=ChatOut.of(transcript.chat),
        messages=messages,
        summary=ChatSummaryOut(
            messages_sent=summary.messages_sent,
            understood=summary.understood,
            mistakes=summary.mistakes,
            top_category=summary.top_category,
            examples=[CorrectionOut.model_validate(e, from_attributes=True) for e in summary.examples],
        ),
    )


@router.post("/{chat_id}/messages", response_model=ChatTurnOut)
def send_chat_message(
    chat_id: RowId,
    payload: SendMessageRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    client: AiClient | None = Depends(get_ai_client),
) -> ChatTurnOut:
    """Send a message in an open chat. Same rules as a quest message: 422 empty or too long, 429 over
    the shared message rate limit, 200 with "ai_unavailable" and nothing saved when the AI fails.
    409 when the chat has ended or changed meanwhile; 404 for another player's chat."""
    settings = get_settings()
    key = str(current_user.id)
    window = settings.dialogue_rate_window_seconds
    raise_if_limited(message_limiter, key, settings.dialogue_rate_limit, window, detail=TOO_MANY_MESSAGES)
    message_limiter.hit(key, window)
    try:
        turn = chat_service.send_chat_message(
            db, current_user.id, chat_id, payload.message, client, practice=payload.practice
        )
    except chat_service.ChatNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=CHAT_NOT_FOUND) from None
    except chat_service.ChatRefusedError as refused:
        raise _refused(refused) from None
    if turn.status != "ok":
        problem = "setup" if is_setup_problem(turn.ai_reason) else "temporary"
        return ChatTurnOut(status=turn.status, ai_problem=problem, chat=ChatOut.of(turn.chat), npc_reply=turn.npc_reply)
    analysis = turn.analysis
    return ChatTurnOut(
        status="ok",
        chat=ChatOut.of(turn.chat),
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
        player_message=DialogueMessageOut.model_validate(turn.player_message),
        npc_message=DialogueMessageOut.model_validate(turn.npc_message),
    )


@router.post("/{chat_id}/finish", response_model=ChatOut)
def finish_chat(chat_id: RowId, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ChatOut:
    """End a chat now; ending an ended chat changes nothing. 404 for another player's chat."""
    try:
        return ChatOut.of(chat_service.finish_chat(db, current_user.id, chat_id))
    except chat_service.ChatNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=CHAT_NOT_FOUND) from None
