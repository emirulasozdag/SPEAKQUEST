"""Browser smoke tests for the review deck, My words and the rule cards (#121).

Like test_game_flow.py: the real frontend against the real API, only the AI is faked, and every
test ends with no JavaScript error, no unexpected console error and no 5xx answer. The player
plays Meet Your Neighbour first: its one mistake ("my name are Deniz") becomes their only card.
"""

import re

import pytest
from playwright.sync_api import Page, expect

from tests.browser.game import FIRST_MESSAGE, FIRST_REPLY
from tests.browser.test_player_pages import logged_in, play_first_quest

pytestmark = pytest.mark.browser


def open_review_from_the_dashboard(page: Page) -> None:
    panel = page.locator("#review-panel")
    expect(panel.get_by_text("1 card today")).to_be_visible()
    panel.get_by_role("link", name="Start today's review").click()
    expect(page).to_have_url(re.compile(r"/pages/review\.html$"))
    expect(page.get_by_text("Card 1 of 1 · new")).to_be_visible()


def test_a_wrong_answer_shows_the_correction_and_the_rule(page: Page, console, game_api, use_ai):
    play_first_quest(game_api, use_ai)
    logged_in(page)
    open_review_from_the_dashboard(page)

    # The player's own sentence, with the mistake marked
    expect(page.locator("#review-card-sentence")).to_have_text(FIRST_MESSAGE)
    expect(page.locator("#review-card-sentence mark")).to_have_text("my name are Deniz")
    # An empty answer is refused on the page
    page.get_by_role("button", name="Check").click()
    expect(page.get_by_text("Write your answer first.")).to_be_visible()

    page.get_by_label("Write “my name are Deniz” correctly").fill("my name are Deniz")
    page.get_by_role("button", name="Check").click()

    result = page.locator("#review-result")
    expect(result.get_by_text("✗ Not quite. Here is the correction:")).to_be_visible()
    expect(result.locator(".sq-right")).to_have_text("my name is Deniz")
    expect(result.get_by_text("The whole sentence: Hi Alex, my name is Deniz. I am from Izmir.")).to_be_visible()
    expect(result.get_by_text("It comes back tomorrow.")).to_be_visible()

    result.get_by_role("button", name="See the rule: Present Simple").click()
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_role("heading", name="Habits, facts and he/she/it + -s")).to_be_visible()
    expect(dialog.locator(".sq-fix-item")).to_have_count(2)
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()

    page.get_by_role("button", name="Finish").click()
    expect(page.get_by_text("You have done every card for today. Well done!")).to_be_visible()
    expect(page.get_by_text("No cards today")).to_be_visible()
    assert console.errors == []


def test_a_right_answer_waits_longer_and_the_dashboard_counts_it(page: Page, console, game_api, use_ai):
    play_first_quest(game_api, use_ai)
    logged_in(page)
    open_review_from_the_dashboard(page)

    # Capital letters and the full stop do not matter
    page.get_by_label("Write “my name are Deniz” correctly").fill("My name is Deniz.")
    page.keyboard.press("Enter")

    expect(page.get_by_text("✓ Right!")).to_be_visible()
    expect(page.get_by_text("It comes back tomorrow.")).to_be_visible()
    expect(page.get_by_text("1 waiting for a later day")).to_be_visible()

    page.goto("/pages/dashboard.html")
    panel = page.locator("#review-panel")
    expect(panel.get_by_text("No cards today")).to_be_visible()
    expect(panel.get_by_role("link", name="Open the review")).to_be_visible()
    assert console.errors == []


def test_a_new_player_has_no_cards_yet(page: Page, console, game_api):
    game_api.register_with_character()
    logged_in(page)

    expect(page.locator("#review-panel").get_by_text("No cards today")).to_be_visible()
    page.goto("/pages/review.html")
    expect(page.get_by_text(re.compile(r"^No cards yet\."))).to_be_visible()
    # The page belongs to Progress in the menu
    expect(page.get_by_role("link", name="Progress", exact=True)).to_have_attribute("aria-current", "page")
    assert console.errors == []


def test_my_words_collect_the_london_notes_of_the_quests_played(page: Page, console, game_api, use_ai):
    play_first_quest(game_api, use_ai)
    logged_in(page)
    page.goto("/pages/journal.html")

    words_tab = page.get_by_role("tab", name="My words")
    expect(page.get_by_role("tab", name="Quests")).to_have_attribute("aria-selected", "true")
    words_tab.click()

    expect(words_tab).to_have_attribute("aria-selected", "true")
    expect(page).to_have_url(re.compile(r"/pages/journal\.html#words$"))
    panel = page.get_by_role("tabpanel", name="My words")
    expect(panel.get_by_role("heading", name="Meet Your Neighbour")).to_be_visible()
    card = panel.locator(".sq-word-card").first
    card.click()
    expect(card).to_have_attribute("aria-expanded", "true")
    expect(page.locator("#journal-content")).to_be_hidden()

    # The arrow keys move between the tabs, and the address opens the tab directly
    words_tab.press("ArrowLeft")
    expect(page.get_by_role("tab", name="Quests")).to_be_focused()
    expect(page.locator("#journal-content")).to_be_visible()
    # From another page: a jump to the same page's #words would not load it again
    page.goto("/pages/dashboard.html")
    page.goto("/pages/journal.html#words")
    expect(page.get_by_role("tabpanel", name="My words").get_by_role("heading", name="Meet Your Neighbour")).to_be_visible()
    assert console.errors == []


def test_the_rule_card_opens_from_practise_next_and_from_a_correction(page: Page, console, game_api, use_ai):
    use_ai(FIRST_REPLY)
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    game_api.say(FIRST_MESSAGE)
    logged_in(page)

    page.goto("/pages/progress.html")
    target = page.locator("#target-panel")
    expect(target.get_by_text("Practise next")).to_be_visible()
    target.get_by_role("button", name=re.compile(r"^See the rule: ")).click()
    dialog = page.get_by_role("dialog")
    expect(dialog.locator(".sq-fix-item")).to_have_count(2)
    dialog.get_by_role("button", name="Close the rule").click()
    expect(dialog).to_be_hidden()

    page.get_by_role("link", name="Dashboard").click()
    page.get_by_role("link", name="Continue quest").click()
    expect(page).to_have_url(re.compile(r"/pages/dialogue\.html"))
    # The first correction of a conversation starts open
    page.get_by_role("button", name="See the rule: Present Simple").click()
    expect(page.get_by_role("dialog").get_by_role("heading", name="Habits, facts and he/she/it + -s")).to_be_visible()
    assert console.errors == []
