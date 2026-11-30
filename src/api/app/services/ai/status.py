"""What the game knows about the AI provider right now, for /api/health and the player (#105).

The health check never calls the provider (it would cost a request and could be slow). Instead the
AI clients report the outcome of every call here, and the health check reads the last one that
says something lasting:

- "ok": the last call that settled anything succeeded.
- "auth" / "model_not_found": the provider rejected the key or the model. Trying again does not
  help; someone has to fix AI_API_KEY or AI_MODEL in .env.
- Temporary failures (timeout, network, rate_limited, unavailable, …) do not change the status:
  the provider may answer the next message.

Only these short words are kept, never the key, the prompt, the player's text or provider text. The
status lives in the memory of one API process and starts as "unknown" until the first call.
"""

from threading import Lock

# Reasons a retry cannot fix: the server's AI settings are wrong or missing
SETUP_PROBLEMS = frozenset({"not_configured", "auth", "model_not_found"})

AiStatus = str  # "unknown", "ok", "not_configured", "auth" or "model_not_found"


def is_setup_problem(reason: str | None) -> bool:
    return reason in SETUP_PROBLEMS


class AiStatusTracker:
    def __init__(self) -> None:
        self._lock = Lock()
        self._last: AiStatus = "unknown"

    def record(self, outcome: str) -> None:
        """Called by the AI clients after every call with its outcome ("ok" or an AiError reason)."""
        if outcome != "ok" and not is_setup_problem(outcome):
            return
        with self._lock:
            self._last = outcome

    def last(self) -> AiStatus:
        with self._lock:
            return self._last

    def reset(self) -> None:
        with self._lock:
            self._last = "unknown"


ai_status_tracker = AiStatusTracker()
