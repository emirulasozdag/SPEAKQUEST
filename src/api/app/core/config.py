"""Application settings, loaded from environment variables (and an optional .env file)."""

import logging
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# src/frontend when running locally, /frontend inside the Docker container
DEFAULT_FRONTEND_DIR = Path(__file__).resolve().parents[3] / "frontend"

# The repository's .env (next to docker-compose.yml), so the API started from src/api reads the same
# file as Docker. A .env in the working directory is read after it and wins. Inside the container this
# path does not exist and Docker passes the values as environment variables instead.
ROOT_ENV_FILE = Path(__file__).resolve().parents[2].parent.parent / ".env"

# Secret keys that are public (the default here and the example in .env.example) and the
# shortest key accepted outside development. Anyone who knows the key can forge a login token.
DEFAULT_SECRET_KEY = "dev-only-change-me"
EXAMPLE_SECRET_KEY = "change-me-to-a-long-random-value"
MIN_SECRET_KEY_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(ROOT_ENV_FILE, ".env"), extra="ignore")

    app_name: str = "SpeakQuest API"
    environment: str = "development"

    database_url: str = "postgresql+psycopg://speakquest:speakquest@localhost:5433/speakquest"
    secret_key: str = DEFAULT_SECRET_KEY
    access_token_expire_minutes: int = 60 * 24

    # Which AI provider answers the player: gemini or anthropic (docs/decisions/0001-ai-provider.md).
    # Empty means "not configured": the game stays playable and returns the safe fallback reply.
    ai_provider: str = ""
    ai_api_key: str = ""
    # Provider model names are retired quickly, so the name is a setting; empty uses the default
    ai_model: str = ""
    # A normal answer takes 1-4 seconds; a call longer than this hangs, and one retry follows. Short
    # enough that the retry gets its full time too within the budget below
    ai_timeout_seconds: float = 12.0
    # All AI calls for one player message together (retries and the correction attempt included)
    # finish within this time; what does not fit becomes the safe fallback reply
    ai_message_budget_seconds: float = 30.0
    # Anthropic only: how much Claude thinks before answering (low, medium, high, xhigh, max).
    # Every dialogue turn makes the player wait, so the default is low (#101)
    ai_effort: str = "low"

    # The characters' AI voices (services/ai/speech.py), only with AI_PROVIDER=gemini. Off, or when the
    # AI cannot answer, the browser's own voice reads the lines. An empty model name uses the defaults
    ai_voices: bool = True
    ai_voice_model: str = ""

    # Dialogue messages one player may send inside the window; the next one gets 429. It protects
    # the AI quota (the free Gemini tier allows only a few requests per minute) from one player
    dialogue_rate_limit: int = 10
    dialogue_rate_window_seconds: int = 60

    # Failed logins allowed per email + IP inside the window; the next attempt gets 429
    login_rate_limit: int = 5
    login_rate_window_seconds: int = 60
    # Registration attempts allowed per IP inside the window
    register_rate_limit: int = 5
    register_rate_window_seconds: int = 60
    # Wrong current passwords allowed per account inside the window, for changing the password and
    # deleting the account; someone holding a stolen session cannot guess the password endlessly
    password_check_rate_limit: int = 5
    password_check_rate_window_seconds: int = 900
    # "Download my data" requests one player may make inside the window (#135); each one reads all
    # of the player's rows, so a script cannot make the server do that over and over
    export_rate_limit: int = 5
    export_rate_window_seconds: int = 600

    # Demo accounts for a presentation (services/demo.py): the login page lists them and logs in
    # with one click. Never turn this on where other people can reach the game; it is always off
    # when ENVIRONMENT is production
    demo_mode: bool = False

    frontend_dir: Path = DEFAULT_FRONTEND_DIR


@lru_cache
def get_settings() -> Settings:
    return Settings()


class InsecureSecretKeyError(RuntimeError):
    pass


def secret_key_problem(settings: Settings) -> str | None:
    """Why the secret key is unsafe, or None. The message never contains the key itself."""
    if settings.secret_key in (DEFAULT_SECRET_KEY, EXAMPLE_SECRET_KEY):
        return "SECRET_KEY is still the public default value"
    if len(settings.secret_key) < MIN_SECRET_KEY_LENGTH:
        return f"SECRET_KEY is shorter than {MIN_SECRET_KEY_LENGTH} characters"
    return None


def check_secret_key(settings: Settings, logger: logging.Logger) -> None:
    """Refuse to start with an unsafe secret key outside development; only warn in development."""
    problem = secret_key_problem(settings)
    if problem is None:
        return
    advice = 'Set a new one in .env, e.g. from: python -c "import secrets; print(secrets.token_urlsafe(48))"'
    if settings.environment != "development":
        raise InsecureSecretKeyError(f"{problem} (ENVIRONMENT={settings.environment}). {advice}")
    logger.warning("%s. Fine for local development only. %s", problem, advice)
