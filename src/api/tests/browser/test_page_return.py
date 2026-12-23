"""Coming back to a page: with the browser's Back button, after a reload, or after the quest went on in
another tab. Safari often brings a page back from memory exactly as it was left; the browser of the
tests does not, so the event Safari sends is made by hand."""

import re

import pytest
from playwright.sync_api import Page, Route, expect

from tests.ai_fakes import reply_json
from tests.browser.game import FIRST_MESSAGE, FIRST_REPLY, all_goals_reply, log_in

pytestmark = pytest.mark.browser

EMAIL = "player@example.com"
FROM_MEMORY = 'window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true }))'


def on_dashboard(page: Page, game_api) -> None:
    game_api.register_with_character()
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    # Until its last request is answered: an answer that comes after the logout sends the page to the login by itself
    expect(page.locator("#dashboard-content")).to_be_visible()
    expect(page.locator("#dashboard-loading")).to_be_hidden()


def mark(page: Page) -> None:
    """A mark that a reload wipes away."""
    page.evaluate("window.oldPage = true")


def is_old(page: Page) -> bool:
    return page.evaluate("window.oldPage === true")


def test_a_page_left_while_starting_a_quest_works_again(page: Page, console, game_api):
    on_dashboard(page, game_api)
    page.route("**/api/quests/*/start", lambda route: None)
    page.get_by_role("button", name="Start quest").first.click()
    expect(page.get_by_role("button", name="Starting…")).to_be_disabled()

    page.evaluate(FROM_MEMORY)

    expect(page.get_by_role("button", name="Start quest").first).to_be_enabled()
    assert console.errors == []


def test_after_logging_out_the_old_page_is_not_shown_again(page: Page, console, game_api):
    on_dashboard(page, game_api)
    page.evaluate("localStorage.removeItem('speakquest.session')")

    page.evaluate(FROM_MEMORY)

    expect(page).to_have_url(re.compile(r"/pages/login\.html"))
    assert console.errors == []


def test_a_half_filled_form_is_kept(page: Page, console):
    page.goto("/pages/register.html")
    page.get_by_label("Email").fill("new@example.com")
    mark(page)

    page.evaluate(FROM_MEMORY)

    page.wait_for_timeout(500)
    assert is_old(page)
    expect(page.get_by_label("Email")).to_have_value("new@example.com")
    assert console.errors == []


def test_unsent_text_does_not_keep_the_page_of_another_player(page: Page, console, game_api):
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    log_in(page, EMAIL)
    page.get_by_role("link", name="Continue quest").click()
    page.get_by_label("Your reply").fill("My secret plan")
    page.evaluate("localStorage.removeItem('speakquest.session')")

    page.evaluate(FROM_MEMORY)

    expect(page).to_have_url(re.compile(r"/pages/login\.html"))
    assert console.errors == []


def test_a_normal_page_load_is_not_repeated(page: Page, console):
    page.goto("/pages/login.html")
    mark(page)

    page.evaluate('window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: false }))')

    page.wait_for_timeout(500)
    assert is_old(page)
    assert console.errors == []


def test_a_reloaded_conversation_shows_its_last_line(page: Page, console, game_api, use_ai):
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    use_ai(*[reply_json(npc_reply=f"Answer {number}.", detected_errors=[]) for number in range(8)])
    for number in range(8):
        game_api.say(f"This is my message number {number}.")
    log_in(page, EMAIL)
    page.set_viewport_size({"width": 390, "height": 800})
    page.get_by_role("link", name="Continue quest").click()

    expect(page.get_by_text("Answer 7.")).to_be_in_viewport()
    assert console.errors == []


def start_talking_and_finish_elsewhere(page: Page, game_api, use_ai) -> None:
    """The first quest is open on the page, and then finished in another tab."""
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    log_in(page, EMAIL)
    page.get_by_role("link", name="Continue quest").click()
    expect(page.get_by_role("heading", name="Meet Your Neighbour")).to_be_visible()
    use_ai(all_goals_reply("meet_your_neighbor"))
    game_api.say("Hello! I am Deniz.")
    game_api.decide("meet_your_neighbor", "help_alex_move", "help")
    game_api.complete("meet_your_neighbor")


def test_a_quest_finished_in_another_tab_is_closed_for_writing(page: Page, console, game_api, use_ai):
    start_talking_and_finish_elsewhere(page, game_api, use_ai)

    page.get_by_label("Your reply").fill(FIRST_MESSAGE)
    page.get_by_label("Your reply").press("Enter")

    expect(page.locator("#dialogue-alert")).to_be_visible()
    expect(page.get_by_label("Your reply")).to_be_disabled()
    expect(page.locator("#send-button")).to_have_text("Send")
    expect(page.locator("#send-button")).to_be_disabled()
    assert console.errors == []


def test_a_message_that_reached_another_quest_opens_that_quest(page: Page, console, game_api, use_ai):
    start_talking_and_finish_elsewhere(page, game_api, use_ai)
    game_api.start("the_flat_viewing")
    use_ai(reply_json(npc_reply="It has two rooms.", detected_errors=[], objectives_met=["ask_details"]))

    page.get_by_label("Your reply").fill("How many rooms does it have?")
    page.get_by_label("Your reply").press("Enter")

    expect(page.get_by_role("heading", name="The Flat Viewing")).to_be_visible()
    expect(page.get_by_role("log")).to_contain_text("How many rooms does it have?")
    expect(page.get_by_role("log")).to_contain_text("It has two rooms.")
    expect(page.get_by_label("Your reply")).to_have_value("")
    assert console.errors == []


def test_the_next_quest_can_be_tried_again(page: Page, console, game_api, use_ai):
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    use_ai(FIRST_REPLY, all_goals_reply("meet_your_neighbor"))
    game_api.say(FIRST_MESSAGE)
    game_api.say("I walk to work every day.")
    game_api.decide("meet_your_neighbor", "help_alex_move", "help")
    log_in(page, EMAIL)
    page.get_by_role("link", name="Continue quest").click()
    page.locator("#complete-box").get_by_role("button", name="Complete quest").click()
    window = page.get_by_role("dialog", name="Nicely done!")
    next_quest = window.get_by_role("button", name=re.compile(r"^Next quest: "))
    tries: list[Route] = []

    def fail_once(route: Route) -> None:
        tries.append(route)
        if len(tries) == 1:
            route.abort()
        else:
            route.continue_()

    page.route("**/api/quests/*/start", fail_once)
    next_quest.click()

    expect(window.get_by_role("alert")).to_have_text("The quest could not be started. Please try again.")
    expect(next_quest).to_be_enabled()
    next_quest.click()
    expect(page).to_have_url(re.compile(r"/pages/dialogue\.html\?quest=\d+$"))
    expect(window).to_be_hidden()
    # The browser itself reports the request that was cut off, nothing else
    assert [error for error in console.errors if "Failed to load resource" not in error] == []
