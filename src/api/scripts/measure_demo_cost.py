"""Count the AI requests and tokens of one demo session and estimate what it costs (#24).

Both players of docs/demo.md (Ayşe: nine quests, Burak: eight) play their scenario through the app's
own API, in-process, on an empty in-memory SQLite database. Every AI call goes through the app's
real path (prompt, validation, the one correction attempt, the client's retry), so the numbers are
the ones a real demo produces: long conversations send more history, retries count as requests.

    cd src/api && python scripts/measure_demo_cost.py --offline   # no AI call, tokens estimated
    cd src/api && python scripts/measure_demo_cost.py --live      # the configured provider

`--live` calls the provider configured in the project's .env (AI_PROVIDER, AI_API_KEY) and reads
the exact token counts from its answers; the key is never printed. `--offline` answers every message
with a scripted valid reply and estimates tokens from the text length (about 4 characters per token),
so it is good for the request count and a rough size, not for exact tokens.

JSON goes to stdout, a short readable summary to stderr. CI does not run the live mode; the offline
mode and the arithmetic are tested in tests/test_measure_demo_cost.py.
"""

import argparse
import json
import logging
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.content.schema import load_content  # noqa: E402
from app.content.seed import seed_content  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.database import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402
from app.routers.dialogue import message_limiter  # noqa: E402
from app.services.ai.client import DEFAULT_GEMINI_MODEL, AiClient, GeminiClient, urllib_transport  # noqa: E402
from app.services.ai.client import get_ai_client  # noqa: E402

# Standard paid tier of gemini-3.1-flash-lite, USD per 1M tokens (ai.google.dev/gemini-api/docs/pricing,
# checked 3 Nov 2026). Output includes thinking tokens. The free tier costs nothing within its limits.
INPUT_PRICE_PER_M = 0.25
OUTPUT_PRICE_PER_M = 1.50
CHARS_PER_TOKEN = 4
# The free tier allows a few requests per minute; the same pause as scripts/evaluate_analysis.py
LIVE_DELAY_SECONDS = 4.5
PASSWORD = "demo-cost-measurement"


@dataclass(frozen=True)
class QuestPlay:
    slug: str
    messages: tuple[str, ...]
    # (decision id, option id) chosen in the "Your choice" panel, if the quest has one
    decision: tuple[str, str] | None = None


@dataclass(frozen=True)
class DemoPlayer:
    name: str
    quests: tuple[QuestPlay, ...]
    expected_ending: str


# docs/demo.md, word for word: if the scenario there changes, change it here too
NEIGHBOR_DECISION = ("help_alex_move", "help")
# Both players say no in the two Riverside Market quests (docs/demo.md, section 5), so the
# River Festival stays closed and neither reaches A Place in the City: their endings do not change
MARKET_DECISION = ("festival_volunteer", "busy_weekend")
WORK_DECISION = ("late_customer", "come_back_tomorrow")
# docs/demo.md, section 6: the two quests without a decision, open on every path (#140). Both
# players play them last, so their endings do not change
AFTER_WORK = {
    "Ayşe": (
        QuestPlay(
            "the_house_meeting",
            (
                "I usually leave home at half past eight and I come back at six. Yesterday I miss my bus!",
                "I always do my washing on Saturday morning, and I never play music after ten.",
                "OK, the bins go out on Wednesday evening. Last week I forget them, sorry!",
            ),
        ),
        QuestPlay(
            "a_weekend_away",
            (
                "When does your sister want to travel, and how long can she stay?",
                "How many people are going? How much do you want to spend?",
                "What does Grace like? Does she prefer the sea or a big city?",
                "Then I suggest Brighton. Last year I visit it and I love the seaside.",
            ),
        ),
    ),
    "Burak": (
        QuestPlay(
            "the_house_meeting",
            (
                "I usually leave home at eight and I take the bus to London Bridge.",
                "I always do my washing on Sunday. When you do your washing?",
                "OK, the bins go out on Wednesday evening. What time start the quiet hours?",
            ),
        ),
        QuestPlay(
            "a_weekend_away",
            (
                "When your sister wants to travel? And how long can she stay?",
                "How many people are going? How much you want to spend?",
                "What Grace likes? She prefers the sea or a city?",
                "I think Brighton is perfect: the train takes one hour and there is a nice B&B.",
            ),
        ),
    ),
}
AYSE = DemoPlayer(
    name="Ayşe",
    expected_ending="home_at_last",
    quests=(
        QuestPlay(
            "meet_your_neighbor",
            (
                "Hi Alex! Nice to meet you. I'm Ayşe and I am from Izmir, in Turkey.",
                "Yesterday I arrive in the city and I sleep very late. Every morning I usually go running in the park.",
                "Last week I pack all my boxes alone, so I know how heavy they are!",
            ),
            NEIGHBOR_DECISION,
        ),
        QuestPlay(
            "the_job_interview",
            (
                "Hello, I'm Ayşe. I am a university student from Izmir and I love travelling.",
                "Last summer I work in a hotel in Bodrum. I help tourists and I answer the phone every day.",
                "I want to work at Bright Path Travel because I love helping people plan their trips.",
            ),
        ),
        QuestPlay(
            "the_flat_viewing",
            (
                "How much is the rent for the flat?",
                "How many rooms does it have? Are the bills included?",
                "I need a quiet room for my work and a small kitchen. Last year I live in a very noisy flat.",
            ),
        ),
        QuestPlay(
            "morning_at_the_cafe",
            (
                "Good morning, Mia! Can I have a cappuccino and a cheese sandwich, please?",
                "With milk but no sugar, please. Yesterday I drink too much sugar at the station.",
                "I live in Linden House, next to your café. Last night I see your lights from my window.",
            ),
            ("watch_mia_bag", "watch"),
        ),
        QuestPlay(
            "the_missing_backpack",
            (
                "Yesterday afternoon I sit at the table near the window and I drink a coffee. "
                "I see a man with a big red bag next to the counter.",
                "When did you last see your backpack? Where was it exactly?",
                "I think you should call the police and ask the shop next door for their camera video.",
            ),
        ),
        QuestPlay(
            "a_walk_to_the_market",
            (
                "Hello Rosa! Where can I find a light bulb? Yesterday the light in my kitchen stop working.",
                "So the hardware stall is behind the fruit stalls, next to the old book stall. Thank you!",
                "I would like two light bulbs, please. Last night I cook my dinner in the dark!",
            ),
            MARKET_DECISION,
        ),
        QuestPlay(
            "first_day_at_work",
            (
                "Every morning I wake up at seven, I drink a cup of tea and I take the bus to work.",
                "A customer assistant checks the emails, prints the tickets and answers the phone. "
                "Yesterday I practise this with my sister.",
                "The weekend in Lisbon is two nights and it costs £320 per person. Last month my friend go there and she love it.",
            ),
            WORK_DECISION,
        ),
        *AFTER_WORK["Ayşe"],
    ),
)
BURAK = DemoPlayer(
    name="Burak",
    expected_ending="new_in_town",
    quests=(
        QuestPlay(
            "meet_your_neighbor",
            (
                "Hello Alex! My name is Burak and I come from Ankara.",
                "Where you work? I usually work from home every day.",
                "How long you live here? I go to the gym every Saturday.",
            ),
            NEIGHBOR_DECISION,
        ),
        QuestPlay(
            "the_flat_viewing",
            (
                "How much the rent is for this flat?",
                "How many rooms it has? The bills are included?",
                "I need a quiet place because I work from home. Last year I lived in a small flat near the station.",
            ),
        ),
        QuestPlay(
            "morning_at_the_cafe",
            (
                "Good morning, Mia! I would like a black tea and a croissant, please.",
                "Strong tea with no sugar, please. What time you open every day?",
                "I live in Linden House, next to the café. Where you buy your coffee beans?",
            ),
            ("watch_mia_bag", "in_a_hurry"),
        ),
        QuestPlay(
            "the_job_interview",
            (
                "Hello, my name is Burak. I am a software developer from Ankara.",
                "Last year I worked at a small travel agency. I organised trips for students and answered customer emails.",
                "I want to work here because I enjoy travel and I like helping customers.",
            ),
        ),
        QuestPlay(
            "a_walk_to_the_market",
            (
                "Hi Rosa! Where I can find a hook for my wall?",
                "OK, the hardware stall is behind the fruit stalls, next to the old book stall. Where the bus stop is?",
                "I would like two hooks, please, because I need them for my coats. How much they cost?",
            ),
            MARKET_DECISION,
        ),
        QuestPlay(
            "first_day_at_work",
            (
                "Every morning I get up at eight, I make a coffee and I read the news before work.",
                "A customer assistant checks the emails, prints the tickets and answers the phone. What time the office opens?",
                "The train tour of the Scottish Highlands is five days and it costs £590 per person. When you want to travel?",
            ),
            WORK_DECISION,
        ),
        *AFTER_WORK["Burak"],
    ),
)
DEMO_PLAYERS = (AYSE, BURAK)


# --- counting --------------------------------------------------------------------------------


@dataclass(frozen=True)
class AiCall:
    input_tokens: int
    output_tokens: int
    # True when the provider reported the counts, False when they were estimated from text length
    exact: bool


@dataclass
class PlayerRun:
    name: str
    messages: int = 0
    ok_messages: int = 0
    fallback_messages: int = 0
    quests_completed: int = 0
    ending: str | None = None
    expected_ending: str = ""
    problems: list[str] = field(default_factory=list)
    calls: list[AiCall] = field(default_factory=list)


def estimate_tokens(text: str) -> int:
    return max(1, round(len(text) / CHARS_PER_TOKEN)) if text else 0


def cost_usd(input_tokens: int, output_tokens: int, input_price: float, output_price: float) -> float:
    return input_tokens / 1_000_000 * input_price + output_tokens / 1_000_000 * output_price


def usage_from_gemini(payload: bytes) -> tuple[int, int] | None:
    """(input, output) tokens from a Gemini answer; output includes thinking. None if not reported."""
    try:
        usage = json.loads(payload)["usageMetadata"]
        return int(usage.get("promptTokenCount", 0)), int(usage.get("candidatesTokenCount", 0)) + int(
            usage.get("thoughtsTokenCount", 0)
        )
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def summarise(runs: list[PlayerRun], input_price: float, output_price: float, mode: str, model: str) -> dict:
    players = []
    for run in runs:
        input_tokens = sum(call.input_tokens for call in run.calls)
        output_tokens = sum(call.output_tokens for call in run.calls)
        players.append(
            {
                "name": run.name,
                "messages": run.messages,
                "ok_messages": run.ok_messages,
                "fallback_messages": run.fallback_messages,
                "quests_completed": run.quests_completed,
                "ending": run.ending,
                "expected_ending": run.expected_ending,
                "problems": run.problems,
                "ai_requests": len(run.calls),
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cost_usd": cost_usd(input_tokens, output_tokens, input_price, output_price),
            }
        )
    messages = sum(p["messages"] for p in players)
    requests = sum(p["ai_requests"] for p in players)
    input_tokens = sum(p["input_tokens"] for p in players)
    output_tokens = sum(p["output_tokens"] for p in players)
    total_cost = cost_usd(input_tokens, output_tokens, input_price, output_price)
    return {
        "mode": mode,
        "model": model,
        "exact_tokens": all(call.exact for run in runs for call in run.calls),
        "prices_usd_per_million": {"input": input_price, "output": output_price},
        "players": players,
        "session": {
            "messages": messages,
            "ai_requests": requests,
            "requests_per_message": requests / messages if messages else 0.0,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "input_tokens_per_request": input_tokens / requests if requests else 0.0,
            "output_tokens_per_request": output_tokens / requests if requests else 0.0,
            "cost_usd": total_cost,
            "cost_usd_per_message": total_cost / messages if messages else 0.0,
        },
    }


# --- the AI side ------------------------------------------------------------------------------


class ScriptedAi:
    """Offline stand-in: a valid reply that meets every objective of the quest being played."""

    def __init__(self, record: Callable[[AiCall], None]) -> None:
        self._record = record
        self.objectives: list[str] = []

    def complete(self, system: str, user: str, deadline: float | None = None) -> str:
        reply = json.dumps(
            {
                "npc_reply": "That sounds good! Tell me a little more, please.",
                "communication_success": True,
                "detected_errors": [],
                "correctly_used": [],
                "feedback": "Nice answer.",
                "suggested_story_action": "continue",
                "objectives_met": self.objectives,
            }
        )
        self._record(AiCall(estimate_tokens(system + user), estimate_tokens(reply), exact=False))
        return reply


def live_client(record: Callable[[AiCall], None]) -> AiClient:
    """The configured Gemini client, with a transport that also reads each answer's token counts."""
    settings = get_settings()
    if settings.ai_provider.strip().lower() != "gemini" or not settings.ai_api_key:
        raise SystemExit("--live needs AI_PROVIDER=gemini and AI_API_KEY in the project's .env")

    def counting_transport(url: str, headers: dict[str, str], body: bytes, timeout: float) -> tuple[int, bytes]:
        try:
            status, payload = urllib_transport(url, headers, body, timeout)
        except Exception:
            # A request that timed out or never connected is still a request (billed no tokens)
            record(AiCall(0, 0, exact=True))
            raise
        usage = usage_from_gemini(payload) if status == 200 else None
        if usage:
            record(AiCall(usage[0], usage[1], exact=True))
        else:
            # A failed request is still a request; the provider bills no tokens for it
            record(AiCall(0, 0, exact=True))
        return status, payload

    return GeminiClient(
        api_key=settings.ai_api_key,
        model=settings.ai_model or DEFAULT_GEMINI_MODEL,
        timeout=settings.ai_timeout_seconds,
        transport=counting_transport,
    )


# --- playing ----------------------------------------------------------------------------------


class Game:
    """One player, through the same API calls the frontend makes."""

    def __init__(self, http: TestClient, email: str) -> None:
        self.http = http
        self.headers: dict[str, str] = {}
        self.call("POST", "/auth/register", json={"email": email, "password": PASSWORD})
        token = self.call("POST", "/auth/login", json={"email": email, "password": PASSWORD}).json()
        self.headers = {"Authorization": f"Bearer {token['access_token']}"}
        character = {"character_name": "Demo", "avatar": 1, "english_level": "B1", "learning_goal": "everyday"}
        self.call("PUT", "/player/profile", json=character)

    def call(self, method: str, path: str, ok: bool = True, **kwargs):
        response = self.http.request(method, f"/api{path}", headers=self.headers, **kwargs)
        if ok and not response.is_success:
            raise RuntimeError(f"{method} {path} -> {response.status_code}")
        return response

    def quest_id(self, slug: str) -> int:
        return next(q["id"] for q in self.call("GET", "/quests").json() if q["slug"] == slug)


def play(http: TestClient, player: DemoPlayer, run: PlayerRun, ai: ScriptedAi | None, pause: float = 0.0) -> None:
    objectives = {quest.slug: [o.id for o in quest.objectives] for quest in load_content().quests}
    game = Game(http, f"{player.name.lower().replace('ş', 's')}@demo.example.com")
    for quest in player.quests:
        quest_id = game.quest_id(quest.slug)
        if game.call("POST", f"/quests/{quest_id}/start", ok=False).status_code != 201:
            run.problems.append(f"{quest.slug}: could not start")
            return
        if ai:
            ai.objectives = objectives[quest.slug]
        if quest.decision:
            decision = {"quest_id": quest_id, "decision_id": quest.decision[0], "option_id": quest.decision[1]}
            game.call("POST", "/story/decision", json=decision)
        for message in quest.messages:
            # Pause between messages for the free tier's per-minute limit, outside the message's AI
            # budget; the app's own per-player limit is lifted, a script is faster than a person
            time.sleep(pause)
            message_limiter.clear()
            body = game.call("POST", "/dialogue/message", json={"message": message}).json()
            run.messages += 1
            if body["status"] == "ok":
                run.ok_messages += 1
            else:
                run.fallback_messages += 1
        if game.call("POST", f"/quests/{quest_id}/complete", ok=False).status_code != 200:
            run.problems.append(f"{quest.slug}: objectives not met after the scenario's messages")
            return
        run.quests_completed += 1
    ending = game.call("GET", "/story/ending", ok=False)
    run.ending = ending.json().get("slug") if ending.is_success else None


def measure(mode: str, delay: float = LIVE_DELAY_SECONDS) -> list[PlayerRun]:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    seed_content(session)
    runs: list[PlayerRun] = []
    app.dependency_overrides[get_db] = lambda: session
    try:
        for player in DEMO_PLAYERS:
            run = PlayerRun(name=player.name, expected_ending=player.expected_ending)
            runs.append(run)
            scripted = ScriptedAi(run.calls.append) if mode == "offline" else None
            client = scripted or live_client(run.calls.append)
            app.dependency_overrides[get_ai_client] = lambda client=client: client
            play(TestClient(app), player, run, scripted, pause=0.0 if scripted else delay)
    finally:
        app.dependency_overrides.clear()
        session.close()
        engine.dispose()
    return runs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    where = parser.add_mutually_exclusive_group(required=True)
    where.add_argument("--offline", action="store_true", help="no AI call; tokens estimated from text length")
    where.add_argument("--live", action="store_true", help="the provider configured in .env; exact tokens")
    parser.add_argument("--input-price", type=float, default=INPUT_PRICE_PER_M, help="USD per 1M input tokens")
    parser.add_argument("--output-price", type=float, default=OUTPUT_PRICE_PER_M, help="USD per 1M output tokens")
    parser.add_argument("--delay", type=float, default=LIVE_DELAY_SECONDS, help="seconds between live messages")
    args = parser.parse_args(argv)
    mode = "live" if args.live else "offline"
    model = (get_settings().ai_model or DEFAULT_GEMINI_MODEL) if args.live else "scripted"
    # One log line per API call would bury the summary; warnings (e.g. an AI failure) still show
    logger = logging.getLogger("speakquest")
    level = logger.level
    logger.setLevel(logging.WARNING)
    try:
        runs = measure(mode, args.delay)
    finally:
        logger.setLevel(level)
    report = summarise(runs, args.input_price, args.output_price, mode, model)
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")

    session = report["session"]
    for player in report["players"]:
        print(
            f"{player['name']}: {player['messages']} messages, {player['ai_requests']} AI requests, "
            f"{player['input_tokens']} in / {player['output_tokens']} out tokens, ending {player['ending']}"
            + (f", problems: {player['problems']}" if player["problems"] else ""),
            file=sys.stderr,
        )
    print(
        f"Session: {session['ai_requests']} requests ({session['requests_per_message']:.2f} per message), "
        f"{session['input_tokens']} in / {session['output_tokens']} out tokens, "
        f"${session['cost_usd']:.4f} (${session['cost_usd_per_message']:.5f} per message)"
        + ("" if report["exact_tokens"] else " — tokens estimated"),
        file=sys.stderr,
    )
    return 0 if all(not p["problems"] for p in report["players"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
