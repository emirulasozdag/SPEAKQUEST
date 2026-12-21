"""Browser tests for the full mistake list (#134): See all, the skill filter kept in the address,
Load more, the way back to the conversation, the empty state, the keyboard and a phone."""

import re

import pytest
from playwright.sync_api import Page, expect
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import LanguageError
from tests.browser.game import FIRST_MESSAGE, FIRST_REPLY, log_in

pytestmark = pytest.mark.browser

EMAIL = "player@example.com"
# One real mistake (present simple) plus 24 more: 12 past simple and 12 prepositions. 25 in all, so
# the list needs a second page of 20
EXTRA = 12


@pytest.fixture
def many_mistakes(browser_database, game_api, use_ai):
    """A player with 25 mistakes in three skills: the first one made through the real dialogue flow."""
    use_ai(FIRST_REPLY)
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    game_api.say(FIRST_MESSAGE)
    with Session(browser_database) as db:
        first = db.scalars(select(LanguageError)).one()
        for number in range(1, EXTRA + 1):
            for category, word in (("past_simple", "past"), ("prepositions", "preposition")):
                db.add(
                    LanguageError(
                        user_id=first.user_id,
                        message_id=first.message_id,
                        category=category,
                        original=f"{word} wrong {number}",
                        corrected=f"{word} right {number}",
                        explanation=f"{word} note {number}",
                        explanation_language="en",
                    )
                )
        db.commit()


def open_list(page: Page, query: str = "") -> None:
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    page.goto(f"/pages/errors.html{query}")


def test_see_all_opens_the_skill_and_the_skill_stays_in_the_address(page: Page, console, many_mistakes):
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    page.goto("/pages/progress.html")
    mistakes = page.locator("section", has=page.get_by_role("heading", name="Mistakes you make most"))
    mistakes.get_by_role("link", name="See all Past Simple mistakes").click()

    expect(page).to_have_url(re.compile(r"/pages/errors\.html\?category=past_simple$"))
    expect(page.get_by_label("Skill")).to_have_value("past_simple")
    items = page.locator("#errors-list > li")
    expect(items).to_have_count(EXTRA)
    expect(page.get_by_text(f"Showing {EXTRA} of {EXTRA} mistakes")).to_be_visible()
    # Newest first, with the wrong and the right form, the explanation, the quest and the date
    expect(items.first).to_contain_text(f"past wrong {EXTRA} → past right {EXTRA}")
    expect(items.last).to_contain_text("past wrong 1 → past right 1")
    expect(items.first).to_contain_text("Explanation: past note")
    expect(items.first).to_contain_text("Meet Your Neighbour")
    expect(items.first.locator("time")).to_have_text(re.compile(r"^\d{1,2} \w{3} \d{4}$"))
    expect(page.get_by_role("button", name="Load more")).to_be_hidden()

    page.reload()
    expect(page.get_by_label("Skill")).to_have_value("past_simple")
    expect(items).to_have_count(EXTRA)
    assert console.errors == []


def test_the_filter_changes_the_address_and_load_more_adds_the_next_page(page: Page, console, many_mistakes):
    open_list(page)
    items = page.locator("#errors-list > li")
    expect(items).to_have_count(20)
    expect(page.get_by_text("Showing 20 of 25 mistakes")).to_be_visible()
    # All skills, newest first: the last mistake saved is the prepositions one
    expect(items.first).to_contain_text(f"preposition wrong {EXTRA}")

    page.get_by_role("button", name="Load more").click()
    expect(items).to_have_count(25)
    expect(page.get_by_text("Showing 25 of 25 mistakes")).to_be_visible()
    expect(items.last).to_contain_text("my name are Deniz → my name is Deniz")
    expect(page.get_by_role("button", name="Load more")).to_be_hidden()

    page.get_by_label("Skill").select_option("prepositions")
    expect(page).to_have_url(re.compile(r"\?category=prepositions$"))
    expect(items).to_have_count(EXTRA)
    expect(items.locator(".sq-wrong").first).to_have_text(f"preposition wrong {EXTRA}")

    page.get_by_label("Skill").select_option("")
    expect(page).to_have_url(re.compile(r"/pages/errors\.html$"))
    expect(items).to_have_count(20)
    assert console.errors == []


def test_an_unknown_skill_in_the_address_shows_all_skills(page: Page, console, many_mistakes):
    open_list(page, "?category=nonsense")

    expect(page.get_by_label("Skill")).to_have_value("")
    expect(page.locator("#errors-list > li")).to_have_count(20)
    assert console.errors == []


def test_a_mistake_leads_back_to_its_conversation(page: Page, console, many_mistakes):
    open_list(page, "?category=present_simple")

    page.get_by_role("link", name="Open conversation Meet Your Neighbour").click()

    expect(page).to_have_url(re.compile(r"/pages/dialogue\.html\?quest=\d+$"))
    expect(page.locator(".sq-wrong", has_text="my name are Deniz")).to_be_visible()
    assert console.errors == []


def test_a_skill_without_mistakes_and_a_new_player_see_an_explanation(page: Page, console, game_api, many_mistakes):
    open_list(page)
    page.get_by_label("Skill").select_option("vocabulary_usage")
    expect(page.get_by_text("No mistakes in Vocabulary Usage yet.")).to_be_visible()
    expect(page.get_by_text("Showing")).to_be_hidden()
    expect(page.get_by_role("button", name="Load more")).to_be_hidden()
    assert console.errors == []


def test_a_player_without_mistakes_sees_the_empty_state(page: Page, console, game_api):
    game_api.register_with_character()
    open_list(page)

    expect(page.get_by_text("No mistakes yet. Keep talking")).to_be_visible()
    expect(page.get_by_role("button", name="Load more")).to_be_hidden()
    assert console.errors == []


def test_the_list_works_with_the_keyboard(page: Page, console, many_mistakes):
    open_list(page)
    items = page.locator("#errors-list > li")
    expect(items).to_have_count(20)

    page.get_by_label("Skill").focus()
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    expect(page).to_have_url(re.compile(r"\?category=past_simple$"))
    expect(items).to_have_count(EXTRA)

    page.get_by_label("Skill").select_option("")
    expect(items).to_have_count(20)
    more = page.get_by_role("button", name="Load more")
    more.focus()
    page.keyboard.press("Enter")
    expect(items).to_have_count(25)
    # Focus moves to the first new mistake, so the next Tab continues the list
    expect(items.nth(20)).to_be_focused()
    assert console.errors == []


def test_the_list_fits_a_phone(page: Page, console, many_mistakes):
    page.set_viewport_size({"width": 375, "height": 812})
    open_list(page)
    expect(page.locator("#errors-list > li")).to_have_count(20)

    overflow = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    assert overflow <= 0
    assert console.errors == []
