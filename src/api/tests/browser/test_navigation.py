"""Browser tests for getting around without dead ends (#118): the logo, pages for logged-out
players, an ended session, the 404 page, the level test's way back and replaying the story."""

import re

import pytest
from playwright.sync_api import Page, expect

from app.routers import health
from tests.browser.game import PASSWORD, log_in

pytestmark = pytest.mark.browser

EMAIL = "player@example.com"


def menu(page: Page, name: str):
    """A link in the main menu (other links on the page may share words with it)."""
    return page.get_by_role("navigation", name="Main").get_by_role("link", name=name, exact=True)


def logged_in(page: Page, game_api) -> None:
    game_api.register_with_character()
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))


def test_the_logo_keeps_a_logged_in_player_in_the_game(page: Page, console, game_api):
    logged_in(page, game_api)
    menu(page, "City map").click()

    page.get_by_role("link", name="SpeakQuest").click()

    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    expect(menu(page, "City map")).to_be_visible()
    assert console.errors == []


def test_the_logo_opens_the_start_page_for_everyone_else(page: Page, console):
    page.goto("/pages/privacy.html")

    page.get_by_role("link", name="SpeakQuest").click()

    expect(page).to_have_url(re.compile(r"/$"))
    expect(page.get_by_role("heading", name="Your words change the story")).to_be_visible()
    assert console.errors == []


@pytest.mark.parametrize("path", ["/", "/pages/login.html", "/pages/register.html"])
def test_a_logged_in_player_is_not_shown_the_way_in_again(page: Page, console, game_api, path):
    logged_in(page, game_api)

    page.goto(path)

    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    assert console.errors == []


def test_after_the_session_ends_the_player_comes_back_to_the_same_page(page: Page, console, game_api):
    logged_in(page, game_api)
    quest = game_api.start("meet_your_neighbor")
    # The session runs out while the player is away
    page.evaluate(
        """() => {
            const session = JSON.parse(localStorage.getItem("speakquest.session"));
            localStorage.setItem("speakquest.session", JSON.stringify({ ...session, tokenExpiresAt: 0 }));
        }"""
    )

    page.goto(f"/pages/dialogue.html?quest={quest['id']}")

    expect(page).to_have_url(re.compile(r"/pages/login\.html\?next=.+&expired=1$"))
    expect(page.get_by_text("Your session ended. Log in to continue where you left off.")).to_be_visible()
    page.get_by_label("Email").fill(EMAIL)
    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.get_by_role("button", name="Log in").click()
    expect(page).to_have_url(re.compile(rf"/pages/dialogue\.html\?quest={quest['id']}$"))
    expect(page.get_by_role("heading", name="Meet Your Neighbour")).to_be_visible()
    assert console.errors == []


def test_several_refused_requests_still_say_the_session_ended(page: Page, console, game_api):
    logged_in(page, game_api)
    # The dashboard asks for several things at once, and the server refuses every one of them
    page.route("**/api/**", lambda route: route.fulfill(status=401, json={"detail": "Not now."}))

    page.reload()

    expect(page).to_have_url(re.compile(r"/pages/login\.html\?next=.+&expired=1$"))
    expect(page.get_by_text("Your session ended. Log in to continue where you left off.")).to_be_visible()
    assert console.errors == []


def test_a_login_link_cannot_send_the_player_to_another_site(page: Page, console, game_api):
    game_api.register_with_character()

    page.goto("/pages/login.html?next=https://evil.example/")
    page.get_by_label("Email").fill(EMAIL)
    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.get_by_role("button", name="Log in").click()

    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    assert console.errors == []


def test_an_unknown_page_has_the_menu_and_a_way_back(page: Page, game_api):
    logged_in(page, game_api)

    page.goto("/pages/no-such-page.html")

    expect(page.get_by_role("heading", name="This page is not in the notebook")).to_be_visible()
    expect(menu(page, "Quest journal")).to_be_visible()
    page.get_by_role("link", name="Back to the game").click()
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))


def test_the_level_test_from_the_profile_keeps_the_game_menu_and_goes_back(page: Page, console, game_api):
    logged_in(page, game_api)
    menu(page, "Profile").click()

    page.get_by_role("link", name="Not sure? Take a 3-minute level test").click()

    expect(page.get_by_role("heading", name="Find your level")).to_be_visible()
    expect(menu(page, "Profile")).to_have_attribute("aria-current", "page")
    page.get_by_role("link", name="← Back to your profile").click()
    expect(page).to_have_url(re.compile(r"/pages/profile\.html$"))
    assert console.errors == []


def test_pages_without_a_menu_item_mark_the_one_they_belong_to(page: Page, console, game_api):
    logged_in(page, game_api)
    quest = game_api.start("meet_your_neighbor")

    page.goto(f"/pages/dialogue.html?quest={quest['id']}")
    expect(menu(page, "City map")).to_have_attribute("aria-current", "page")

    page.goto("/pages/report.html")
    expect(menu(page, "Progress")).to_have_attribute("aria-current", "page")
    assert console.errors == []


def test_play_again_opens_the_reset_dialog(page: Page, console, game_api):
    logged_in(page, game_api)

    page.goto("/pages/profile.html#reset")

    expect(page.locator("#reset-dialog")).to_be_visible()
    expect(page.get_by_role("button", name="Reset my progress")).to_be_visible()
    assert console.errors == []


def test_skip_to_content_moves_past_the_menu(page: Page, console, game_api):
    logged_in(page, game_api)
    skip = page.get_by_role("link", name="Skip to content")
    expect(skip).to_be_attached()
    # Start from the top of the page, wherever the login left the focus
    page.evaluate("document.activeElement?.blur()")

    page.keyboard.press("Tab")
    expect(skip).to_be_focused()
    page.keyboard.press("Enter")

    expect(page.locator("main")).to_be_focused()
    assert console.errors == []


def test_the_menu_says_when_the_database_needs_an_update(page: Page, console, monkeypatch):
    monkeypatch.setattr(health, "schema_status", lambda: "outdated")

    page.goto("/")

    status = page.locator("[data-api-status]").first
    expect(status).to_have_text("Server online, database update needed")
    expect(status).to_be_visible()
    assert console.errors == []
