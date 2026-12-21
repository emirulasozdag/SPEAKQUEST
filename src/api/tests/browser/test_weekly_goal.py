"""Browser tests for the weekly goal (#141): chosen on the profile, shown on the dashboard.

The server's "today" is fixed to a Wednesday. With the real date the days left in the week, and so
the text on the page, would depend on the weekday the tests run on.
"""

import re
from datetime import datetime, timezone

import pytest
from playwright.sync_api import Page, expect
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import days
from app.models.dialogue import DialogueMessage, MessageRole
from app.models.quest_progress import QuestProgress
from tests.browser.game import log_in

pytestmark = [pytest.mark.browser, pytest.mark.browser_context_args(timezone_id="UTC")]

EMAIL = "player@example.com"
MONDAY, TUESDAY, WEDNESDAY, FRIDAY = 14, 15, 16, 18  # December 2026


@pytest.fixture
def today(monkeypatch):
    """today(day): the server's calendar shows that day of December 2026."""

    def fix(day: int) -> None:
        class Frozen(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 12, day, 12, tzinfo=timezone.utc).astimezone(tz)

        monkeypatch.setattr(days, "datetime", Frozen)

    fix(WEDNESDAY)
    return fix


def practise(engine, *practice_days: int) -> None:
    """One message to an NPC on each of those days."""
    with Session(engine) as db:
        progress_id = db.scalar(select(QuestProgress.id))
        for day in practice_days:
            db.add(
                DialogueMessage(
                    quest_progress_id=progress_id, role=MessageRole.PLAYER, text="Hi!", communication_success=True,
                    created_at=datetime(2026, 12, day, 10, tzinfo=timezone.utc),
                )
            )
        db.commit()


def open_dashboard(page: Page) -> None:
    page.goto("/pages/dashboard.html")
    expect(page.get_by_role("heading", name="Streak and badges")).to_be_visible()


def choose_goal(page: Page, label: str) -> None:
    page.goto("/pages/profile.html")
    expect(page.get_by_label("Character name")).to_have_value("Deniz")
    page.get_by_label("Weekly goal").select_option(label=label)
    page.get_by_role("button", name="Save changes").click()
    expect(page.get_by_text("Your character was saved.")).to_be_visible()


@pytest.fixture
def player(page: Page, game_api, today):
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))


def week(page: Page):
    return page.locator("#weekly-goal")


def test_without_a_goal_the_dashboard_has_no_week(page: Page, console, player):
    open_dashboard(page)

    expect(page.locator("#streak")).to_contain_text("day streak")
    expect(week(page)).to_be_hidden()
    page.goto("/pages/profile.html")
    expect(page.get_by_label("Character name")).to_have_value("Deniz")
    expect(page.get_by_label("Weekly goal")).to_have_value("")
    assert console.errors == []


def test_a_chosen_goal_shows_the_week_until_it_is_removed(page: Page, console, player, browser_database):
    practise(browser_database, MONDAY)
    choose_goal(page, "3 days a week")

    open_dashboard(page)
    expect(week(page)).to_contain_text("1 of 3 days this week. 2 days to go.")
    expect(week(page).get_by_role("listitem")).to_have_count(7)
    expect(week(page).get_by_text("Monday: practised")).to_be_attached()
    expect(week(page).get_by_text("Wednesday, today: not yet")).to_be_attached()
    expect(week(page).locator(".is-practised")).to_have_count(1)

    page.goto("/pages/profile.html")
    expect(page.get_by_label("Weekly goal")).to_have_value("3")
    choose_goal(page, "No goal")
    open_dashboard(page)
    expect(page.locator("#streak")).to_contain_text("day streak")
    expect(week(page)).to_be_hidden()
    assert console.errors == []


def test_reaching_the_goal_is_celebrated(page: Page, console, player, browser_database):
    practise(browser_database, MONDAY, WEDNESDAY)
    choose_goal(page, "2 days a week")

    open_dashboard(page)

    expect(week(page).locator(".is-reached")).to_have_text("🎉 You reached your weekly goal: 2 of 2 days!")
    # The streak still counts days in a row, whatever the goal says
    expect(page.locator("#streak")).to_contain_text("1 day streak")
    assert console.errors == []


def test_a_goal_that_no_longer_fits_gets_a_kind_word(page: Page, console, player, today, browser_database):
    practise(browser_database, TUESDAY)
    choose_goal(page, "5 days a week")
    today(FRIDAY)

    open_dashboard(page)

    expect(week(page)).to_contain_text("1 of 5 days this week. Every day counts, and a new week starts on Monday.")
    expect(week(page).locator(".is-reached")).to_have_count(0)
    assert console.errors == []


def test_the_week_fits_on_a_phone(page: Page, console, player, browser_database):
    practise(browser_database, MONDAY, TUESDAY, WEDNESDAY)
    choose_goal(page, "3 days a week")
    page.set_viewport_size({"width": 320, "height": 700})

    open_dashboard(page)

    expect(week(page)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    tops = {round(box["y"]) for box in (item.bounding_box() for item in week(page).get_by_role("listitem").all())}
    assert len(tops) == 1
    assert console.errors == []


def test_character_creation_works_without_the_goal(page: Page, console, game_api):
    game_api.register()
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/character\.html$"))

    expect(page.get_by_label("Weekly goal")).to_have_count(0)
    page.get_by_label("Character name").fill("Deniz")
    page.get_by_role("button", name="Move to London").click()

    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    assert game_api.call("GET", "/player/profile").json()["weekly_goal"] is None
    assert console.errors == []
