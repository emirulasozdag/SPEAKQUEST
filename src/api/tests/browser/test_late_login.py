"""A login that is still on its way while somebody logs in or out in another tab (#177).

Every tab shares one session. Whoever is playing by then must not be pushed out, a player who left
must not come back, and nobody may end up in somebody else's game.
"""

import re

import pytest
from playwright.sync_api import Page, expect

from tests.browser.game import PASSWORD, log_in
from tests.browser.test_player_pages import EMAIL
from tests.browser.test_practice import hold, other_player, wait_for

pytestmark = pytest.mark.browser

ME = re.compile(r"/api/auth/me$")
NEW_EMAIL = "new@example.com"
DASHBOARD = re.compile(r"/pages/dashboard\.html$")
FINISHED = {"slug": "finished", "label": "Finished", "character_name": "Cat", "description": "The whole story."}


def session_in(page: Page) -> str | None:
    return page.evaluate("localStorage.getItem('speakquest.session')")


def email_in(page: Page) -> str:
    return page.evaluate("JSON.parse(localStorage.getItem('speakquest.session')).email")


def tab_playing_as(page: Page, console, email: str) -> Page:
    tab = page.context.new_page()
    console.watch(tab)
    log_in(tab, email)
    expect(tab).to_have_url(DASHBOARD)
    return tab


def press_log_in(page: Page) -> None:
    page.goto("/pages/login.html")
    page.get_by_label("Email").fill(EMAIL)
    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.get_by_role("button", name="Log in").click()


def show_demo_player(page: Page) -> None:
    page.route("**/api/demo/accounts", lambda route: route.fulfill(json=[FINISHED]))


# The account is still being made, or it is there and its first login is on its way
@pytest.mark.parametrize("late", ["**/api/auth/register", ME])
def test_a_new_account_does_not_push_out_the_player_of_another_tab(page: Page, console, live_server, late):
    other = other_player(live_server)
    held = hold(page, late)
    page.goto("/pages/register.html")
    page.get_by_label("Email").fill(NEW_EMAIL)
    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.get_by_label("Repeat password").fill(PASSWORD)
    page.get_by_role("button", name="Create account").click()
    wait_for(page, held)
    tab = tab_playing_as(page, console, other.email)
    session = session_in(tab)

    held[0].continue_()

    # Said on this page: the login page would lead on to the other player's game
    expect(page.get_by_text("Your account is ready, but you are not logged in yet:")).to_be_visible()
    expect(page).to_have_url(re.compile(r"/pages/register\.html$"))
    assert session_in(tab) == session
    # Going on as the new player is a choice, and only somebody who knows the password can make it
    page.unroute(late)
    expect(page.get_by_label("Repeat password")).to_be_hidden()
    password = page.get_by_label("Password", exact=True)
    expect(password).to_be_focused()
    expect(password).to_have_value("")
    enter = page.get_by_role("button", name="Log in to my new account")
    password.fill("not the password")
    enter.click()
    expect(page.get_by_text("Incorrect password.")).to_be_visible()
    assert session_in(tab) == session
    expect(password).to_have_value("")
    password.fill(PASSWORD)
    enter.click()
    expect(page).to_have_url(re.compile(r"/pages/character\.html$"))
    assert email_in(page) == NEW_EMAIL
    other.http.close()
    console.errors[:] = [error for error in console.errors if "401" not in error]  # The wrong password
    assert console.errors == []


def test_a_late_login_does_not_replace_a_newer_one(page: Page, console, game_api):
    """The same player logged in, out and in again in the other tab: the last session stays."""
    game_api.register_with_character()
    held = hold(page, ME)
    press_log_in(page)
    wait_for(page, held)
    tab = tab_playing_as(page, console, EMAIL)
    tab.locator('[data-action="logout"]').first.evaluate("(button) => button.click()")
    expect(tab).to_have_url(re.compile(r"^http://[^/]+/$"))
    log_in(tab, EMAIL)
    expect(tab).to_have_url(DASHBOARD)
    session = session_in(tab)

    held[0].continue_()

    expect(page.get_by_text("Somebody has just logged out in another tab.")).to_be_visible()
    assert session_in(tab) == session
    assert console.errors == []


def test_logging_out_is_noted_even_when_the_storage_is_full(page: Page, console, game_api):
    game_api.register_with_character()
    log_in(page, EMAIL)
    expect(page).to_have_url(DASHBOARD)
    page.evaluate(
        """() => {
          for (let size = 1 << 20; size; size >>= 1) {
            try {
              for (let part = 0; ; part++) localStorage.setItem(`full.${size}.${part}`, "x".repeat(size));
            } catch {}
          }
        }"""
    )
    page.locator('[data-action="logout"]').first.evaluate("(button) => button.click()")
    expect(page).to_have_url(re.compile(r"^http://[^/]+/$"))

    assert session_in(page) is None
    assert page.evaluate("localStorage.getItem('speakquest.left')")
    assert console.errors == []


def test_a_late_login_does_not_bring_back_a_player_who_left(page: Page, console, game_api):
    game_api.register_with_character()
    held = hold(page, ME)
    press_log_in(page)
    wait_for(page, held)
    tab = tab_playing_as(page, console, EMAIL)
    tab.locator('[data-action="logout"]').first.evaluate("(button) => button.click()")
    expect(tab).to_have_url(re.compile(r"^http://[^/]+/$"))

    held[0].continue_()

    expect(page.get_by_text("Somebody has just logged out in another tab.")).to_be_visible()
    assert session_in(tab) is None
    page.unroute(ME)
    page.get_by_role("button", name="Log in").click()
    expect(page).to_have_url(DASHBOARD)
    assert console.errors == []


def test_one_login_at_a_time(page: Page, console, game_api):
    """With two of them the slower answer would decide whose game opens."""
    game_api.register_with_character()
    show_demo_player(page)
    held = hold(page, ME)
    page.goto("/pages/login.html")
    demo = page.locator(".sq-demo-player")
    expect(demo).to_be_enabled()
    page.get_by_label("Email").fill(EMAIL)
    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.get_by_role("button", name="Log in").click()
    wait_for(page, held)
    expect(demo).to_be_disabled()

    held[0].fulfill(status=503, json={"detail": "Not now."})

    expect(demo).to_be_enabled()
    expect(page.get_by_role("button", name="Log in")).to_be_enabled()
    assert session_in(page) is None
    console.errors.clear()  # The 503 above


def test_a_late_demo_login_names_the_real_reason(page: Page, console, game_api, live_server):
    other = other_player(live_server)
    game_api.register_with_character()
    token = game_api.headers["Authorization"].removeprefix("Bearer ")
    show_demo_player(page)
    page.route(
        "**/api/demo/login", lambda route: route.fulfill(json={"access_token": token, "expires_in": 3600})
    )
    held = hold(page, ME)
    page.goto("/pages/login.html")
    page.locator(".sq-demo-player").click()
    wait_for(page, held)
    expect(page.get_by_role("button", name="Log in")).to_be_disabled()
    tab = tab_playing_as(page, console, other.email)
    session = session_in(tab)

    held[0].continue_()

    expect(page.get_by_text("Somebody else has just logged in in another tab.")).to_be_visible()
    # Nothing is wrong with the demo players
    expect(page.get_by_text("Seed the demo players again")).to_have_count(0)
    assert session_in(tab) == session
    other.http.close()
    assert console.errors == []
