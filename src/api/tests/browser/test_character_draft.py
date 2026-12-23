"""The character form keeps what the player filled in: on the way to the level test and back, after a
reload and an ended session. It goes when the character is created or the player logs out."""

import re

import pytest
from playwright.sync_api import Page, expect

from tests.browser.game import GameApi, log_in

pytestmark = pytest.mark.browser

EMAIL = "player@example.com"
KEPT = "Object.keys(localStorage).filter((key) => key.startsWith('speakquest.draft.'))"


@pytest.fixture
def on_form(page: Page, game_api) -> Page:
    game_api.register()
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/character\.html$"))
    return page


def fill_form(page: Page) -> None:
    page.get_by_label("Character name").fill("Deniz")
    page.locator('label[for="avatar-3"]').click()
    page.get_by_label("Your English level").select_option("A1")
    page.get_by_label("What do you want to get better at?").select_option("work")
    page.get_by_label("Explanations in:").select_option("en")


def expect_form(page: Page, level: str = "A1") -> None:
    expect(page.get_by_label("Character name")).to_have_value("Deniz")
    expect(page.locator("#avatar-3")).to_be_checked()
    expect(page.get_by_label("Your English level")).to_have_value(level)
    expect(page.get_by_label("What do you want to get better at?")).to_have_value("work")
    expect(page.get_by_label("Explanations in:")).to_have_value("en")


def take_level_test(page: Page) -> str:
    """Goes through the test with the first option everywhere; returns the suggested level."""
    page.get_by_role("link", name="Not sure? Take a 3-minute level test").click()
    questions = page.locator("fieldset.sq-placement-question")
    expect(questions.first).to_be_visible()
    for index in range(questions.count()):
        questions.nth(index).get_by_role("radio").first.check()
    page.get_by_role("button", name="See my level").click()
    expect(page.locator("#result-title")).to_be_visible()
    return page.locator("#result-title").inner_text()


def test_the_form_comes_back_from_the_level_test_with_the_suggested_level(on_form: Page, console):
    page = on_form
    fill_form(page)
    # Something else than any suggestion could leave behind by chance
    page.get_by_label("Your English level").select_option("B1")

    level = take_level_test(page)
    page.get_by_role("link", name=f"Use {level}").click()

    expect(page.get_by_text(f"{level} was suggested by your level test.")).to_be_visible()
    assert level != "B1"
    expect_form(page, level)

    # A level chosen after the suggestion is not overwritten by a reload
    page.get_by_label("Your English level").select_option("B1")
    page.reload()
    expect_form(page, "B1")

    page.get_by_role("button", name="Move to London").click()
    expect(page.get_by_text("Level 1 · B1")).to_be_visible()
    assert page.evaluate(KEPT) == []
    assert console.errors == []


def test_leaving_the_level_test_keeps_the_form(on_form: Page, console):
    page = on_form
    fill_form(page)
    page.get_by_role("link", name="Not sure? Take a 3-minute level test").click()

    page.get_by_role("link", name="← Back to your character").click()

    expect_form(page)
    assert console.errors == []


def test_a_refused_form_is_still_kept(on_form: Page, console):
    page = on_form
    fill_form(page)
    page.route("**/api/player/profile", lambda route: route.fulfill(status=503, json={"detail": "Not now."}))
    page.get_by_role("button", name="Move to London").click()
    expect(page.get_by_text("Not now.").first).to_be_visible()
    page.unroute("**/api/player/profile")

    page.reload()

    expect_form(page)


def test_logging_out_forgets_the_form(on_form: Page, console):
    page = on_form
    fill_form(page)
    assert len(page.evaluate(KEPT)) == 1

    page.get_by_role("button", name="Log out").click()

    expect(page).to_have_url(re.compile(r"/$"))
    assert page.evaluate(KEPT) == []
    assert console.errors == []


def test_another_player_gets_an_empty_form(on_form: Page, console, live_server):
    page = on_form
    fill_form(page)
    other = GameApi(live_server, "other@example.com")
    other.register()
    other.http.close()
    # The first player's session ends without a log out, so their draft stays behind
    page.evaluate("localStorage.removeItem('speakquest.session')")

    log_in(page, "other@example.com")

    expect(page).to_have_url(re.compile(r"/pages/character\.html$"))
    # The form is empty at first in any case: look after the page has put a draft back
    page.wait_for_load_state("networkidle")
    expect(page.get_by_label("Character name")).to_have_value("")
    expect(page.locator("#avatar-1")).to_be_checked()
    assert console.errors == []


def test_a_damaged_draft_leaves_the_form_as_it_is(on_form: Page, console):
    page = on_form
    fill_form(page)
    page.evaluate(
        f"""() => localStorage.setItem({KEPT}[0], JSON.stringify({{
            character_name: "x".repeat(50), avatar: "9", english_level: "C2", learning_goal: 7 }}))"""
    )

    page.reload()

    expect(page.get_by_label("Character name")).to_have_value("x" * 30)
    expect(page.locator("#avatar-1")).to_be_checked()
    expect(page.get_by_label("Your English level")).to_have_value("B1")
    expect(page.get_by_label("What do you want to get better at?")).to_have_value("everyday")
    assert console.errors == []


def test_a_character_created_elsewhere_removes_the_draft(on_form: Page, console, game_api):
    page = on_form
    fill_form(page)
    character = {"character_name": "Ece", "avatar": 1, "english_level": "A2", "learning_goal": "everyday"}
    game_api.call("PUT", "/player/profile", json=character)

    page.reload()

    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    assert page.evaluate(KEPT) == []
    assert console.errors == []
