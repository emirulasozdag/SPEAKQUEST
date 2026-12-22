"""The reading corner (#188): short texts with questions, checked without the AI, and an extra step in
which the AI reads what the player writes about a text."""

from datetime import tzinfo

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import get_current_user, player_time_zone
from app.core.rate_limit import raise_if_limited
from app.models.user import User
from app.routers.dialogue import TOO_MANY_MESSAGES, message_limiter
from app.schemas.badges import EarnedBadgeOut
from app.schemas.reading import (
    ReadingAnsweredOut,
    ReadingAnswerIn,
    ReadingShelfOut,
    ReadingTextOut,
    RetellingCorrectionOut,
    RetellingIn,
    RetellingOut,
)
from app.services import reading as reading_service
from app.services.ai.client import AiClient, get_ai_client
from app.services.ai.status import is_setup_problem
from app.services.badges import award_after

router = APIRouter(prefix="/reading", tags=["reading"])

_REFUSAL_STATUS = {
    "no_character": status.HTTP_409_CONFLICT,
    "no_text": status.HTTP_404_NOT_FOUND,
    "no_question": status.HTTP_404_NOT_FOUND,
    "not_an_option": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "not_finished": status.HTTP_409_CONFLICT,
    "too_short": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "too_long": status.HTTP_422_UNPROCESSABLE_CONTENT,
}


def _refused(refused: reading_service.ReadingRefusedError) -> HTTPException:
    return HTTPException(status_code=_REFUSAL_STATUS[refused.reason], detail=refused.message)


@router.get("/texts", response_model=ReadingShelfOut)
def list_texts(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ReadingShelfOut:
    """Every text with how far the player is, and the suggested one. 409 without a character."""
    try:
        return ReadingShelfOut.of(reading_service.get_shelf(db, current_user.id))
    except reading_service.ReadingRefusedError as refused:
        raise _refused(refused) from None


@router.get("/texts/{text_id}", response_model=ReadingTextOut)
def read_text(
    text_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> ReadingTextOut:
    """A text with its questions; the right answer only of those the player has answered."""
    try:
        return ReadingTextOut.of(reading_service.get_text(db, current_user.id, text_id))
    except reading_service.ReadingRefusedError as refused:
        raise _refused(refused) from None


@router.post("/texts/{text_id}/answers", response_model=ReadingAnsweredOut)
def answer_question(
    text_id: str,
    payload: ReadingAnswerIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    zone: tzinfo = Depends(player_time_zone),
) -> ReadingAnsweredOut:
    """Check the answer to one question and return the text with its result. The first answer
    counts: sending another one returns the stored result. The last question may earn a badge."""
    user_id = current_user.id
    try:
        view = reading_service.answer_question(db, user_id, text_id, payload.question_id, payload.answer)
    except reading_service.ReadingRefusedError as refused:
        raise _refused(refused) from None
    answered = ReadingAnsweredOut.of(view)
    if view.status == reading_service.ReadingStatus.FINISHED:
        answered.badges_earned = [EarnedBadgeOut.from_badge(badge) for badge in award_after(db, user_id, zone)]
    return answered


@router.post("/texts/{text_id}/retelling", response_model=RetellingOut)
def retell(
    text_id: str,
    payload: RetellingIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    client: AiClient | None = Depends(get_ai_client),
) -> RetellingOut:
    """What the AI thinks of the text in the player's own words; nothing is stored.

    409 before the last question is answered, 422 when it is too short or too long, 429 over the
    limit on AI requests it shares with the dialogue. 200 with "ai_unavailable" when the AI fails."""
    settings = get_settings()
    user_id = current_user.id
    key, window = str(user_id), settings.dialogue_rate_window_seconds
    raise_if_limited(message_limiter, key, settings.dialogue_rate_limit, window, detail=TOO_MANY_MESSAGES)
    message_limiter.hit(key, window)
    try:
        result, language = reading_service.retell(db, user_id, text_id, payload.text, client)
    except reading_service.ReadingRefusedError as refused:
        raise _refused(refused) from None
    if result.review is None:
        problem = "setup" if is_setup_problem(result.reason) else "temporary"
        return RetellingOut(status="ai_unavailable", ai_problem=problem)
    return RetellingOut(
        status="ok",
        match=result.review.match,
        comment=result.review.comment,
        corrections=[
            RetellingCorrectionOut(**correction.model_dump(), explanation_language=language)
            for correction in result.review.corrections
        ],
    )
