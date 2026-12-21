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
    # One link per skill on the page, so the name is enough. The links are drawn after the data
    # arrives, so expect() waits for them; a plain count() fails on a slow machine
    see_all = page.get_by_role("link", name="See all Past Simple mistakes")
    expect(see_all).to_have_count(1)
    see_all.click()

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

    page.get_by_role("link", name="View conversation Meet Your Neighbour").click()

    expect(page).to_have_url(re.compile(r"/pages/dialogue\.html\?quest=\d+$"))
    expect(page.locator(".sq-wrong", has_text="my name are Deniz")).to_be_visible()
    assert console.errors == []


def test_a_skill_without_mistakes_gets_an_explanation(page: Page, console, many_mistakes):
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


def test_every_skill_in_the_skill_list_has_a_see_all_link(page: Page, console, many_mistakes):
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    page.goto("/pages/progress.html")
    skills = page.locator("section", has=page.get_by_role("heading", name="Skills"))
    expect(skills.get_by_role("link", name=re.compile(r"^See all .* mistakes$"))).to_have_count(5)

    # A skill with no group in the mistake list is still reachable, and says it has no mistakes
    skills.get_by_role("link", name="See all Vocabulary Usage mistakes").click()

    expect(page).to_have_url(re.compile(r"\?category=vocabulary_usage$"))
    expect(page.get_by_text("No mistakes in Vocabulary Usage yet.")).to_be_visible()
    assert console.errors == []


def test_the_progress_menu_item_is_marked_on_the_mistake_list(page: Page, console, many_mistakes):
    open_list(page)

    expect(page.get_by_role("navigation").get_by_role("link", name="Progress")).to_have_attribute("aria-current", "page")
    assert console.errors == []


def test_a_failed_first_load_can_be_tried_again(page: Page, console, many_mistakes):
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    page.route("**/api/learning/errors*", lambda route: route.abort())
    page.goto("/pages/errors.html")

    expect(page.get_by_text("Your mistakes could not be loaded.")).to_be_visible()
    expect(page.locator("#errors-list > li")).to_have_count(0)
    page.unroute("**/api/learning/errors*")
    page.get_by_role("button", name="Try again").click()

    expect(page.locator("#errors-list > li")).to_have_count(20)
    expect(page.get_by_text("Your mistakes could not be loaded.")).to_be_hidden()
    expect(page.get_by_role("button", name="Load more")).to_be_visible()


def test_a_failed_load_more_keeps_the_focus_and_can_be_repeated(page: Page, console, many_mistakes):
    open_list(page)
    items = page.locator("#errors-list > li")
    expect(items).to_have_count(20)
    more = page.get_by_role("button", name="Load more")
    page.route("**/api/learning/errors*", lambda route: route.abort())

    more.focus()
    page.keyboard.press("Enter")

    expect(page.get_by_text("Your mistakes could not be loaded.")).to_be_visible()
    expect(more).to_be_focused()
    expect(items).to_have_count(20)
    page.unroute("**/api/learning/errors*")
    page.keyboard.press("Enter")
    expect(items).to_have_count(25)


def test_a_mistake_made_while_paging_is_not_listed_twice(page: Page, console, browser_database, many_mistakes):
    open_list(page)
    items = page.locator("#errors-list > li")
    expect(items).to_have_count(20)
    with Session(browser_database) as db:
        first = db.scalars(select(LanguageError)).first()
        db.add(
            LanguageError(
                user_id=first.user_id,
                message_id=first.message_id,
                category="vocabulary_usage",
                original="brand new wrong",
                corrected="brand new right",
                explanation="new note",
                explanation_language="en",
            )
        )
        db.commit()

    page.get_by_role("button", name="Load more").click()

    # The new mistake shifts every row by one: row 20 comes again, and is skipped
    expect(items).to_have_count(25)
    expect(page.get_by_text("Showing 25 of 26 mistakes")).to_be_visible()
    originals = page.locator("#errors-list .sq-wrong").all_text_contents()
    assert len(originals) == len(set(originals))
    assert console.errors == []


def test_an_old_answer_does_not_replace_the_list_of_the_new_skill(page: Page, console, many_mistakes):
    open_list(page)
    items = page.locator("#errors-list > li")
    expect(items).to_have_count(20)
    held = []
    # The second page of all skills is held back until the player has chosen another skill
    page.route("**/api/learning/errors?*offset=20*", lambda route: held.append(route))
    page.get_by_role("button", name="Load more").click()
    expect(page.get_by_role("button", name="Load more")).to_have_attribute("aria-disabled", "true")

    page.get_by_label("Skill").select_option("prepositions")
    expect(items).to_have_count(EXTRA)
    # The held request may not have reached the route yet on a slow machine
    for _ in range(100):
        if held:
            break
        page.wait_for_timeout(50)
    assert held, "the second page was never requested"
    held[0].continue_()
    page.wait_for_timeout(500)

    expect(items).to_have_count(EXTRA)
    expect(page.get_by_text(f"Showing {EXTRA} of {EXTRA} mistakes")).to_be_visible()
    assert page.locator("#errors-list .sq-wrong").all_text_contents().count("my name are Deniz") == 0
    assert console.errors == []


def test_when_load_more_finds_nothing_new_the_focus_stays_on_the_page(page: Page, console, browser_database, many_mistakes):
    open_list(page)
    items = page.locator("#errors-list > li")
    expect(items).to_have_count(20)
    # The five oldest mistakes disappear (an account reset in another tab) before Load more
    with Session(browser_database) as db:
        for old in db.scalars(select(LanguageError).order_by(LanguageError.id.desc()).offset(20)):
            db.delete(old)
        db.commit()
    more = page.get_by_role("button", name="Load more")
    more.focus()

    page.keyboard.press("Enter")

    expect(more).to_be_hidden()
    expect(page.locator("#errors-list")).to_be_focused()
    expect(items).to_have_count(20)
    assert console.errors == []
