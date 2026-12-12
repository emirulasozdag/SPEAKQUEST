"""The AI status in /api/health (#105): what the last AI call said, without ever calling the provider.

A rejected key or a wrong model is a lasting problem and shows up until a call works again; a
timeout or a busy provider does not change the status. Nothing secret ever reaches the answer.
"""

import anthropic
import httpx2
import pytest

from app.core.config import Settings
from app.routers import health as health_router
from app.services.ai.anthropic_client import AnthropicClient
from app.services.ai.client import AiError, GeminiClient, is_configured
from app.services.ai.status import AiStatusTracker, ai_status_tracker, is_setup_problem
from tests.ai_fakes import FakeTransport, gemini_error, gemini_ok

KEY = "SECRET-TEST-KEY"
CONFIGURED = Settings(_env_file=None, ai_provider="gemini", ai_api_key=KEY)


@pytest.fixture
def settings_for_health(monkeypatch):
    """Lets a test choose the settings /api/health sees, instead of the developer's own .env."""

    def use(settings: Settings) -> None:
        monkeypatch.setattr(health_router, "get_settings", lambda: settings)

    use(CONFIGURED)
    return use


def gemini(*responses) -> GeminiClient:
    return GeminiClient(api_key=KEY, model="m", transport=FakeTransport(*responses), sleep=lambda _: None)


def ai_in_health(client) -> str:
    return client.get("/api/health").json()["ai"]


# --- the tracker ---------------------------------------------------------------------------------


def test_the_status_is_unknown_until_the_first_call():
    assert AiStatusTracker().last() == "unknown"


@pytest.mark.parametrize("reason", ["auth", "model_not_found", "not_configured"])
def test_a_setup_problem_is_kept_until_a_call_works(reason):
    tracker = AiStatusTracker()

    tracker.record(reason)
    assert tracker.last() == reason

    tracker.record("ok")
    assert tracker.last() == "ok"


@pytest.mark.parametrize("reason", ["timeout", "network", "rate_limited", "unavailable", "bad_response", "refused"])
def test_a_temporary_failure_leaves_the_status_as_it_was(reason):
    tracker = AiStatusTracker()
    tracker.record("ok")

    tracker.record(reason)

    assert tracker.last() == "ok"
    assert not is_setup_problem(reason)


def test_only_a_supported_provider_with_a_key_counts_as_configured():
    assert is_configured(CONFIGURED)
    assert is_configured(Settings(_env_file=None, ai_provider=" Anthropic ", ai_api_key=KEY))
    assert not is_configured(Settings(_env_file=None, ai_provider="", ai_api_key=KEY))
    assert not is_configured(Settings(_env_file=None, ai_provider="gemini", ai_api_key=""))
    assert not is_configured(Settings(_env_file=None, ai_provider="openai", ai_api_key=KEY))


# --- the clients report every call ---------------------------------------------------------------


def test_a_rejected_gemini_key_is_reported_and_a_later_success_clears_it():
    with pytest.raises(AiError):
        gemini(gemini_error(400, "INVALID_ARGUMENT", "API_KEY_INVALID")).complete("system", "user")
    assert ai_status_tracker.last() == "auth"

    gemini(gemini_ok("hello")).complete("system", "user")
    assert ai_status_tracker.last() == "ok"


def test_a_gemini_timeout_does_not_hide_a_working_key():
    gemini(gemini_ok("hello")).complete("system", "user")

    with pytest.raises(AiError):
        gemini(TimeoutError(), TimeoutError()).complete("system", "user")

    assert ai_status_tracker.last() == "ok"


def test_a_rejected_claude_key_is_reported():
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    error = anthropic.AuthenticationError("bad key", response=httpx2.Response(401, request=request), body=None)

    class RejectingMessages:
        def create(self, **_request):
            raise error

    class Sdk:
        messages = RejectingMessages()

    with pytest.raises(AiError):
        AnthropicClient(api_key=KEY, model="claude-haiku-5-5", sdk=Sdk()).complete("system", "user")

    assert ai_status_tracker.last() == "auth"


# --- /api/health ---------------------------------------------------------------------------------


def test_health_says_not_configured_without_a_provider(client, settings_for_health):
    settings_for_health(Settings(_env_file=None, ai_provider="", ai_api_key=""))
    # Even an old "ok" from before does not count without settings
    ai_status_tracker.record("ok")

    assert ai_in_health(client) == "not_configured"


def test_health_follows_the_last_ai_call(client, settings_for_health):
    assert ai_in_health(client) == "unknown"

    ai_status_tracker.record("auth")
    assert ai_in_health(client) == "auth"

    ai_status_tracker.record("timeout")
    assert ai_in_health(client) == "auth"

    ai_status_tracker.record("ok")
    assert ai_in_health(client) == "ok"


def test_health_never_calls_the_provider_and_never_shows_the_key(client, settings_for_health, monkeypatch):
    def no_calls(*_args, **_kwargs):
        raise AssertionError("the health check called the AI provider")

    monkeypatch.setattr(GeminiClient, "complete", no_calls)
    ai_status_tracker.record("auth")

    response = client.get("/api/health")

    assert response.status_code == 200
    assert KEY not in response.text
    assert set(response.json()) == {"status", "database", "database_schema", "environment", "ai"}
