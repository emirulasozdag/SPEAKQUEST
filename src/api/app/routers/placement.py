from fastapi import APIRouter, Depends, HTTPException, status

from app.core.config import get_settings
from app.core.dependencies import get_current_user
from app.core.rate_limit import raise_if_limited
from app.models.user import User
from app.routers.dialogue import TOO_MANY_MESSAGES, message_limiter
from app.schemas.placement import PlacementResultOut, PlacementSubmitRequest, PlacementTestOut
from app.services.ai.client import AiClient, get_ai_client
from app.services.placement import PlacementRefusedError, placement_test, score_submission

router = APIRouter(prefix="/placement", tags=["placement"])


@router.get("/test", response_model=PlacementTestOut)
def get_test(current_user: User = Depends(get_current_user)) -> PlacementTestOut:
    """The level test's questions and writing task, without the answers."""
    return PlacementTestOut.from_test(placement_test())


@router.post("/result", response_model=PlacementResultOut)
def submit_test(
    payload: PlacementSubmitRequest,
    current_user: User = Depends(get_current_user),
    client: AiClient | None = Depends(get_ai_client),
) -> PlacementResultOut:
    """Score the answers and suggest A2 or B1. Nothing is saved: the player chooses the level.

    A written text is checked by the AI and shares the dialogue's limit on AI requests (429 when it
    is used up). 422 for an unknown question or option, or a text shorter than the task asks for.
    """
    wrote_text = bool((payload.writing or "").strip())
    if wrote_text:
        settings = get_settings()
        key = str(current_user.id)
        window = settings.dialogue_rate_window_seconds
        raise_if_limited(message_limiter, key, settings.dialogue_rate_limit, window, detail=TOO_MANY_MESSAGES)
        message_limiter.hit(key, window)
    try:
        outcome = score_submission(payload.answers, payload.writing, client)
    except PlacementRefusedError as refused:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=refused.message) from None
    return PlacementResultOut.from_outcome(outcome, wrote_text)
