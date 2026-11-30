"""The Anthropic Claude implementation of AiClient (#101), through the official `anthropic` SDK.

It follows the same rules as the Gemini client (client.py):
- complete(system, user) -> text; every failure becomes an AiError with a short, stable reason.
- Only transient failures (timeout, network, 429, 5xx, overloaded) are retried, and only once:
  the SDK does that retry itself (max_retries=1).
- Errors and logs never contain the API key, the prompt, the player's text or provider text.

Claude may decline a request for safety reasons (stop_reason "refusal"); that is not something to
show the player, so it becomes AiError("refused") and the game answers with its safe fallback line.
On the models that support it, the request also asks the API to retry a declined request on a
fallback model by itself (server-side fallbacks), so a false positive rarely reaches the player.

With a deadline (#24) the SDK's own retry is switched off for that call: each attempt gets only the
time that is left, and the one retry is made here, only if it can still finish in time, exactly
like the Gemini client.
"""

import logging
import time
from collections.abc import Callable, Iterable
from typing import Any

import anthropic

from app.services.ai.client import MIN_ATTEMPT_SECONDS, AiError
from app.services.ai.status import ai_status_tracker

logger = logging.getLogger("speakquest.ai")

DEFAULT_ANTHROPIC_MODEL = "claude-opus-5-5"
# How much the model thinks before answering. The game waits for every reply, and one dialogue
# turn is a short, well-specified task, so "low" keeps it quick; AI_EFFORT can raise it.
DEFAULT_EFFORT = "low"
EFFORT_LEVELS = frozenset({"low", "medium", "high", "xhigh", "max"})
# Room for the model's (hidden) reasoning plus a short JSON answer
MAX_TOKENS = 8000

FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Models on which the API can re-run a declined request on a fallback model by itself
MODELS_WITH_SERVER_FALLBACKS = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-opus-5", "claude-fable-5")


class AnthropicClient:
    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_ANTHROPIC_MODEL,
        timeout: float = 20.0,
        effort: str = DEFAULT_EFFORT,
        sdk: Any | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        retry_delay: float = 1.0,
    ) -> None:
        if effort not in EFFORT_LEVELS:
            raise AiError("not_configured", f"AI_EFFORT must be one of {sorted(EFFORT_LEVELS)}")
        self._model = model
        self._effort = effort
        self._timeout = timeout
        self._clock = clock
        self._sleep = sleep
        self._retry_delay = retry_delay
        # The key is passed explicitly, so a local `ant` login or another key can never be used
        # instead; tests pass a fake SDK object and never reach the network.
        self._sdk = sdk or anthropic.Anthropic(api_key=api_key, timeout=timeout, max_retries=1)

    @property
    def uses_server_fallbacks(self) -> bool:
        return self._model.startswith(MODELS_WITH_SERVER_FALLBACKS)

    def complete(self, system: str, user: str, deadline: float | None = None) -> str:
        if deadline is None:
            return self._attempt(system, user, deadline=None)
        try:
            return self._attempt(system, user, deadline=deadline)
        except AiError as first:
            if not first.retryable or not self._has_time_for_retry(deadline):
                raise
            self._sleep(self._retry_delay)
            return self._attempt(system, user, deadline=deadline)

    def _has_time_for_retry(self, deadline: float) -> bool:
        return deadline - self._clock() - self._retry_delay >= MIN_ATTEMPT_SECONDS

    def _attempt(self, system: str, user: str, deadline: float | None) -> str:
        started = time.perf_counter()
        try:
            response = self._send(system, user, deadline)
            text = _answer_text(response)
        except AiError as exc:
            self._log(started, exc.reason)
            raise
        self._log(started, "ok")
        return text

    def _send(self, system: str, user: str, deadline: float | None) -> Any:
        sdk = self._sdk
        request: dict[str, Any] = {
            "model": self._model,
            "max_tokens": MAX_TOKENS,
            "system": system,
            "messages": [{"role": "user", "content": user}],
            "output_config": {"effort": self._effort},
        }
        if deadline is not None:
            remaining = deadline - self._clock()
            if remaining < MIN_ATTEMPT_SECONDS:
                raise AiError("timeout", "no time left for this message")
            # The retry is ours (complete), so the SDK must not add a second one inside this attempt
            sdk = sdk.with_options(max_retries=0)
            request["timeout"] = min(self._timeout, remaining)
        try:
            if self.uses_server_fallbacks:
                return sdk.beta.messages.create(**request, betas=[FALLBACK_BETA], fallbacks="default")
            return sdk.messages.create(**request)
        except anthropic.APIError as exc:
            raise _error_for(exc) from None

    def _log(self, started: float, outcome: str) -> None:
        ai_status_tracker.record(outcome)
        # Only metadata: never the prompt, the player's text or the key
        logger.info(
            "ai call provider=anthropic model=%s outcome=%s ms=%d",
            self._model,
            outcome,
            (time.perf_counter() - started) * 1000,
        )


def _error_for(exc: anthropic.APIError) -> AiError:
    """Map an SDK error to our reasons. The SDK's message is never copied: it may quote the request."""
    # Most specific first: a timeout is also a connection error, overloaded is also a status error
    if isinstance(exc, anthropic.APITimeoutError):
        return AiError("timeout")
    if isinstance(exc, anthropic.APIConnectionError):
        return AiError("network", type(exc).__name__)
    if isinstance(exc, anthropic.RateLimitError):
        return AiError("rate_limited")
    if isinstance(exc, (anthropic.OverloadedError, anthropic.InternalServerError)):
        return AiError("unavailable")
    if isinstance(exc, anthropic.NotFoundError):
        return AiError("model_not_found", "check AI_MODEL")
    if isinstance(exc, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
        return AiError("auth", "check AI_API_KEY")
    if isinstance(exc, anthropic.APIStatusError):
        if exc.status_code >= 500:
            return AiError("unavailable")
        return AiError("bad_request", f"HTTP {exc.status_code}")
    return AiError("bad_response", type(exc).__name__)


def _answer_text(response: Any) -> str:
    stop_reason = getattr(response, "stop_reason", None)
    if stop_reason == "refusal":
        # Category only (e.g. "cyber"); the explanation could echo the request
        details = getattr(response, "stop_details", None)
        raise AiError("refused", str(getattr(details, "category", "") or ""))
    if stop_reason == "max_tokens":
        # A JSON reply cut in the middle is useless; the analysis layer answers with its fallback
        raise AiError("bad_response", "max_tokens")
    text = "".join(_text_blocks(getattr(response, "content", None) or []))
    if not text.strip():
        raise AiError("bad_response", "empty text")
    return text


def _text_blocks(blocks: Iterable[Any]) -> Iterable[str]:
    # Thinking blocks (empty by default) and fallback markers are not part of the answer
    for block in blocks:
        if getattr(block, "type", None) == "text":
            yield block.text
