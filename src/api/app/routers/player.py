import json
from dataclasses import asdict
from datetime import datetime, tzinfo

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import get_current_user, player_time_zone
from app.core.rate_limit import RateLimiter, raise_if_limited
from app.models.user import User
from app.schemas.badges import BadgesResponse
from app.schemas.player import ProfileResponse, ProfileUpdateRequest, ProgressResponse, ReminderOut, WeakestSkillOut
from app.services.badges import badge_overview
from app.services.players import get_profile as find_profile
from app.services.player_export import export_filename, export_player_data
from app.services.players import get_progress, reset_progress, save_profile
from app.services.reminder import get_reminder

router = APIRouter(prefix="/player", tags=["player"])

# "Download my data" requests per player (settings.export_rate_*)
export_limiter = RateLimiter()
TOO_MANY_EXPORTS = "You downloaded your data a few times just now. Please wait a few minutes and try again."


@router.get("/profile", response_model=ProfileResponse)
def get_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileResponse:
    """Return the logged-in player's character."""
    profile = find_profile(db, current_user.id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Create your character first.",
        )
    return ProfileResponse.model_validate(profile)


@router.put(
    "/profile",
    response_model=ProfileResponse,
    responses={status.HTTP_201_CREATED: {"description": "Character created"}},
)
def update_profile(
    payload: ProfileUpdateRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileResponse:
    """Create the character on the first call (201) and update it afterwards (200)."""
    profile, created = save_profile(db, current_user.id, payload)
    if created:
        response.status_code = status.HTTP_201_CREATED
    return ProfileResponse.model_validate(profile)


@router.post("/reset", response_model=ProfileResponse)
def reset_game(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileResponse:
    """Delete all quest, dialogue, learning and story progress and start the game again.

    The account and the character stay; XP and level go back to the start.
    """
    profile = reset_progress(db, current_user.id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Create your character first.")
    return ProfileResponse.model_validate(profile)


@router.get("/progress", response_model=ProgressResponse)
def player_progress(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    zone: tzinfo = Depends(player_time_zone),
) -> ProgressResponse:
    """The logged-in player's level, XP, completed quests, weakest skill and last activity."""
    progress = get_progress(db, current_user.id)
    if progress is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Create your character first.")
    level = ProfileResponse.model_validate(progress.profile)
    reminder = get_reminder(db, current_user.id, progress.last_activity_at, zone=zone)
    return ProgressResponse(
        level=level.level,
        xp=level.xp,
        xp_into_level=level.xp_into_level,
        xp_needed_for_next=level.xp_needed_for_next,
        completed_quests=progress.completed_quests,
        total_quests=progress.total_quests,
        last_activity_at=progress.last_activity_at,
        weakest_skill=(
            WeakestSkillOut(category=weak.category, score=weak.score, status=weak.status)
            if (weak := progress.weakest_skill)
            else None
        ),
        reminder=ReminderOut(**asdict(reminder)) if reminder else None,
    )


@router.get("/badges", response_model=BadgesResponse)
def player_badges(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    zone: tzinfo = Depends(player_time_zone),
) -> BadgesResponse:
    """Every badge with whether the player has earned it and how far they are, the daily streak
    and, for a player with a weekly goal, this week's days (#141).

    A practice day is a day in the player's time zone with at least one message to an NPC. Badges
    the player has earned but not received yet are stored first, so this page is always up to date.
    """
    return BadgesResponse.from_overview(badge_overview(db, current_user.id, zone=zone))


@router.get(
    "/export",
    response_class=Response,
    responses={
        status.HTTP_200_OK: {"content": {"application/json": {}}, "description": "The player's data as a file"},
        status.HTTP_429_TOO_MANY_REQUESTS: {"description": "Too many downloads inside the window"},
    },
)
def export_my_data(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    zone: tzinfo = Depends(player_time_zone),
) -> Response:
    """Download my data (#135): the account, character, quests with their conversations, mistakes,
    skill records, level test result, decisions, trust, review cards and badges, as one JSON file.

    Built for this request and not kept on the server; it changes nothing. The password hash, the
    token version and other players' data are never in it. 429 after settings.export_rate_limit
    downloads inside the window.
    """
    settings = get_settings()
    key = str(current_user.id)
    window = settings.export_rate_window_seconds
    raise_if_limited(export_limiter, key, settings.export_rate_limit, window, detail=TOO_MANY_EXPORTS)
    export_limiter.hit(key, window)

    data = export_player_data(db, current_user)
    filename = export_filename(datetime.now(zone).date())
    return Response(
        content=json.dumps(data, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            # Personal data: no browser or proxy keeps a copy
            "Cache-Control": "no-store",
        },
    )
