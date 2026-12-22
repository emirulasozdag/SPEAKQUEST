"""Browser smoke tests for the account actions on the profile page (#106): changing the password
(#71), downloading the player's data (#135), resetting the game progress and deleting the account (#33).

The GameApi's token plays "another device": after a password change it must stop working, after
a reset or a delete the API must agree with what the page says.
"""

import json
import re

import httpx
import pytest
from playwright.sync_api import Page, expect

from tests.browser.game import FIRST_MESSAGE, FIRST_REPLY, PASSWORD, SECOND_MESSAGE, SECOND_REPLY, log_in

pytestmark = pytest.mark.browser

EMAIL = "player@example.com"
NEW_PASSWORD = "an-even-longer-secret"


def open_profile(page: Page) -> None:
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    page.get_by_role("link", name="Profile").click()
    expect(page.get_by_text(EMAIL)).to_be_visible()


def api_login(game_api, password: str) -> httpx.Response:
    return game_api.http.post("/auth/login", json={"email": EMAIL, "password": password})


def test_changing_the_password_logs_out_other_devices(page: Page, console, game_api):
    game_api.register_with_character()
    open_profile(page)

    page.get_by_role("button", name="Change password").click()
    dialog = page.locator("#password-form")
    # A wrong current password is refused and the dialog stays open
    dialog.get_by_label("Current password").fill("not-my-password")
    dialog.get_by_label("New password", exact=True).fill(NEW_PASSWORD)
    dialog.get_by_label("Repeat the new password").fill(NEW_PASSWORD)
    dialog.get_by_role("button", name="Change password").click()
    expect(dialog.get_by_text("Your current password is incorrect.")).to_be_visible()

    dialog.get_by_label("Current password").fill(PASSWORD)
    dialog.get_by_role("button", name="Change password").click()

    expect(page.get_by_text("Your password was changed. You were logged out on every other device.")).to_be_visible()
    # This page keeps working with its new session; the other device's token does not
    page.reload()
    expect(page.get_by_text(EMAIL)).to_be_visible()
    assert game_api.http.get("/auth/me", headers=game_api.headers).status_code == 401
    assert api_login(game_api, PASSWORD).status_code == 401
    assert api_login(game_api, NEW_PASSWORD).status_code == 200
    assert console.errors == []


def test_resetting_the_progress_starts_the_game_again(page: Page, console, game_api, use_ai):
    use_ai(FIRST_REPLY, SECOND_REPLY)
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    game_api.say(FIRST_MESSAGE)
    game_api.say(SECOND_MESSAGE)
    game_api.decide("meet_your_neighbor", "help_alex_move", "help")
    game_api.complete("meet_your_neighbor")
    open_profile(page)

    page.get_by_role("button", name="Reset game progress").click()
    dialog = page.locator("#reset-form")
    # The checkbox is required
    dialog.get_by_role("button", name="Reset my progress").click()
    expect(dialog.get_by_label("I want to start the game again from the beginning.")).not_to_be_checked()
    expect(page.locator("#reset-dialog")).to_be_visible()

    dialog.get_by_label("I want to start the game again from the beginning.").check()
    dialog.get_by_role("button", name="Reset my progress").click()
    expect(page.get_by_text("Your game progress was reset.")).to_be_visible()

    # The character stays, the progress is gone
    page.get_by_role("link", name="Dashboard").click()
    expect(page.get_by_role("heading", name="Welcome to London, Deniz!")).to_be_visible()
    expect(page.get_by_text("0 / 50 XP to level 2")).to_be_visible()
    expect(page.get_by_text("No quests completed yet.")).to_be_visible()
    progress = game_api.call("GET", "/player/progress").json()
    assert progress["xp"] == 0 and progress["completed_quests"] == 0
    assert console.errors == []


def test_deleting_the_account_removes_it_for_good(page: Page, console, game_api):
    game_api.register_with_character()
    open_profile(page)

    page.get_by_role("button", name="Delete account").click()
    dialog = page.locator("#delete-account-form")
    dialog.get_by_label("Current password").fill("not-my-password")
    dialog.get_by_label("I understand that my account and all of my data will be deleted for good.").check()
    dialog.get_by_role("button", name="Delete my account").click()
    # A wrong password deletes nothing
    expect(dialog.get_by_text("Incorrect password.")).to_be_visible()
    assert api_login(game_api, PASSWORD).status_code == 200

    dialog.get_by_label("Current password").fill(PASSWORD)
    dialog.get_by_role("button", name="Delete my account").click()

    expect(page).to_have_url(re.compile(r"/$"))
    expect(page.get_by_role("link", name="Log in")).to_be_visible()
    assert api_login(game_api, PASSWORD).status_code == 401
    # Logging in on the page fails the same way
    log_in(page, EMAIL)
    expect(page.get_by_text("Incorrect email or password.")).to_be_visible()
    assert console.errors == []


def test_download_my_data_saves_the_players_file(page: Page, console, game_api):
    game_api.register_with_character(name="Deniz")
    open_profile(page)

    with page.expect_download() as download_info:
        page.get_by_role("button", name="Download my data").click()
    download = download_info.value

    assert re.fullmatch(r"speakquest-my-data-\d{4}-\d{2}-\d{2}\.json", download.suggested_filename)
    data = json.loads(open(download.path(), encoding="utf-8").read())
    assert data["account"]["email"] == EMAIL
    assert data["character"]["character_name"] == "Deniz"
    expect(page.get_by_text(f"Your data was downloaded as {download.suggested_filename}.")).to_be_visible()
    expect(page.get_by_role("button", name="Download my data").first).to_be_enabled()
    assert console.errors == []


def test_the_delete_dialog_offers_a_copy_first(page: Page, console, game_api):
    game_api.register_with_character()
    open_profile(page)

    page.get_by_role("button", name="Delete account").click()
    dialog = page.locator("#delete-account-form")
    with page.expect_download() as download_info:
        dialog.get_by_role("button", name="Download my data").click()

    assert download_info.value.suggested_filename.endswith(".json")
    expect(dialog.get_by_text("Your data was downloaded as")).to_be_visible()
    # Downloading deletes nothing: the account is still there
    assert api_login(game_api, PASSWORD).status_code == 200
    assert console.errors == []
