"""Reminder for a player who stopped playing (#97): the rule, who speaks, the API and the dashboard."""

from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import update

from app.content.schema import CONTENT_DIR, load_content
from app.content.seed import seed_content
from app.engines.reminder import REMINDER_AFTER_DAYS, build_reminder, day_count_text, days_away
from app.models.dialogue import DialogueMessage
from app.models.quest_progress import QuestProgress

FRONTEND = CONTENT_DIR.parents[2] / "frontend"
TODAY = date(2026, 5, 20)
CHARACTER = {"character_name": "Deniz", "avatar": 1, "english_level": "A2", "learning_goal": "everyday"}


def at(day: date, hour: int = 12, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=timezone.utc)


# ---------- the rule ----------


def test_the_threshold_is_three_days():
    assert REMINDER_AFTER_DAYS == 3


def test_two_days_away_is_no_reminder():
    assert build_reminder(at(TODAY - timedelta(days=2)), TODAY) is None


def test_three_days_away_is_a_reminder():
    reminder = build_reminder(at(TODAY - timedelta(days=3)), TODAY)
    assert reminder is not None
    assert reminder.days_away == 3


def test_a_player_who_never_played_gets_no_reminder():
    assert build_reminder(None, TODAY) is None


def test_days_are_utc_calendar_days_not_24_hour_periods():
    # 23:30 and 00:30 are one hour apart but on different days
    assert days_away(at(date(2026, 5, 19), 23, 30), date(2026, 5, 20)) == 1
    # Almost three full days later, but only two calendar days
    assert days_away(at(date(2026, 5, 17), 0, 5), date(2026, 5, 19)) == 2
    # Just over two days later, yet three calendar days
    assert days_away(at(date(2026, 5, 17), 23, 30), date(2026, 5, 20)) == 3


def test_a_time_zone_is_converted_to_utc_before_the_day_is_taken():
    late_in_istanbul = datetime(2026, 5, 17, 1, 0, tzinfo=timezone(timedelta(hours=3)))  # 22:00 UTC on the 16th
    assert days_away(late_in_istanbul, date(2026, 5, 19)) == 3


def test_a_last_activity_in_the_future_counts_as_zero_days():
    assert days_away(at(TODAY + timedelta(days=1)), TODAY) == 0


# ---------- who speaks ----------


def test_the_waiting_npc_speaks_about_the_waiting_quest():
    reminder = build_reminder(at(TODAY - timedelta(days=4)), TODAY, "Alex", "Meet Your Neighbor")
    assert reminder.message == "Alex hasn't seen you for 4 days. Meet Your Neighbor is waiting for you."
    assert (reminder.npc_name, reminder.quest_title, reminder.days_away) == ("Alex", "Meet Your Neighbor", 4)


def test_without_a_quest_the_message_is_general():
    reminder = build_reminder(at(TODAY - timedelta(days=4)), TODAY)
    assert reminder.message == "You haven't practised for 4 days. A few messages today will keep your English warm."
    assert (reminder.npc_name, reminder.quest_title) == (None, None)


def test_singular_and_plural_days():
    assert day_count_text(1) == "1 day"
    assert day_count_text(3) == "3 days"
    assert day_count_text(0) == "0 days"


# ---------- the API ----------


@pytest.fixture
def headers(client, db_session):
    seed_content(db_session)
    assert client.post("/api/auth/register", json={"email": "away@example.com", "password": "secret-pass"}).status_code == 201
    token = client.post("/api/auth/login", json={"email": "away@example.com", "password": "secret-pass"}).json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}
    assert client.put("/api/player/profile", json=CHARACTER, headers=auth).status_code == 201
    return auth


def start_first_quest(client, headers) -> dict:
    quest = next(q for q in client.get("/api/quests", headers=headers).json() if q["slug"] == "meet_your_neighbor")
    assert client.post(f"/api/quests/{quest['id']}/start", headers=headers).status_code == 201
    return quest


def make_old(db_session, days: int) -> None:
    """Move every dated row of the player's quest and conversation `days` days into the past."""
    then = datetime.now(timezone.utc) - timedelta(days=days)
    db_session.execute(update(QuestProgress).values(started_at=then, completed_at=None))
    db_session.execute(update(DialogueMessage).values(created_at=then))
    db_session.commit()


def reminder_of(client, headers) -> dict | None:
    return client.get("/api/player/progress", headers=headers).json()["reminder"]


def test_progress_needs_a_token(client):
    assert client.get("/api/player/progress").status_code == 401


def test_a_new_player_has_no_reminder(client, headers):
    assert reminder_of(client, headers) is None


def test_recent_activity_has_no_reminder(client, headers):
    start_first_quest(client, headers)
    assert reminder_of(client, headers) is None


def test_an_active_quest_speaks_through_its_npc(client, headers, db_session):
    start_first_quest(client, headers)
    make_old(db_session, 4)
    reminder = reminder_of(client, headers)
    # The title comes from the content files, so the test does not break when a quest is renamed
    title = next(quest.title for quest in load_content().quests if quest.slug == "meet_your_neighbor")
    assert reminder == {
        "days_away": 4,
        "npc_name": "Alex",
        "quest_title": title,
        "message": f"Alex hasn't seen you for 4 days. {title} is waiting for you.",
    }


def test_without_an_active_quest_the_recommended_quest_speaks(client, headers, db_session):
    start_first_quest(client, headers)
    make_old(db_session, 5)
    db_session.execute(update(QuestProgress).values(status="completed", completed_at=datetime.now(timezone.utc) - timedelta(days=5)))
    db_session.commit()
    reminder = reminder_of(client, headers)
    suggestion = next(q for q in client.get("/api/quests", headers=headers).json() if q["recommended"])
    assert reminder["quest_title"] == suggestion["title"]
    assert reminder["npc_name"]
    assert reminder["days_away"] == 5


def test_two_days_away_has_no_reminder(client, headers, db_session):
    start_first_quest(client, headers)
    make_old(db_session, 2)
    assert reminder_of(client, headers) is None


def test_opening_progress_is_not_activity(client, headers, db_session):
    start_first_quest(client, headers)
    make_old(db_session, 4)
    before = client.get("/api/player/progress", headers=headers).json()["last_activity_at"]
    reminder_of(client, headers)
    assert client.get("/api/player/progress", headers=headers).json()["last_activity_at"] == before
    assert reminder_of(client, headers) is not None


# ---------- the dashboard ----------


def read(*parts: str) -> str:
    return FRONTEND.joinpath(*parts).read_text(encoding="utf-8")


def test_the_dashboard_has_a_dismissible_status_alert():
    html = read("pages", "dashboard.html")
    assert 'id="reminder"' in html
    assert 'role="status"' in html.split('id="reminder"')[1].split(">")[0]
    close = html.split('id="reminder-close"')[1].split(">")[0]
    assert "aria-label=" in close
    assert 'id="reminder-continue"' in html


def test_the_reminder_script_guards_storage_and_never_uses_inner_html():
    script = read("js", "components", "reminder.js")
    assert "innerHTML" not in script
    assert "speakquest.reminder.dismissed" in script
    assert "textContent" in script
    # Each of the two localStorage accesses (read, write) is the first thing inside its try block
    assert script.count("localStorage") == script.count("try {\n    ") == 2
    assert "try {\n    return localStorage.getItem" in script
    assert "try {\n    localStorage.setItem" in script
    assert script.count("} catch {") == 2


def test_the_dashboard_script_links_the_reminder_to_the_dialogue_or_the_map():
    script = " ".join(read("js", "pages", "dashboard.js").split())
    # With an active quest the note says "Continue quest", without one "Open the city map" (#122)
    assert (
        "showReminder(reminder, activeQuest ? { href: dialogueUrl(activeQuest.id), label: ACTION.continueQuest }"
        " : { href: MAP_PAGE, label: ACTION.openMap })"
    ) in script
    assert "getProgress" in read("js", "api.js")
