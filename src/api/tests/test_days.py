"""The player's day (#131): one definition for the streak, the reminder and the progress chart."""

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select, update

from app.core import days
from app.core.days import TIME_ZONE_HEADER, local_day, parse_time_zone
from app.engines.badges import streak_of
from app.engines.categories import SkillCategory
from app.engines.learning import Observation, score_timeline
from app.engines.reminder import build_reminder
from app.models.dialogue import DialogueMessage, MessageRole
from app.models.learning import SkillObservation
from app.models.quest_progress import QuestProgress
from tests.test_dialogue_message import headers, interview, seeded  # noqa: F401

ISTANBUL = ZoneInfo("Europe/Istanbul")
LONDON = ZoneInfo("Europe/London")


def utc(day: int, hour: int, minute: int = 0, month: int = 12) -> datetime:
    return datetime(2026, month, day, hour, minute, tzinfo=timezone.utc)


# --- the helper ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("moment", "day"),
    [
        # Istanbul is UTC+3: its midnight is 21:00 UTC
        (utc(7, 20, 59), date(2026, 12, 7)),
        (utc(7, 21, 0), date(2026, 12, 8)),
        # The issue's example: Tuesday 01:00 in Istanbul is still Monday in UTC
        (utc(7, 22, 0), date(2026, 12, 8)),
        # SQLite gives back the stored UTC time without a zone
        (datetime(2026, 12, 7, 21, 0), date(2026, 12, 8)),
    ],
    ids=["before-midnight", "midnight", "01:00", "naive-utc"],
)
def test_the_day_changes_at_the_players_midnight(moment, day):
    assert local_day(moment, ISTANBUL) == day


@pytest.mark.parametrize(
    ("moment", "day"),
    [
        # London, 29 March 2026: clocks go forward, midnight is 00:00 UTC before and 23:00 UTC after
        (utc(28, 23, 30, month=3), date(2026, 3, 28)),
        (utc(29, 23, 30, month=3), date(2026, 3, 30)),
        # 25 October 2026: clocks go back
        (utc(24, 23, 30, month=10), date(2026, 10, 25)),
        (utc(25, 23, 30, month=10), date(2026, 10, 25)),
    ],
    ids=["before-spring", "after-spring", "before-autumn", "after-autumn"],
)
def test_daylight_saving_moves_the_boundary(moment, day):
    assert local_day(moment, LONDON) == day


@pytest.mark.parametrize(
    "name", [None, "", "Mars/Olympus", "istanbul", "../../etc/passwd", "/etc/localtime", "Europe", "x" * 500, "+03:00"]
)
def test_an_unknown_or_missing_time_zone_is_utc(name):
    assert parse_time_zone(name) is timezone.utc


def test_a_known_time_zone_is_used():
    assert parse_time_zone("Europe/Istanbul") == ISTANBUL


def test_an_older_name_some_browsers_still_send_is_known():
    """The slim Docker image lacks these without the tzdata package."""
    assert parse_time_zone("Asia/Calcutta") == ZoneInfo("Asia/Calcutta")


# --- the three rules agree -----------------------------------------------------------------------


def test_streak_reminder_and_chart_count_the_same_days():
    # 23:00 and 01:00 in Istanbul: two days there, one day in UTC
    moments = [utc(1, 20, 0), utc(1, 22, 0)]
    observations = [Observation(SkillCategory.PAST_SIMPLE, True, 1, moment) for moment in moments]
    today = date(2026, 12, 5)

    assert streak_of((local_day(m, ISTANBUL) for m in moments), date(2026, 12, 2)).current == 2
    assert [p.day for p in score_timeline(observations, zone=ISTANBUL)] == [date(2026, 12, 1), date(2026, 12, 2)]
    assert build_reminder(moments[-1], today, zone=ISTANBUL).days_away == 3

    assert [p.day for p in score_timeline(observations)] == [date(2026, 12, 1)]
    assert build_reminder(moments[-1], today).days_away == 4


# --- through the API -----------------------------------------------------------------------------


@pytest.fixture
def played_around_midnight(client, headers, interview, db_session, monkeypatch):  # noqa: F811
    """Two messages, at 23:00 and 01:00 Istanbul time (the same UTC day), and "now" five days on."""
    progress_id = db_session.scalar(select(QuestProgress.id).where(QuestProgress.quest_template_id == interview.id))
    user_id = db_session.scalar(select(QuestProgress.user_id))
    then = [utc(1, 20, 0), utc(1, 22, 0)]
    db_session.execute(update(QuestProgress).values(started_at=then[0], completed_at=then[0]))
    db_session.execute(update(DialogueMessage).values(created_at=then[0]))
    for moment in then:
        message = DialogueMessage(
            quest_progress_id=progress_id, role=MessageRole.PLAYER, text="Hi!", created_at=moment
        )
        db_session.add(message)
        db_session.flush()
        db_session.add(
            SkillObservation(
                user_id=user_id, message_id=message.id, category="past_simple", result="correct", created_at=moment
            )
        )
    db_session.commit()

    class Now(datetime):
        @classmethod
        def now(cls, tz=None):
            return utc(5, 12).astimezone(tz)

    monkeypatch.setattr(days, "datetime", Now)
    return headers


def answers(client, headers, zone: str | None) -> tuple[int, int, list[str]]:  # noqa: F811
    sent = {**headers, TIME_ZONE_HEADER: zone} if zone else headers
    badges = client.get("/api/player/badges", headers=sent).json()
    progress = client.get("/api/player/progress", headers=sent).json()
    timeline = client.get("/api/learning/timeline", headers=sent).json()
    return (
        badges["streak"]["longest"],
        progress["reminder"]["days_away"],
        [point["day"] for point in timeline["points"]],
    )


def test_the_api_counts_in_the_players_time_zone(client, played_around_midnight):
    assert answers(client, played_around_midnight, "Europe/Istanbul") == (2, 3, ["2026-12-01", "2026-12-02"])


@pytest.mark.parametrize("zone", [None, "Not/AZone"], ids=["missing", "invalid"])
def test_the_api_falls_back_to_utc(client, played_around_midnight, zone):
    assert answers(client, played_around_midnight, zone) == (1, 4, ["2026-12-01"])


@pytest.mark.parametrize("zone", [timezone(timedelta(hours=14)), timezone(timedelta(hours=-12))])
def test_one_zone_for_every_message_cannot_stretch_a_short_session_into_a_long_streak(zone):
    """The risk the PR accepts: moving the zone can split one sitting into two days, not into more."""
    sitting = [utc(1, 9) + timedelta(minutes=i) for i in range(0, 600, 30)]

    assert len({local_day(moment, zone) for moment in sitting}) <= 2
