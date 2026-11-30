"""The Claude client (#101): request shape, refusals, error mapping and configuration.

A fake SDK object stands in for `anthropic.Anthropic`, so no test ever reaches the real API. The
errors are the SDK's own exception classes, built the way the SDK builds them.
"""

import logging
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from app.core.config import Settings
from app.services.ai.analysis import FALLBACK_NPC_REPLY, analyze_message
from app.services.ai.anthropic_client import (
    DEFAULT_ANTHROPIC_MODEL,
    DEFAULT_EFFORT,
    FALLBACK_BETA,
    MAX_TOKENS,
    AnthropicClient,
)
from app.services.ai.client import AiError, build_client
from tests.ai_fakes import FakeClock, job_interview_context, reply_json

KEY = "sk-ant-SECRET-TEST-KEY"
SYSTEM = "You play Olivia. SYSTEM-PROMPT-MARKER"
USER = "<player_message>PLAYER-TEXT-MARKER</player_message>"
REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def text_block(text: str):
    return SimpleNamespace(type="text", text=text)


def response(*blocks, stop_reason="end_turn", stop_details=None):
    return SimpleNamespace(content=list(blocks), stop_reason=stop_reason, stop_details=stop_details)


class FakeMessages:
    def __init__(self, outcomes):
        self._outcomes = list(outcomes)
        self.calls: list[dict] = []

    def create(self, **request):
        self.calls.append(request)
        assert self._outcomes, "the fake SDK was called more often than the test expected"
        outcome = self._outcomes.pop(0)
        if callable(outcome):
            # A step that needs the request, e.g. a slow provider that uses up its whole timeout
            outcome = outcome(request)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeSdk:
    """Looks like anthropic.Anthropic for the two calls the client makes."""

    def __init__(self, *outcomes):
        self.messages = FakeMessages(outcomes)
        self.beta = SimpleNamespace(messages=FakeMessages(outcomes))
        self.options: list[dict] = []

    def with_options(self, **options):
        # The real SDK returns a copy with other settings; the fake records them and stays itself
        self.options.append(options)
        return self


def client_for(model: str, *outcomes) -> tuple[AnthropicClient, FakeSdk]:
    sdk = FakeSdk(*outcomes)
    return AnthropicClient(api_key=KEY, model=model, sdk=sdk), sdk


def status_error(cls, status: int):
    return cls("provider text that quotes PLAYER-TEXT-MARKER", response=httpx2.Response(status, request=REQUEST), body=None)


# --- the request ---------------------------------------------------------------------------------


def test_a_good_reply_is_returned_and_thinking_blocks_are_skipped():
    client, sdk = client_for("claude-haiku-5-5", response(SimpleNamespace(type="thinking", thinking=""), text_block('{"ok": true}')))

    assert client.complete(SYSTEM, USER) == '{"ok": true}'
    request = sdk.messages.calls[0]
    assert request == {
        "model": "claude-haiku-5-5",
        "max_tokens": MAX_TOKENS,
        "system": SYSTEM,
        "messages": [{"role": "user", "content": USER}],
        "output_config": {"effort": DEFAULT_EFFORT},
    }
    # Sampling parameters are rejected by the current API version, and the key never goes in the body
    assert "temperature" not in request and KEY not in str(request)


@pytest.mark.parametrize("model", ["claude-opus-5-5", "claude-sonnet-5-5"])
def test_models_with_server_fallbacks_ask_for_them(model):
    client, sdk = client_for(model, response(text_block("{}")))

    client.complete(SYSTEM, USER)

    assert sdk.messages.calls == []
    request = sdk.beta.messages.calls[0]
    assert request["betas"] == [FALLBACK_BETA]
    assert request["fallbacks"] == "default"
    assert client.uses_server_fallbacks


def test_haiku_has_no_server_fallbacks_and_uses_the_plain_endpoint():
    client, sdk = client_for("claude-haiku-5-5", response(text_block("{}")))

    client.complete(SYSTEM, USER)

    assert sdk.beta.messages.calls == [] and len(sdk.messages.calls) == 1
    assert not client.uses_server_fallbacks


# --- answers that cannot be used ------------------------------------------------------------------


def test_a_refusal_becomes_refused_with_only_its_category():
    details = SimpleNamespace(category="cyber", explanation="quotes PLAYER-TEXT-MARKER")
    client, _ = client_for("claude-haiku-5-5", response(stop_reason="refusal", stop_details=details))

    with pytest.raises(AiError) as caught:
        client.complete(SYSTEM, USER)

    assert caught.value.reason == "refused"
    assert str(caught.value) == "refused: cyber"


def test_a_refusal_ends_in_the_safe_fallback_reply_and_changes_nothing():
    client, _ = client_for("claude-haiku-5-5", response(stop_reason="refusal"))

    result = analyze_message(client, job_interview_context(), "Hello, I am Sam.")

    assert result.status == "ai_unavailable"
    assert result.npc_reply == FALLBACK_NPC_REPLY
    assert result.reason == "refused"


@pytest.mark.parametrize(
    ("reply", "detail"),
    [
        (response(text_block('{"npc_reply": "Hel'), stop_reason="max_tokens"), "max_tokens"),
        (response(), "empty text"),
        (response(text_block("   ")), "empty text"),
    ],
    ids=["cut-off", "no-blocks", "blank"],
)
def test_an_unusable_answer_is_a_bad_response(reply, detail):
    client, _ = client_for("claude-haiku-5-5", reply)

    with pytest.raises(AiError) as caught:
        client.complete(SYSTEM, USER)

    assert caught.value.reason == "bad_response"
    assert detail in str(caught.value)


def test_a_valid_claude_reply_goes_through_the_whole_analysis():
    client, _ = client_for("claude-opus-5-5", response(text_block(reply_json())))

    result = analyze_message(client, job_interview_context(), "Last year I work in a restaurant.")

    assert result.ok
    assert result.analysis.detected_errors[0].corrected == "Last year I worked in a restaurant."


# --- errors ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("error", "reason", "retryable"),
    [
        (anthropic.APITimeoutError(request=REQUEST), "timeout", True),
        (anthropic.APIConnectionError(request=REQUEST), "network", True),
        (status_error(anthropic.RateLimitError, 429), "rate_limited", True),
        (status_error(anthropic.OverloadedError, 529), "unavailable", True),
        (status_error(anthropic.InternalServerError, 500), "unavailable", True),
        (status_error(anthropic.NotFoundError, 404), "model_not_found", False),
        (status_error(anthropic.AuthenticationError, 401), "auth", False),
        (status_error(anthropic.PermissionDeniedError, 403), "auth", False),
        (status_error(anthropic.BadRequestError, 400), "bad_request", False),
    ],
    ids=["timeout", "network", "429", "529", "500", "404", "401", "403", "400"],
)
def test_sdk_errors_become_our_reasons(error, reason, retryable):
    client, _ = client_for("claude-haiku-5-5", error)

    with pytest.raises(AiError) as caught:
        client.complete(SYSTEM, USER)

    assert caught.value.reason == reason
    assert caught.value.retryable is retryable


def test_error_messages_and_logs_never_contain_the_key_the_prompt_or_provider_text(caplog):
    client, _ = client_for("claude-haiku-5-5", status_error(anthropic.BadRequestError, 400))

    with caplog.at_level(logging.INFO, logger="speakquest.ai"), pytest.raises(AiError) as caught:
        client.complete(SYSTEM, USER)

    for text in (str(caught.value), caplog.text):
        for secret in (KEY, "SYSTEM-PROMPT-MARKER", "PLAYER-TEXT-MARKER", "provider text"):
            assert secret not in text
    assert "provider=anthropic model=claude-haiku-5-5 outcome=bad_request" in caplog.text


# --- configuration --------------------------------------------------------------------------------


def test_build_client_creates_a_claude_client_with_the_defaults():
    client = build_client(Settings(_env_file=None, ai_provider="Anthropic", ai_api_key=KEY))

    assert isinstance(client, AnthropicClient)
    assert client._model == DEFAULT_ANTHROPIC_MODEL and client._effort == DEFAULT_EFFORT
    # The configured key is used, never an `ant` login or another key from the machine, and the SDK
    # retries a transient failure once, like the Gemini client
    assert client._sdk.api_key == KEY
    assert client._sdk.max_retries == 1


def test_model_effort_and_timeout_come_from_the_settings():
    client = build_client(
        Settings(
            _env_file=None, ai_provider="anthropic", ai_api_key=KEY, ai_model="claude-haiku-5-5",
            ai_effort="medium", ai_timeout_seconds=12,
        )
    )

    assert client._model == "claude-haiku-5-5" and client._effort == "medium"
    assert client._sdk.timeout == 12


def test_an_unknown_effort_is_a_configuration_error():
    with pytest.raises(AiError) as caught:
        build_client(Settings(_env_file=None, ai_provider="anthropic", ai_api_key=KEY, ai_effort="turbo"))

    assert caught.value.reason == "not_configured"
    assert "AI_EFFORT" in str(caught.value)


# --- the per-message time budget (#24) ------------------------------------------------------------

BUDGET_CLIENT_MODEL = "claude-haiku-5-5"


def budget_client(
    *outcomes, timeout: float = 20.0, clock: FakeClock | None = None
) -> tuple[AnthropicClient, FakeSdk, FakeClock, list[float]]:
    sdk, clock, sleeps = FakeSdk(*outcomes), clock or FakeClock(), []

    def sleep(seconds: float) -> None:
        # The pause before the retry uses up budget like a real one
        sleeps.append(seconds)
        clock.advance(seconds)

    client = AnthropicClient(api_key=KEY, model=BUDGET_CLIENT_MODEL, timeout=timeout, sdk=sdk, clock=clock, sleep=sleep)
    return client, sdk, clock, sleeps


def times_out_after(clock: FakeClock):
    """A provider that never answers: the attempt uses up its whole timeout, then the SDK gives up."""

    def step(request):
        clock.advance(request["timeout"])
        return anthropic.APITimeoutError(request=REQUEST)

    return step


def test_without_a_deadline_the_request_is_unchanged_and_the_sdk_retries_itself():
    client, sdk, _, _ = budget_client(response(text_block("hi")))

    assert client.complete(SYSTEM, USER) == "hi"
    assert sdk.options == [] and "timeout" not in sdk.messages.calls[0]


def test_with_a_deadline_the_attempt_gets_only_the_time_that_is_left_and_no_sdk_retry():
    client, sdk, clock, _ = budget_client(response(text_block("hi")))

    assert client.complete(SYSTEM, USER, deadline=clock() + 7.5) == "hi"
    assert sdk.options == [{"max_retries": 0}]
    assert sdk.messages.calls[0]["timeout"] == 7.5


def test_the_configured_timeout_still_caps_an_attempt_with_a_long_budget():
    client, sdk, clock, _ = budget_client(response(text_block("hi")), timeout=20.0)

    client.complete(SYSTEM, USER, deadline=clock() + 60)

    assert sdk.messages.calls[0]["timeout"] == 20.0


def test_a_transient_failure_is_retried_once_when_the_retry_still_fits():
    client, sdk, clock, sleeps = budget_client(status_error(anthropic.OverloadedError, 529), response(text_block("hi")))

    assert client.complete(SYSTEM, USER, deadline=clock() + 30) == "hi"
    assert len(sdk.messages.calls) == 2 and sleeps == [1.0]


def test_a_provider_that_never_answers_is_given_up_within_the_budget():
    clock = FakeClock()
    client, sdk, _, _ = budget_client(times_out_after(clock), times_out_after(clock), clock=clock)
    started = clock()

    with pytest.raises(AiError) as caught:
        client.complete(SYSTEM, USER, deadline=started + 30)

    assert caught.value.reason == "timeout"
    # First attempt: the configured 20 s; the retry only gets the 9 s left after the 1 s pause
    assert [call["timeout"] for call in sdk.messages.calls] == [20.0, 9.0]
    assert clock() - started <= 30


def test_no_retry_is_started_when_it_could_not_finish_in_time():
    clock = FakeClock()
    client, sdk, _, sleeps = budget_client(times_out_after(clock), clock=clock)

    with pytest.raises(AiError) as caught:
        client.complete(SYSTEM, USER, deadline=clock() + 21)

    assert caught.value.reason == "timeout"
    assert len(sdk.messages.calls) == 1 and sleeps == []


def test_a_spent_budget_does_not_call_the_provider_at_all():
    client, sdk, clock, _ = budget_client()

    with pytest.raises(AiError) as caught:
        client.complete(SYSTEM, USER, deadline=clock() + 1)

    assert caught.value.reason == "timeout" and sdk.messages.calls == []


def test_a_message_budget_reaches_claude_without_breaking_the_analysis():
    # Regression: the analysis passes deadline=...; a Claude client without it raised TypeError
    client, sdk, clock, _ = budget_client(response(text_block(reply_json())))

    # One clock for both sides: with the real one, the deadline depends on how long the machine has
    # been up and can fall before the fake clock's start (it did on a fresh CI runner)
    result = analyze_message(
        client, job_interview_context(), "I has a interview today.", budget_seconds=30, clock=clock
    )

    assert result.ok
    assert sdk.messages.calls[0]["timeout"] <= 30
