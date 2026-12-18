"""One-click logins for the demo players (#122 presentation, services/demo.py).

Both routes answer 404 unless DEMO_MODE is on and ENVIRONMENT is not production, so a normal
installation behaves as if they did not exist.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import create_access_token
from app.models.user import User
from app.schemas.auth import TokenResponse
from app.schemas.demo import DemoAccountOut, DemoLoginRequest
from app.services.demo import DEMO_PLAYERS, demo_enabled, find_demo_player

router = APIRouter(prefix="/demo", tags=["demo"])


def _require_demo_mode() -> None:
    if not demo_enabled(get_settings()):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


def _seeded(db: Session) -> dict[str, User]:
    emails = [player.email for player in DEMO_PLAYERS]
    users = db.scalars(select(User).where(User.email.in_(emails)))
    return {user.email: user for user in users}


@router.get("/accounts", response_model=list[DemoAccountOut], dependencies=[Depends(_require_demo_mode)])
def demo_accounts(db: Session = Depends(get_db)) -> list[DemoAccountOut]:
    """The demo players that have been seeded, in story order."""
    seeded = _seeded(db)
    return [
        DemoAccountOut(
            slug=player.slug,
            label=player.label,
            character_name=player.character.character_name,
            description=player.description,
        )
        for player in DEMO_PLAYERS
        if player.email in seeded
    ]


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(_require_demo_mode)])
def demo_login(payload: DemoLoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """A login token for one demo player, without a password."""
    player = find_demo_player(payload.slug)
    user = _seeded(db).get(player.email) if player else None
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="This demo player does not exist yet. Run: python -m scripts.seed_demo_players",
        )
    settings = get_settings()
    return TokenResponse(
        access_token=create_access_token(user.id, user.token_version),
        expires_in=settings.access_token_expire_minutes * 60,
    )
