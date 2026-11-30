"""Browser checks for the teaching parts of the London notebook on the dialogue page: the red
pencil on the player's own words, writing the corrected sentence again, hints and word cards."""

import re

import pytest
from playwright.sync_api import Page, expect

from tests.browser.game import FIRST_MESSAGE, FIRST_REPLY, log_in

pytestmark = pytest.mark.browser

EMAIL = "player@example.com"


@pytest.fixture
def in_conversation(page: Page, game_api):
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    page.get_by_role("link", name="Open conversation").click()
    expect(page.get_by_role("heading", name="Meet Your Neighbour")).to_be_visible()
    return page


def test_the_red_pencil_writes_the_correction_above_the_mistake(in_conversation: Page, console, use_ai):
    page = in_conversation
    use_ai(FIRST_REPLY)
    reply = page.get_by_label("Your reply")
    reply.fill(FIRST_MESSAGE)
    reply.press("Enter")

    line = page.locator(".sq-bubble-player").last
    mark = line.locator(".sq-pencil")
    expect(mark).to_have_count(1)
    expect(mark).to_contain_text("my name are Deniz")
    # Closed: the mistake is only underlined, its correction is not shown yet
    expect(line.locator(".sq-pencil-fix")).to_have_css("opacity", "0")

    page.get_by_role("log").get_by_role("button", name="1 correction").click()
    expect(line).to_have_class(re.compile(r"\bis-revealed\b"))
    expect(line.locator(".sq-pencil-fix")).to_have_css("opacity", "1")
    expect(line.locator(".sq-pencil-fix")).to_have_text("my name is Deniz")

    # The two goals this message met are ticked in
    expect(page.locator(".sq-goal.is-new")).to_have_count(2)

    page.get_by_role("button", name="Write it correctly").click()
    expect(reply).to_have_value("Hi Alex, my name is Deniz. I am from Izmir.")
    expect(reply).to_be_focused()
    assert console.errors == []


def test_a_hint_names_the_next_goal_and_starts_a_sentence(in_conversation: Page, console):
    page = in_conversation
    hint = page.get_by_role("button", name="Stuck? Get a hint")
    expect(hint).to_have_attribute("aria-expanded", "false")

    hint.click()

    expect(page.get_by_text("Next goal: Greet Alex.")).to_be_visible()
    starters = page.get_by_role("group", name="Start your sentence with:")
    starters.get_by_role("button", name="Every morning I …").click()
    expect(page.get_by_label("Your reply")).to_have_value("Every morning I ")
    page.get_by_role("button", name="Hide the hint").click()
    expect(page.get_by_text("Next goal: Greet Alex.")).to_be_hidden()
    assert console.errors == []


def test_a_word_card_turns_to_show_its_meaning(in_conversation: Page, console):
    page = in_conversation
    card = page.locator("#culture-panel").get_by_role("button", name=re.compile(r"^flat"))
    expect(card).to_have_attribute("aria-expanded", "false")
    expect(card.get_by_text("British English for an apartment", exact=False)).to_be_hidden()

    card.click()

    expect(card).to_have_attribute("aria-expanded", "true")
    expect(card.get_by_text("British English for an apartment", exact=False)).to_be_visible()
    # The phrase stays on the back, so word and meaning are seen together
    expect(card.get_by_text("flat", exact=True)).to_be_visible()
    assert console.errors == []
