"""Browser tests for the dashboard reminder (#97, #104).

The reminder box has Bootstrap's d-flex class, whose display: flex !important used to win over the
`hidden` attribute: every player saw an empty reminder and the close button did nothing (#104).
These tests look at what is on screen, not at the attribute.
"""

import re
from datetime import datetime, timedelta, timezone

import pytest
from playwright.sync_api import Page, expect
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models.dialogue import DialogueMessage
from app.models.quest_progress import QuestProgress
from tests.browser.game import log_in

pytestmark = pytest.mark.browser

EMAIL = "player@example.com"


def reminder(page: Page):
    return page.locator("#reminder")


def open_dashboard(page: Page) -> None:
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    # The reminder is filled in after the progress request; wait for the page to settle on it
    expect(page.get_by_role("heading", name="Streak and badges")).to_be_visible()
    page.wait_for_load_state("networkidle")


def away_for(engine, days: int) -> None:
    """Moves the player's activity (starting a quest, and the NPC's opening line that comes with it)
    the given number of days back."""
    then = datetime.now(timezone.utc) - timedelta(days=days)
    with Session(engine) as db:
        db.execute(update(QuestProgress).values(started_at=then))
        db.execute(update(DialogueMessage).values(created_at=then))
        db.commit()


def test_a_new_player_sees_no_reminder(page: Page, console, game_api):
    game_api.register_with_character()

    open_dashboard(page)

    expect(reminder(page)).to_be_hidden()
    expect(page.get_by_role("button", name="Dismiss reminder")).to_be_hidden()
    assert console.errors == []


def test_a_player_who_played_today_sees_no_reminder(page: Page, console, game_api):
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")

    open_dashboard(page)

    expect(reminder(page)).to_be_hidden()
    assert console.errors == []


def test_a_player_away_for_days_sees_the_reminder_and_can_close_it(page: Page, console, game_api, browser_database):
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    away_for(browser_database, days=4)

    open_dashboard(page)

    expect(reminder(page)).to_be_visible()
    expect(reminder(page)).to_contain_text("Alex hasn't seen you for 4 days. Meet Your Neighbour is waiting for you.")
    expect(reminder(page).get_by_role("link", name="Continue quest")).to_have_attribute(
        "href", re.compile(r"/pages/dialogue\.html\?quest=\d+$")
    )

    page.get_by_role("button", name="Dismiss reminder").click()
    expect(reminder(page)).to_be_hidden()

    # Closed for today: it stays closed when the dashboard is opened again
    page.reload()
    expect(page.get_by_role("heading", name="Streak and badges")).to_be_visible()
    page.wait_for_load_state("networkidle")
    expect(reminder(page)).to_be_hidden()
    assert console.errors == []


@pytest.mark.browser_context_args(timezone_id="Pacific/Kiritimati")
def test_the_browser_sends_its_time_zone_and_dismisses_for_its_own_day(page: Page, console, game_api, browser_database):
    """#131. Kiritimati is UTC+14, so its day differs from the UTC day for most of the day."""
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    away_for(browser_database, days=4)

    with page.expect_request("**/api/player/progress") as sent:
        open_dashboard(page)
    assert sent.value.headers["x-time-zone"] == "Pacific/Kiritimati"
    page.get_by_role("button", name="Dismiss reminder").click()

    stored = page.evaluate("localStorage.getItem('speakquest.reminder.dismissed')")
    assert stored == (datetime.now(timezone.utc) + timedelta(hours=14)).date().isoformat()
    assert console.errors == []
