from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.schemas.exercises import ExerciseAnswerIn, ExerciseOptionsOut, RoundOut, StartRoundRequest
from app.schemas.request import RowId
from app.services import exercises as exercise_service

router = APIRouter(prefix="/exercises", tags=["exercises"])

_REFUSAL_STATUS = {
    "no_character": status.HTTP_409_CONFLICT,
    "not_open": status.HTTP_409_CONFLICT,
    "another_round": status.HTTP_409_CONFLICT,
    "finished": status.HTTP_409_CONFLICT,
    "not_in_round": status.HTTP_404_NOT_FOUND,
    "empty": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "too_long": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "unreadable": status.HTTP_422_UNPROCESSABLE_CONTENT,
}


def _refused(refused: exercise_service.ExerciseRefusedError) -> HTTPException:
    return HTTPException(status_code=_REFUSAL_STATUS[refused.reason], detail=refused.message)


def _not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="You have no exercise round with this id.")


@router.get("/options", response_model=ExerciseOptionsOut)
def exercise_options(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> ExerciseOptionsOut:
    """The skills with exercises, how far the player is with each level, the suggested choice and
    the round that is still open, if any. 409 without a character."""
    options = exercise_service.get_options(db, current_user.id)
    if options is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Create your character first.")
    return ExerciseOptionsOut.of(options)


@router.post("/rounds", response_model=RoundOut, status_code=status.HTTP_201_CREATED)
def start_round(
    payload: StartRoundRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> RoundOut:
    """Start a round of exercises on one skill at one level.

    409 without a character, for a skill that has no exercises yet, or while another round is open.
    """
    try:
        return RoundOut.of(exercise_service.start_round(db, current_user.id, payload.category, payload.level))
    except exercise_service.ExerciseRefusedError as refused:
        raise _refused(refused) from None


@router.get("/rounds/{round_id}", response_model=RoundOut)
def read_round(
    round_id: RowId, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> RoundOut:
    """A round with its exercises; the right answer only of those the player has answered."""
    try:
        return RoundOut.of(exercise_service.get_round(db, current_user.id, round_id))
    except exercise_service.RoundNotFoundError:
        raise _not_found() from None


@router.post("/rounds/{round_id}/answers", response_model=RoundOut)
def answer_exercise(
    round_id: RowId,
    payload: ExerciseAnswerIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RoundOut:
    """Check the answer to one exercise and return the round with its result. The last answer ends
    the round. The first answer counts: sending another one returns the stored result."""
    try:
        view = exercise_service.answer_exercise(db, current_user.id, round_id, payload.exercise_id, payload.answer)
    except exercise_service.RoundNotFoundError:
        raise _not_found() from None
    except exercise_service.ExerciseRefusedError as refused:
        raise _refused(refused) from None
    return RoundOut.of(view)


@router.post("/rounds/{round_id}/finish", response_model=RoundOut)
def finish_round(
    round_id: RowId, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> RoundOut:
    """End a round before its last exercise. Ending one that has already ended changes nothing."""
    try:
        return RoundOut.of(exercise_service.finish_round(db, current_user.id, round_id))
    except exercise_service.RoundNotFoundError:
        raise _not_found() from None
