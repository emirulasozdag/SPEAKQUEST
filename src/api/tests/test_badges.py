"""Badges and the daily streak (#93): the pure rules, the catalog, the service and the API."""

import json
from datetime import date, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from app.content.reading import reading_bank
from app.content.schema import CONTENT_DIR, load_badges, load_content
from app.content.seed import seed_content
from app.core.days import local_day
from app.engines.badges import CriterionType, PlayerStats, Streak, is_earned, progress_towards, streak_of
from app.main import app
from app.models.badge import PlayerBadge
from app.models.content import Npc
from app.models.dialogue import DialogueMessage, MessageRole
from app.models.learning import LanguageError
from app.models.quest_progress import QuestProgress
from app.models.story import NpcRelationship, StoryState
from app.models.user import User
from app.services import badges as badge_service
from app.services.ai.client import AiError, get_ai_client
from tests.ai_fakes import FakeAiClient, reply_json
from tests.test_player_profile import VALID_PROFILE, login_headers
from tests.test_quest_complete import quest_by_slug
from tests.test_quests import complete_in_db

EMAIL = "badges@example.com"
TODAY = date(2026, 11, 30)
FRONTEND = CONTENT_DIR.parents[2] / "frontend"
CLEAN_REPLY = reply_json(detected_errors=[], suggested_story_action="continue")


def days_ago(*offsets: int) -> list[date]:
    return [TODAY - timedelta(days=offset) for offset in offsets]


# --- streak rules -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("days", "expected"),
    [
        ([], Streak(current=0, longest=0, practised_today=False)),
        (days_ago(0), Streak(current=1, longest=1, practised_today=True)),
        # Practised yesterday but not yet today: the streak is still alive until the day is over
        (days_ago(1, 2), Streak(current=2, longest=2, practised_today=False)),
        (days_ago(0, 1, 2), Streak(current=3, longest=3, practised_today=True)),
        # A whole day without practice breaks the streak
        (days_ago(2, 3, 4), Streak(current=0, longest=3, practised_today=False)),
        # The longest run is remembered after a break
        (days_ago(0, 1, 5, 6, 7, 8), Streak(current=2, longest=4, practised_today=True)),
        # Many messages on one day count as one day
        (days_ago(0, 0, 0, 1), Streak(current=2, longest=2, practised_today=True)),
    ],
    ids=["nothing", "today", "yesterday", "three-days", "broken", "longest-kept", "same-day"],
)
def test_streak_of(days, expected):
    assert streak_of(days, TODAY) == expected


def test_a_streak_badge_counts_the_longest_run_so_it_is_never_taken_back():
    stats = PlayerStats(streak=Streak(current=0, longest=7, practised_today=False))

    assert is_earned(stats, CriterionType.STREAK_DAYS, 7)
    assert progress_towards(stats, CriterionType.STREAK_DAYS, 3) == 3  # capped at the target


@pytest.mark.parametrize(
    ("criterion", "stats", "value"),
    [
        (CriterionType.MESSAGES_SENT, PlayerStats(messages_sent=12), 12),
        (CriterionType.CLEAN_MESSAGES, PlayerStats(clean_messages=4), 4),
        (CriterionType.QUESTS_COMPLETED, PlayerStats(quests_completed=2), 2),
        (CriterionType.NPC_TRUST, PlayerStats(best_npc_trust=35), 35),
        (CriterionType.ENDING_REACHED, PlayerStats(ending_reached=True), 1),
        (CriterionType.ENDING_REACHED, PlayerStats(), 0),
        (CriterionType.TEXTS_UNDERSTOOD, PlayerStats(texts_understood=3), 3),
    ],
)
def test_every_criterion_reads_its_own_number(criterion, stats, value):
    assert stats.value(criterion) == value


# --- catalog -----------------------------------------------------------------------------------


def test_the_catalog_loads_and_uses_every_criterion():
    badges = load_badges()

    assert len(badges) == 10
    assert {badge.criterion.type for badge in badges} == set(CriterionType)
    assert badges[0].slug == "first_words"  # the first badge a new player can earn


def test_every_badge_can_be_earned_in_this_story():
    content = load_content()
    trust_needed_by_endings = max(
        needed for ending in content.endings for needed in ending.conditions.min_trust.values()
    )
    for badge in load_badges():
        threshold = badge.criterion.threshold
        if badge.criterion.type == CriterionType.QUESTS_COMPLETED:
            assert threshold <= len(content.quests), badge.slug
        if badge.criterion.type == CriterionType.NPC_TRUST:
            # The endings already need this much trust, so it is reachable (test_content_files)
            assert threshold <= trust_needed_by_endings, badge.slug
        if badge.criterion.type == CriterionType.TEXTS_UNDERSTOOD:
            # Enough texts at every level, so nobody has to read above their own
            assert threshold <= min(len(texts) for texts in reading_bank().levels.values()), badge.slug


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda badges: badges.append(dict(badges[0])), "duplicate badge"),
        (lambda badges: badges[0]["criterion"].update(threshold=0), "greater than or equal to 1"),
        (lambda badges: badges[0]["criterion"].update(type="logins"), "criterion.type"),
        (lambda badges: badges[-1]["criterion"].update(threshold=2), "needs threshold 1"),
        (lambda badges: badges[5]["criterion"].update(threshold=101), "trust never goes above"),
        (lambda badges: badges[0].update(points=10), "points"),
        (lambda badges: badges[0].update(slug="First Words"), "slug"),
    ],
    ids=["duplicate", "zero-threshold", "unknown-type", "ending-threshold", "trust-over-100", "unknown-field", "bad-slug"],
)
def test_a_broken_catalog_is_rejected(tmp_path, change, message):
    badges = json.loads((CONTENT_DIR / "badges.json").read_text(encoding="utf-8"))
    change(badges)
    (tmp_path / "badges.json").write_text(json.dumps(badges), encoding="utf-8")

    with pytest.raises((ValidationError, ValueError), match=message):
        load_badges(tmp_path)


# --- service -----------------------------------------------------------------------------------


@pytest.fixture
def player(client, db_session):
    seed_content(db_session)
    headers = login_headers(client, EMAIL)
    assert client.put("/api/player/profile", json=VALID_PROFILE, headers=headers).status_code == 201
    user = db_session.scalar(select(User).where(User.email == EMAIL))
    return headers, user.id


def add_messages(db_session, user_id: int, *moments: datetime, mistakes: int = 0, understood: bool = True) -> None:
    """Store player messages at the given times in a finished first quest."""
    progress = db_session.scalar(select(QuestProgress).where(QuestProgress.user_id == user_id))
    if progress is None:
        complete_in_db(db_session, EMAIL, "meet_your_neighbor")
        progress = db_session.scalar(select(QuestProgress).where(QuestProgress.user_id == user_id))
    for moment in moments:
        message = DialogueMessage(
            quest_progress_id=progress.id, role=MessageRole.PLAYER, text="Hi!", communication_success=understood,
            created_at=moment,
        )
        db_session.add(message)
        db_session.flush()
        for _ in range(mistakes):
            db_session.add(
                LanguageError(
                    user_id=user_id, message_id=message.id, category="past_simple",
                    original="I go", corrected="I went", explanation="Geçmiş zaman.",
                )
            )
    db_session.commit()


def at(day: date, hour: int = 12) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=timezone.utc)


def test_player_stats_count_only_this_players_messages(player, db_session):
    _, user_id = player
    add_messages(db_session, user_id, at(TODAY), at(TODAY, 18), at(TODAY - timedelta(days=1)))
    add_messages(db_session, user_id, at(TODAY), mistakes=1)
    add_messages(db_session, user_id, at(TODAY), understood=False)

    stats = badge_service.player_stats(db_session, user_id, TODAY)

    assert stats.messages_sent == 5
    assert stats.clean_messages == 3  # one had a mistake, one was not understood
    assert stats.quests_completed == 1
    assert stats.streak == Streak(current=2, longest=2, practised_today=True)
    assert stats.ending_reached is False


@pytest.mark.parametrize(
    ("moment", "day"),
    [
        # 01:30 in Istanbul on the 30th is still the 29th in UTC
        (datetime(2026, 11, 30, 1, 30, tzinfo=timezone(timedelta(hours=3))), date(2026, 11, 29)),
        (datetime(2026, 11, 30, 3, 0, tzinfo=timezone(timedelta(hours=3))), date(2026, 11, 30)),
        # SQLite gives back naive datetimes; the database writes created_at in UTC
        (datetime(2026, 11, 29, 23, 59), date(2026, 11, 29)),
    ],
    ids=["istanbul-night", "istanbul-morning", "naive-utc"],
)
def test_without_a_time_zone_a_practice_day_is_a_utc_day(moment, day):
    assert local_day(moment) == day


def test_trust_and_the_ending_are_read_from_the_story(player, db_session):
    _, user_id = player
    for slug, trust in (("alex", 12), ("mia", 31)):
        npc = db_session.scalar(select(Npc).where(Npc.slug == slug))
        db_session.add(NpcRelationship(user_id=user_id, npc_id=npc.id, trust=trust))
    db_session.scalar(select(StoryState).where(StoryState.user_id == user_id)).ending = "home_at_last"
    db_session.commit()

    stats = badge_service.player_stats(db_session, user_id, TODAY)

    assert stats.best_npc_trust == 31
    assert stats.ending_reached is True


def test_badges_are_stored_once_and_reported_only_when_new(player, db_session):
    _, user_id = player
    add_messages(db_session, user_id, at(TODAY))

    first = badge_service.award_new_badges(db_session, user_id, TODAY)
    again = badge_service.award_new_badges(db_session, user_id, TODAY)

    assert [badge.slug for badge in first] == ["first_words", "settling_in"]
    assert again == ()
    assert db_session.scalar(select(func.count()).select_from(PlayerBadge)) == 2


def test_two_requests_that_earn_the_same_badge_store_it_once(player, db_session):
    _, user_id = player

    assert badge_service._insert_once(db_session, user_id, "first_words") is True
    assert badge_service._insert_once(db_session, user_id, "first_words") is False
    db_session.commit()
    assert db_session.scalar(select(func.count()).select_from(PlayerBadge)) == 1


def test_a_badge_error_never_breaks_the_request(player, db_session, monkeypatch, caplog):
    _, user_id = player

    def broken(*_args, **_kwargs):
        raise OperationalError("INSERT", {}, Exception("database is locked"))

    monkeypatch.setattr(badge_service, "award_new_badges", broken)

    assert badge_service.award_after(db_session, user_id) == ()
    assert "badges could not be awarded" in caplog.text


# --- API ---------------------------------------------------------------------------------------


def use_ai(*replies) -> FakeAiClient:
    fake = FakeAiClient(*replies)
    app.dependency_overrides[get_ai_client] = lambda: fake
    return fake


def test_the_badge_page_needs_a_token(client):
    assert client.get("/api/player/badges").status_code == 401


def test_a_new_player_sees_every_badge_locked_with_its_progress(client, player):
    headers, _ = player

    body = client.get("/api/player/badges", headers=headers).json()

    assert body["streak"] == {"current": 0, "longest": 0, "practised_today": False}
    assert body["earned_count"] == 0
    assert len(body["badges"]) == 10
    first = body["badges"][0]
    assert first == {
        "slug": "first_words",
        "title": "First Words",
        "description": "Send your first message to someone in the city.",
        "icon": "💬",
        "criterion": "messages_sent",
        "earned": False,
        "earned_at": None,
        "progress": 0,
        "target": 1,
    }


def test_the_first_message_earns_a_badge_and_the_reply_says_so(client, player, db_session):
    headers, _ = player
    quest = quest_by_slug(db_session, "meet_your_neighbor")
    assert client.post(f"/api/quests/{quest.id}/start", headers=headers).status_code == 201
    use_ai(CLEAN_REPLY, CLEAN_REPLY)

    first = client.post("/api/dialogue/message", json={"message": "Hi, I'm Sam."}, headers=headers).json()
    second = client.post("/api/dialogue/message", json={"message": "I'm from Izmir."}, headers=headers).json()

    assert [badge["slug"] for badge in first["badges_earned"]] == ["first_words"]
    assert first["badges_earned"][0]["title"] == "First Words"
    assert second["badges_earned"] == []
    page = client.get("/api/player/badges", headers=headers).json()
    assert page["earned_count"] == 1
    assert page["streak"]["current"] == 1 and page["streak"]["practised_today"] is True
    clean = next(badge for badge in page["badges"] if badge["slug"] == "clean_sheet")
    assert (clean["progress"], clean["target"], clean["earned"]) == (2, 10, False)


def test_an_unavailable_ai_earns_nothing(client, player, db_session):
    headers, _ = player
    quest = quest_by_slug(db_session, "meet_your_neighbor")
    client.post(f"/api/quests/{quest.id}/start", headers=headers)
    use_ai(AiError("down"), AiError("down"))

    body = client.post("/api/dialogue/message", json={"message": "Hello"}, headers=headers).json()

    assert body["status"] == "ai_unavailable"
    assert body["badges_earned"] == []
    assert db_session.scalar(select(func.count()).select_from(PlayerBadge)) == 0


def test_completing_a_quest_earns_its_badge(client, player, db_session):
    headers, user_id = player
    complete_in_db(db_session, EMAIL, "meet_your_neighbor")
    interview = quest_by_slug(db_session, "the_job_interview")
    assert client.post(f"/api/quests/{interview.id}/start", headers=headers).status_code == 201
    progress = db_session.scalar(
        select(QuestProgress).where(QuestProgress.user_id == user_id, QuestProgress.quest_template_id == interview.id)
    )
    progress.objectives_met = [objective["id"] for objective in interview.objectives]
    db_session.commit()

    done = client.post(f"/api/quests/{interview.id}/complete", headers=headers).json()

    assert [badge["slug"] for badge in done["badges_earned"]] == ["settling_in"]


def test_the_badge_page_catches_up_on_badges_earned_before_it_existed(client, player, db_session):
    headers, user_id = player
    add_messages(db_session, user_id, *(at(day) for day in days_ago(0, 1, 2)))

    body = client.get("/api/player/badges", headers=headers).json()

    earned = {badge["slug"] for badge in body["badges"] if badge["earned"]}
    assert {"first_words", "settling_in"} <= earned
    assert all(badge["earned_at"] for badge in body["badges"] if badge["earned"])


def test_resetting_the_game_and_deleting_the_account_remove_the_badges(client, player, db_session):
    headers, user_id = player
    add_messages(db_session, user_id, at(TODAY))
    badge_service.award_new_badges(db_session, user_id, TODAY)
    assert db_session.scalar(select(func.count()).select_from(PlayerBadge)) == 2

    assert client.post("/api/player/reset", headers=headers).status_code == 200
    assert db_session.scalar(select(func.count()).select_from(PlayerBadge)) == 0

    add_messages(db_session, user_id, at(TODAY))
    badge_service.award_new_badges(db_session, user_id, TODAY)
    password = "secret-pass"  # login_headers registers every test user with this password
    response = client.request("DELETE", "/api/auth/me", json={"password": password}, headers=headers)
    assert response.status_code == 204
    assert db_session.scalar(select(func.count()).select_from(PlayerBadge)) == 0


# --- frontend ----------------------------------------------------------------------------------


def test_the_dashboard_shows_the_streak_and_the_badges():
    html = (FRONTEND / "pages" / "dashboard.html").read_text(encoding="utf-8")
    script = (FRONTEND / "js" / "pages" / "dashboard.js").read_text(encoding="utf-8")
    component = (FRONTEND / "js" / "components" / "badges.js").read_text(encoding="utf-8")

    assert 'aria-labelledby="badges-title"' in html and ">Badges</h2>" in html
    assert 'id="badge-list"' in html and 'id="streak"' in html
    assert "getBadges()" in script and "showBadges(" in script
    # Badge text comes from the API, so it is written with textContent, never as HTML
    assert "innerHTML" not in component
    assert 'icon.setAttribute("aria-hidden", "true")' in component


def test_the_dialogue_page_announces_new_badges():
    script = (FRONTEND / "js" / "pages" / "dialogue.js").read_text(encoding="utf-8")

    assert "announceBadges(turn.badges_earned)" in script
    assert "announceBadges(done.badges_earned)" in script
