"""NPCs remember the story (#123): the choice waits for the first goal, the NPC's reaction shows
under its reply, and the dashboard shows how much every NPC trusts the player."""

import re

import pytest
from playwright.sync_api import Page, expect

from tests.browser.game import FIRST_MESSAGE, FIRST_REPLY, all_goals_reply, log_in

pytestmark = pytest.mark.browser

# The player the game_api fixture registers
EMAIL = "player@example.com"


def test_the_choice_waits_for_a_goal_and_the_npc_reacts(page: Page, console, game_api, use_ai):
    game_api.register_with_character()
    quest = game_api.start("meet_your_neighbor")
    use_ai(FIRST_REPLY)
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    page.get_by_role("link", name="Continue quest").click()
    expect(page).to_have_url(re.compile(rf"/pages/dialogue\.html\?quest={quest['id']}$"))

    conversation = page.get_by_role("log")
    expect(page.get_by_label("Your reply")).to_be_enabled()
    # Nothing said yet: no goal met, so the choice is not on the page
    expect(page.locator("#decision-panel")).to_be_hidden()

    reply = page.get_by_label("Your reply")
    reply.fill(FIRST_MESSAGE)
    reply.press("Enter")
    expect(conversation.get_by_text("Nice to meet you, Deniz!")).to_be_visible()

    # The AI's npc_pleased was accepted: Alex's reaction and the trust it added, under the reply
    reaction = conversation.locator(".sq-reaction")
    expect(reaction).to_be_visible()
    expect(reaction).to_have_text("Alex smiles. +2 trust")
    # Two goals are met now, so the choice appears
    expect(page.get_by_role("group", name="Do you offer to help?")).to_be_visible()

    page.reload()
    expect(reaction).to_have_text("Alex smiles. +2 trust")
    assert console.errors == []


def test_the_dashboard_shows_how_much_each_npc_trusts_the_player(page: Page, console, game_api, use_ai):
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    game_api.decide("meet_your_neighbor", "help_alex_move", "help")
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))

    people = page.get_by_role("region", name="People you know")
    expect(people.get_by_role("listitem")).to_have_count(4)
    # Helping Alex gave +15 trust: Alex knows the player now, the others have not met them yet
    alex = people.get_by_role("listitem").filter(has_text="Alex")
    expect(alex).to_contain_text("Getting to know you · trust 15 of 30 to be friends")
    expect(alex.get_by_role("progressbar", name="Alex's trust")).to_have_attribute("aria-valuenow", "15")
    rosa = people.get_by_role("listitem").filter(has_text="Rosa")
    expect(rosa).to_contain_text("Not met yet")
    expect(rosa.get_by_role("progressbar")).to_have_count(0)
    assert console.errors == []


def test_the_dashboard_still_works_when_the_people_cannot_be_loaded(page: Page, console, game_api):
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    page.route("**/api/story/state", lambda route: route.fulfill(status=503, json={"detail": "Not now."}))
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))

    # Only the people panel says it failed; the player can go on with the quest
    people = page.get_by_role("region", name="People you know")
    expect(people.get_by_text("The people you know could not be loaded.")).to_be_visible()
    expect(page.get_by_role("link", name="Continue quest")).to_be_visible()
    assert all("/api/story/state" in error for error in console.errors), console.errors


def test_choices_that_cannot_be_loaded_can_be_tried_again(page: Page, console, game_api):
    game_api.register_with_character()
    quest = game_api.start("meet_your_neighbor")
    failing = {"on": True}

    def decisions(route):
        if failing["on"]:
            route.fulfill(status=503, json={"detail": "Not now."})
        else:
            route.continue_()

    page.route("**/api/story/decisions/*", decisions)
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    page.get_by_role("link", name="Continue quest").click()
    expect(page).to_have_url(re.compile(rf"/pages/dialogue\.html\?quest={quest['id']}$"))

    panel = page.locator("#decision-panel")
    expect(panel.get_by_text("Your choices for this quest could not be loaded.")).to_be_visible()
    failing["on"] = False
    panel.get_by_role("button", name="Try again").click()

    # Loaded now: no goal is met yet, so the choice waits again
    expect(panel).to_be_hidden()
    # The "Try again" button is gone; the keyboard goes back to the reply box
    expect(page.get_by_label("Your reply")).to_be_focused()
    assert all("/api/story/decisions/" in error for error in console.errors), console.errors


def test_with_the_choices_not_loaded_the_quest_cannot_be_completed(page: Page, console, game_api, use_ai):
    """Every goal is met but the choices failed to load: neither "Complete quest" shows, because a
    choice may still be open (GPT review, round 2)."""
    game_api.register_with_character()
    quest = game_api.start("meet_your_neighbor")
    use_ai(all_goals_reply("meet_your_neighbor"))
    page.route("**/api/story/decisions/*", lambda route: route.fulfill(status=503, json={"detail": "Not now."}))
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    page.get_by_role("link", name="Continue quest").click()
    expect(page).to_have_url(re.compile(rf"/pages/dialogue\.html\?quest={quest['id']}$"))

    reply = page.get_by_label("Your reply")
    reply.fill("Hello, nice to meet you.")
    reply.press("Enter")
    expect(page.get_by_text("3 of 3 goals done")).to_be_visible()

    expect(page.locator("#decision-panel").get_by_role("button", name="Try again")).to_be_visible()
    expect(page.get_by_role("button", name="Complete quest")).to_have_count(0)
    expect(page.locator("#complete-box")).to_be_hidden()
    expect(page.locator("#quest-call")).to_be_hidden()
    assert all("/api/story/decisions/" in error for error in console.errors), console.errors


def test_a_slow_try_again_leaves_the_keyboard_where_the_player_went(page: Page, console, game_api, use_ai):
    """The player moves to the reply box while the choices load again: the keyboard stays there, so
    Enter sends the message and never picks a choice (GPT review, round 3)."""
    game_api.register_with_character()
    quest = game_api.start("meet_your_neighbor")
    use_ai(FIRST_REPLY)
    state = {"mode": "fail", "held": []}

    def decisions(route):
        if state["mode"] == "fail":
            route.fulfill(status=503, json={"detail": "Not now."})
        else:
            state["held"].append(route)

    page.route("**/api/story/decisions/*", decisions)
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    page.get_by_role("link", name="Continue quest").click()
    expect(page).to_have_url(re.compile(rf"/pages/dialogue\.html\?quest={quest['id']}$"))
    reply = page.get_by_label("Your reply")
    reply.fill(FIRST_MESSAGE)
    reply.press("Enter")
    expect(page.get_by_text("2 of 3 goals done")).to_be_visible()

    state["mode"] = "hold"
    page.locator("#decision-panel").get_by_role("button", name="Try again").click()
    reply.click()
    reply.fill("I walk to work")
    # Wait until the second request has really arrived and is being held
    for _ in range(50):
        if state["held"]:
            break
        page.wait_for_timeout(100)
    assert state["held"], "the second request is waiting"
    state["held"].pop().continue_()

    expect(page.get_by_role("group", name="Do you offer to help?")).to_be_visible()
    expect(reply).to_be_focused()
    expect(reply).to_have_value("I walk to work")
    assert all("/api/story/decisions/" in error for error in console.errors), console.errors
