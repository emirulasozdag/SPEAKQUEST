from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    database: str
    environment: str
    # "not_configured" (no AI_PROVIDER or AI_API_KEY), "unknown" (no AI call since the API started),
    # "ok" (the last AI call worked), or a problem a retry cannot fix: "auth" (key rejected) or
    # "model_not_found" (AI_MODEL wrong). Temporary failures do not change it (#105).
    ai: str
