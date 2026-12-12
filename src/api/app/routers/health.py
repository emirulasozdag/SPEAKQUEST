from fastapi import APIRouter

from app.core.config import get_settings
from app.core.database import database_is_reachable, schema_status
from app.schemas.health import HealthResponse
from app.services.ai.client import is_configured
from app.services.ai.status import ai_status_tracker

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Liveness check used by the frontend status badge and by Docker.

    The AI status comes from the outcome of earlier AI calls; this check never calls the provider.
    """
    settings = get_settings()
    reachable = database_is_reachable()
    return HealthResponse(
        status="ok",
        database="ok" if reachable else "unavailable",
        # Not asked when the database is down, so the check does not wait for a second timeout
        database_schema=schema_status() if reachable else "unknown",
        environment=settings.environment,
        ai=ai_status_tracker.last() if is_configured(settings) else "not_configured",
    )
