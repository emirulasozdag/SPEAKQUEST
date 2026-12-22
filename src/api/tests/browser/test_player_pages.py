"""Browser smoke tests for the pages added after #63 (#106): the level test, badges and streak, the
printable report, the ending screen and the privacy page.

Like test_game_flow.py: the real frontend against the real API, only the AI is faked, and every
test ends with no JavaScript error, no unexpected console error and no 5xx answer.
"""

import json
import re
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from app.content.schema import load_content
from tests.browser.game import FIRST_MESSAGE, FIRST_REPLY, SECOND_MESSAGE, SECOND_REPLY, all_goals_reply, log_in

pytestmark = pytest.mark.browser

EMAIL = "player@example.com"
PLACEMENT = json.loads((Path(__file__).resolve().parents[2] / "app" / "content" / "placement.json").read_text())

# The shortest way to an ending: say no to every request, so every follow-up quest stays closed.
# Five quests, four decisions, and the story ends in New in Town.
SAY_NO_TO_EVERYTHING = (
    ("meet_your_neighbor", ("help_alex_move", "not_now")),
    ("the_job_interview", None),
    ("morning_at_the_cafe", ("watch_mia_bag", "in_a_hurry")),
    ("a_walk_to_the_market", ("festival_volunteer", "busy_weekend")),
    ("first_day_at_work", ("late_customer", "come_back_tomorrow")),
    # No decision in these two, so they are on this path too (#140)
    ("the_house_meeting", None),
    ("a_weekend_away", None),
)


def answer_level_test(page: Page, right: bool) -> None:
    """Picks the right option for every question, or the one after it."""
    for question in PLACEMENT["questions"]:
        option = question["answer"] if right else (question["answer"] + 1) % len(question["options"])
        page.locator(f"#q-{question['id']}-{option}").check()


def logged_in(page: Page, landing: str = "dashboard") -> None:
    """Logs in and waits for the page the login sends the player to, before the test moves on."""
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(rf"/pages/{landing}\.html$"))


def play_first_quest(game_api, use_ai) -> None:
    """Meet Your Neighbour through the API: one present simple mistake, Alex helped."""
    use_ai(FIRST_REPLY, SECOND_REPLY)
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    game_api.say(FIRST_MESSAGE)
    game_api.say(SECOND_MESSAGE)
    game_api.decide("meet_your_neighbor", "help_alex_move", "help")
    game_api.complete("meet_your_neighbor")


# --- level test (#95) ----------------------------------------------------------------------------


def test_the_level_test_suggests_b2_and_the_character_form_takes_it(page: Page, console, game_api):
    game_api.register()
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/character\.html$"))

    page.get_by_role("link", name="Not sure? Take a 3-minute level test").click()
    expect(page.get_by_role("heading", name="Find your level")).to_be_visible()
    # Sending before every question is answered is refused on the page
    page.get_by_role("button", name="See my level").click()
    expect(page.get_by_text("Answer every question first (16 left)")).to_be_visible()

    answer_level_test(page, right=True)
    page.get_by_role("button", name="See my level").click()

    expect(page.locator("#result-title")).to_have_text("B2")
    expect(page.get_by_text("You got 16 of 16 questions right")).to_be_visible()
    expect(page.get_by_text("Your skill scores now start from these results.")).to_be_visible()
    page.get_by_role("link", name="Use B2").click()

    expect(page).to_have_url(re.compile(r"/pages/character\.html\?level=B2$"))
    expect(page.get_by_label("Your English level")).to_have_value("B2")
    expect(page.get_by_text("B2 was suggested by your level test. You can still change it.")).to_be_visible()
    page.get_by_label("Character name").fill("Deniz")
    page.get_by_role("button", name="Move to London").click()
    expect(page.get_by_text("Level 1 · B2")).to_be_visible()

    # The result is where every skill starts, before the first conversation (#120)
    page.goto("/pages/progress.html")
    skills = page.locator("#skill-list").get_by_role("listitem")
    expect(skills).to_have_count(5)
    expect(skills.first).to_contain_text("70 / 100")
    expect(skills.first).to_contain_text("Starting score from your level test")
    assert console.errors == []


def test_the_level_test_leaves_practised_skills_alone(page: Page, console, game_api, use_ai):
    play_first_quest(game_api, use_ai)
    logged_in(page)
    page.goto("/pages/placement.html?from=profile")

    answer_level_test(page, right=True)
    page.get_by_role("button", name="See my level").click()

    note = page.get_by_text("These results set your starting score in Past Simple, Question Formation")
    expect(note).to_contain_text("The skills you have already practised keep their scores.")
    assert console.errors == []


def test_a_weak_level_test_suggests_a1(page: Page, console, game_api):
    game_api.register()
    logged_in(page, landing="character")
    page.goto("/pages/placement.html?from=character")

    answer_level_test(page, right=False)
    page.get_by_role("button", name="See my level").click()

    expect(page.locator("#result-title")).to_have_text("A1")
    expect(page.get_by_role("link", name="Use A1")).to_have_attribute("href", re.compile(r"level=A1$"))
    assert console.errors == []


# --- badges and streak (#93) ---------------------------------------------------------------------


def test_the_first_quest_earns_badges_and_starts_a_streak(page: Page, console, game_api, use_ai):
    play_first_quest(game_api, use_ai)

    log_in(page, EMAIL)

    streak = page.locator("section", has=page.get_by_role("heading", name="Your streak"))
    expect(streak).to_contain_text("1 day streak")
    expect(streak.get_by_text("1 day in a row. Come back tomorrow to keep it going.")).to_be_visible()
    badges = page.locator("section", has=page.get_by_role("heading", name="Badges"))
    for title in ("First Words", "Settling In"):
        expect(badges.locator(".sq-badge", has_text=title)).to_contain_text("Earned")
    # One quest is not four
    expect(badges.locator(".sq-badge", has_text="Finding My Feet")).to_contain_text("Not earned yet: 1 of 4")
    expect(badges.get_by_text(re.compile(r"^2 of \d+ badges earned$"))).to_be_visible()
    assert console.errors == []


# --- printable report (#98) ----------------------------------------------------------------------


def test_the_learning_report_shows_the_quest_the_skill_and_the_mistake(page: Page, console, game_api, use_ai):
    play_first_quest(game_api, use_ai)
    log_in(page, EMAIL)
    page.get_by_role("link", name="Progress").click()

    page.get_by_role("link", name="Learning report").click()

    expect(page).to_have_url(re.compile(r"/pages/report\.html$"))
    expect(page.get_by_role("heading", name="Learning report")).to_be_visible()
    expect(page.get_by_text(f"1 of {len(load_content().quests)} quests completed")).to_be_visible()
    expect(page.locator("#report-quest-list")).to_contain_text("Meet Your Neighbour")
    present_simple = page.get_by_role("row", name=re.compile("Present Simple"))
    expect(present_simple).not_to_contain_text("Not practised yet")
    mistakes = page.locator("#report-mistake-list")
    expect(mistakes).to_contain_text("my name are Deniz")
    expect(mistakes).to_contain_text("my name is Deniz")

    # The button opens the browser's print dialog; here it only has to ask for it
    page.evaluate("window.print = () => { window.printRequested = true; }")
    page.get_by_role("button", name="Print or save as PDF").click()
    assert page.evaluate("window.printRequested") is True
    assert console.errors == []


# --- ending (#22) --------------------------------------------------------------------------------


def test_the_ending_page_waits_while_the_story_goes_on(page: Page, console, game_api):
    game_api.register_with_character()
    logged_in(page)

    page.goto("/pages/ending.html")

    expect(page.get_by_role("heading", name="Your story is still going")).to_be_visible()
    expect(page.get_by_role("link", name="Open the quest journal")).to_be_visible()
    assert console.errors == []


def test_saying_no_to_everyone_ends_the_story_in_new_in_town(page: Page, console, game_api, use_ai):
    use_ai(*(all_goals_reply(slug) for slug, _ in SAY_NO_TO_EVERYTHING))
    game_api.register_with_character()
    for slug, decision in SAY_NO_TO_EVERYTHING:
        game_api.finish(slug, decision)
    logged_in(page)

    page.goto("/pages/ending.html")

    expect(page.get_by_role("heading", name="New in Town", exact=True)).to_be_visible()
    expect(page.locator("#stat-quests")).to_have_text(str(len(SAY_NO_TO_EVERYTHING)))
    decisions = page.locator("#decision-list > li")
    expect(decisions).to_have_count(sum(1 for _, decision in SAY_NO_TO_EVERYTHING if decision))
    expect(page.locator("#decision-list")).to_contain_text("You chose: Say you are too tired after the journey.")
    expect(page.get_by_role("link", name="Play again from the start")).to_have_attribute(
        "href", "/pages/profile.html#reset"
    )
    assert console.errors == []


# --- privacy (#69) -------------------------------------------------------------------------------


@pytest.mark.parametrize("start", ["/", "/pages/login.html", "/pages/register.html"])
def test_the_footer_opens_the_privacy_page(page: Page, console, start):
    page.goto(start)

    page.get_by_role("contentinfo").get_by_role("link", name="Privacy").click()

    expect(page).to_have_url(re.compile(r"/pages/privacy\.html$"))
    expect(page.get_by_role("heading", name="Privacy", exact=True)).to_be_visible()
    expect(page.get_by_text("Do not type real personal information")).to_be_visible()
    assert console.errors == []


def test_the_footer_opens_the_privacy_page_for_a_logged_in_player(page: Page, console, game_api):
    game_api.register_with_character()
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))

    page.get_by_role("contentinfo").get_by_role("link", name="Privacy").click()

    expect(page).to_have_url(re.compile(r"/pages/privacy\.html$"))
    # The navbar still knows the player
    expect(page.get_by_role("button", name="Log out")).to_be_visible()
    assert console.errors == []
