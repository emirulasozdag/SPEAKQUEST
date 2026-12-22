"""The weekly goal (#141): the pure week rules, the profile field and what GET /player/badges says."""

from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core import days as core_days
from app.core.days import TIME_ZONE_HEADER
from app.engines.badges import week_of
from app.models.player import WEEKLY_GOALS, PlayerProfile
from app.models.user import User
from tests.test_badges import add_messages, at, player  # noqa: F401  (player is a fixture)
from tests.test_free_chat import GREEDY_REPLY, headers, met_alex, say, seeded, start, use_ai  # noqa: F401  (fixtures)
from tests.test_player_profile import PROFILE_URL, VALID_PROFILE, login_headers

BADGES_URL = "/api/player/badges"
MONDAY = date(2026, 12, 14)
WEDNESDAY = date(2026, 12, 16)
SUNDAY = date(2026, 12, 20)


def on(*offsets: int) -> list[date]:
    """Days counted from MONDAY: 0 is Monday, 6 is Sunday, -1 is the Sunday before."""
    return [MONDAY + timedelta(days=offset) for offset in offsets]


# --- the week ------------------------------------------------------------------------------------


@pytest.mark.parametrize("today", [MONDAY, WEDNESDAY, SUNDAY], ids=["monday", "wednesday", "sunday"])
def test_a_week_runs_from_monday_to_sunday(today):
    week = week_of([], today, 3)

    assert [day.day for day in week.days] == on(0, 1, 2, 3, 4, 5, 6)
    assert [day.day for day in week.days if day.is_today] == [today]


def test_monday_starts_a_new_week():
    practised = on(4, 5, 6)

    assert week_of(practised, SUNDAY, 3).reached
    after = week_of(practised, SUNDAY + timedelta(days=1), 3)
    assert (after.practised_days, after.days_to_go, after.reached, after.reachable) == (0, 3, False, True)


def test_a_week_can_cross_the_new_year():
    week = week_of([date(2026, 12, 31), date(2027, 1, 1)], date(2027, 1, 2), 2)

    assert (week.days[0].day, week.days[-1].day) == (date(2026, 12, 28), date(2027, 1, 3))
    assert week.reached


@pytest.mark.parametrize(
    ("practised", "today", "goal", "expected"),
    [
        # expected: (practised_days, days_to_go, reached, reachable)
        ([], WEDNESDAY, 3, (0, 3, False, True)),
        (on(0), WEDNESDAY, 3, (1, 2, False, True)),
        # Other weeks never count
        (on(-1, -2, 7, 8), WEDNESDAY, 2, (0, 2, False, True)),
        # A day counts once, however many messages it has
        (on(1, 1, 1), WEDNESDAY, 2, (1, 1, False, True)),
        (on(0, 2), WEDNESDAY, 2, (2, 0, True, True)),
        # More than the goal is fine and never goes below zero
        (on(0, 1, 2), WEDNESDAY, 2, (3, 0, True, True)),
        # Wednesday to Sunday are five open days: just enough; from Thursday there are four
        ([], WEDNESDAY, 5, (0, 5, False, True)),
        ([], date(2026, 12, 17), 5, (0, 5, False, False)),
        # Sunday is still open until the player has practised on it
        (on(0), SUNDAY, 2, (1, 1, False, True)),
        (on(6), SUNDAY, 2, (1, 1, False, False)),
        (on(0, 6), SUNDAY, 2, (2, 0, True, True)),
    ],
)
def test_week_of(practised, today, goal, expected):
    week = week_of(practised, today, goal)

    assert (week.practised_days, week.days_to_go, week.reached, week.reachable) == expected


# --- the profile field -----------------------------------------------------------------------------


def set_goal(client, headers, goal):  # noqa: F811
    return client.put(PROFILE_URL, json={**VALID_PROFILE, "weekly_goal": goal}, headers=headers)


def test_a_new_character_has_no_goal(client):
    headers = login_headers(client, "new@example.com")

    created = client.put(PROFILE_URL, json=VALID_PROFILE, headers=headers)

    assert created.status_code == 201
    assert created.json()["weekly_goal"] is None
    assert client.get(BADGES_URL, headers=headers).json()["weekly_goal"] is None


@pytest.mark.parametrize("goal", WEEKLY_GOALS)
def test_a_goal_is_saved_and_kept_by_a_request_without_the_field(client, goal):
    headers = login_headers(client, "new@example.com")

    assert set_goal(client, headers, goal).json()["weekly_goal"] == goal
    without = client.put(PROFILE_URL, json={**VALID_PROFILE, "character_name": "Ada"}, headers=headers)

    assert without.json()["weekly_goal"] == goal
    assert client.get(PROFILE_URL, headers=headers).json()["weekly_goal"] == goal


def test_null_removes_the_goal(client):
    headers = login_headers(client, "new@example.com")
    set_goal(client, headers, 3)

    response = set_goal(client, headers, None)

    assert response.status_code == 200
    assert response.json()["weekly_goal"] is None
    assert client.get(BADGES_URL, headers=headers).json()["weekly_goal"] is None


@pytest.mark.parametrize("value", [0, 1, 4, 7, -2, "3", "", True, 2.5, [3]])
def test_any_other_goal_is_rejected_and_nothing_changes(client, value):
    headers = login_headers(client, "new@example.com")
    set_goal(client, headers, 3)

    assert set_goal(client, headers, value).status_code == 422
    assert client.get(PROFILE_URL, headers=headers).json()["weekly_goal"] == 3


def test_the_database_refuses_another_goal(db_session):
    user = User(email="x@example.com", password_hash="x")
    db_session.add(user)
    db_session.flush()
    db_session.add(
        PlayerProfile(
            user_id=user.id, character_name="X", avatar=1, english_level="A2", learning_goal="work", weekly_goal=4
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()


# --- what the dashboard gets -----------------------------------------------------------------------


@pytest.fixture
def now(monkeypatch):
    """now(moment): the server's clock stands still at that moment."""

    def freeze(moment: datetime) -> None:
        class Frozen(datetime):
            @classmethod
            def now(cls, tz=None):
                return moment.astimezone(tz)

        monkeypatch.setattr(core_days, "datetime", Frozen)

    return freeze


def test_the_week_comes_from_the_messages(client, player, db_session, now):  # noqa: F811
    headers, user_id = player
    now(at(WEDNESDAY))
    set_goal(client, headers, 3)
    add_messages(db_session, user_id, at(MONDAY - timedelta(days=1)), at(MONDAY), at(MONDAY, 20), at(WEDNESDAY, 9))

    week = client.get(BADGES_URL, headers=headers).json()["weekly_goal"]

    assert {key: week[key] for key in week if key != "days"} == {
        "goal": 3, "practised_days": 2, "days_to_go": 1, "reached": False, "reachable": True,
    }
    assert week["days"][0] == {"day": "2026-12-14", "practised": True, "is_today": False}
    assert [day["practised"] for day in week["days"]] == [True, False, True, False, False, False, False]
    assert [day["is_today"] for day in week["days"]].index(True) == 2


def test_the_week_uses_the_players_time_zone(client, player, db_session, now):  # noqa: F811
    """Sunday 22:30 UTC is already Monday in Istanbul, so the message belongs to the new week there."""
    headers, user_id = player
    moment = datetime(2026, 12, 20, 22, 30, tzinfo=timezone.utc)
    now(moment + timedelta(minutes=5))
    set_goal(client, headers, 2)
    add_messages(db_session, user_id, at(MONDAY), moment)

    utc = client.get(BADGES_URL, headers=headers).json()["weekly_goal"]
    istanbul = client.get(BADGES_URL, headers={**headers, TIME_ZONE_HEADER: "Europe/Istanbul"}).json()["weekly_goal"]

    assert (utc["days"][0]["day"], utc["practised_days"], utc["reached"]) == ("2026-12-14", 2, True)
    assert (istanbul["days"][0]["day"], istanbul["practised_days"], istanbul["reached"]) == ("2026-12-21", 1, False)


def test_a_goal_changes_no_streak_badge_or_xp(client, player, db_session, now):  # noqa: F811
    headers, user_id = player
    now(at(WEDNESDAY))
    add_messages(db_session, user_id, *[at(day) for day in on(0, 1, 2)])
    before = client.get(BADGES_URL, headers=headers).json()
    xp = client.get(PROFILE_URL, headers=headers).json()["xp"]

    set_goal(client, headers, 2)

    after = client.get(BADGES_URL, headers=headers).json()
    assert after["weekly_goal"]["reached"] is True
    assert {**after, "weekly_goal": None} == before
    assert client.get(PROFILE_URL, headers=headers).json()["xp"] == xp


def test_free_chat_messages_do_not_count(client, headers, met_alex):  # noqa: F811
    """The same practice day as the streak: a chat (#139) is not one."""
    set_goal(client, headers, 2)
    chat = start(client, headers).json()
    use_ai(GREEDY_REPLY)
    assert say(client, headers, chat["id"], "Hello, I am Deniz.").json()["status"] == "ok"

    assert client.get(BADGES_URL, headers=headers).json()["weekly_goal"]["practised_days"] == 0


def test_a_reset_keeps_the_goal_and_empties_the_week(client, player, db_session, now):  # noqa: F811
    headers, user_id = player
    now(at(WEDNESDAY))
    set_goal(client, headers, 2)
    add_messages(db_session, user_id, at(MONDAY), at(WEDNESDAY))
    assert client.get(BADGES_URL, headers=headers).json()["weekly_goal"]["reached"] is True

    assert client.post("/api/player/reset", headers=headers).json()["weekly_goal"] == 2

    assert client.get(BADGES_URL, headers=headers).json()["weekly_goal"]["practised_days"] == 0


def test_the_download_has_the_goal(client, player, db_session):  # noqa: F811
    headers, user_id = player
    set_goal(client, headers, 5)

    assert client.get("/api/player/export", headers=headers).json()["character"]["weekly_goal"] == 5
    assert db_session.scalar(select(PlayerProfile.weekly_goal).where(PlayerProfile.user_id == user_id)) == 5
