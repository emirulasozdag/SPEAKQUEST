"""Browser smoke tests for the main game flow (#63): the real frontend against the real API.

Only the AI is faked. Each test starts from an empty database; what a test does not check itself
(an account, a finished quest) is prepared through the API first. Selectors use labels and roles.
"""

import re

import pytest
from playwright.sync_api import Page, expect

from tests.browser.game import FIRST_MESSAGE, FIRST_REPLY, PASSWORD, SECOND_MESSAGE, SECOND_REPLY, log_in

pytestmark = pytest.mark.browser

EMAIL = "player@example.com"


def finish_first_quest(game_api, use_ai) -> None:
    """Meet Your Neighbour done through the API: one present simple mistake, Alex helped."""
    use_ai(FIRST_REPLY, SECOND_REPLY)
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    game_api.say(FIRST_MESSAGE)
    game_api.say(SECOND_MESSAGE)
    game_api.decide("meet_your_neighbor", "help_alex_move", "help")
    game_api.complete("meet_your_neighbor")


def test_register_log_in_create_a_character_and_see_the_dashboard(page: Page, console):
    page.goto("/pages/register.html")
    page.get_by_label("Email").fill(EMAIL)
    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.get_by_label("Repeat password").fill(PASSWORD)
    page.get_by_role("button", name="Create account").click()
    # A new account goes straight to character creation
    expect(page).to_have_url(re.compile(r"/pages/character\.html$"))

    # Log out and in again by hand: a player without a character is sent to character creation
    # (a logged-in player is never shown the login form, #118)
    page.get_by_role("button", name="Log out").click()
    expect(page).to_have_url(re.compile(r"/$"))
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/character\.html$"))
    page.get_by_label("Character name").fill("Deniz")
    page.get_by_label("Your English level").select_option("A2")
    page.get_by_role("button", name="Move to London").click()

    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    # One greeting: "Welcome to London, Deniz!" below, not "Good to see you" as well
    expect(page.get_by_role("heading", name="Deniz", exact=True)).to_be_visible()
    expect(page.get_by_text("Level 1 · A2")).to_be_visible()
    expect(page.get_by_text("0 / 50 XP to level 2")).to_be_visible()
    # No active quest yet: the Adaptive Quest Engine suggests the first one
    active = page.locator("section", has=page.get_by_role("heading", name="Next quest"))
    expect(page.get_by_role("heading", name="Active quest")).to_have_count(0)
    expect(active.get_by_role("heading", name="Meet Your Neighbour · Linden House")).to_be_visible()
    # The chapter by its name in the story (#122)
    expect(active.get_by_text("Chapter 1 · A New Address")).to_be_visible()
    # A new player is welcomed, and the suggested quest starts right here (#119)
    expect(page.get_by_role("heading", name="Welcome to London, Deniz!")).to_be_visible()
    expect(active.get_by_role("button", name="Start quest")).to_be_visible()
    # A working server is not news: the status only appears when something is wrong (#122)
    expect(page.locator("[data-api-status]").first).to_be_hidden()
    assert console.errors == []


def test_pick_a_place_on_the_map_and_start_a_quest(page: Page, console, game_api):
    game_api.register_with_character()
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))

    page.get_by_role("link", name="Open the city map").click()
    expect(page).to_have_url(re.compile(r"/pages/map\.html$"))
    page.get_by_role("button", name=re.compile(r"^Linden House")).click()
    place = page.locator("#place-detail")
    expect(place.get_by_role("heading", name="Linden House")).to_be_visible()
    expect(place.get_by_text("Alex", exact=True)).to_be_visible()
    expect(place.get_by_role("heading", name="Meet Your Neighbour")).to_be_visible()
    place.get_by_role("button", name="Start quest").click()

    # The dialogue page opens with the NPC's first line and the quest's goals
    expect(page).to_have_url(re.compile(r"/pages/dialogue\.html\?quest=\d+$"))
    expect(page.get_by_role("heading", name="Meet Your Neighbour")).to_be_visible()
    expect(page.get_by_role("log").get_by_text("You must be the new neighbour")).to_be_visible()
    expect(page.get_by_text("0 of 3 goals done")).to_be_visible()
    expect(page.get_by_text("Chapter 1 · A New Address")).to_be_visible()
    # London notes (#27): the quest's British English words next to the conversation
    notes = page.locator("#culture-panel")
    expect(notes.get_by_role("heading", name="London notes")).to_be_visible()
    expect(notes.get_by_text("flat", exact=True)).to_be_visible()
    expect(notes.get_by_text("Cheers!", exact=True)).to_be_visible()
    # The first conversation opens the short guide by itself (#119)
    guide = page.locator("#guide")
    expect(guide.get_by_text("Step 1 of 4")).to_be_visible()
    expect(guide.get_by_role("heading", name="Your goals")).to_be_visible()
    guide.get_by_role("button", name="Next").click()
    expect(guide.get_by_text("Step 2 of 4")).to_be_visible()
    guide.get_by_role("button", name="Skip the guide").click()
    expect(guide).to_be_hidden()

    # The dashboard now shows the quest in progress
    page.get_by_role("link", name="Dashboard").click()
    active = page.locator("section", has=page.get_by_role("heading", name="Active quest"))
    expect(active.get_by_role("heading", name="Meet Your Neighbour")).to_be_visible()
    expect(active.get_by_text("Goals: 0 of 3 done · Reward: 50 XP")).to_be_visible()
    expect(active.get_by_role("link", name="Continue quest")).to_be_visible()
    assert console.errors == []


def test_talk_to_the_npc_make_a_choice_and_complete_the_quest(page: Page, console, game_api, use_ai):
    game_api.register_with_character()
    quest = game_api.start("meet_your_neighbor")
    use_ai(FIRST_REPLY, SECOND_REPLY)
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    page.get_by_role("link", name="Continue quest").click()
    expect(page).to_have_url(re.compile(rf"/pages/dialogue\.html\?quest={quest['id']}$"))

    conversation = page.get_by_role("log")
    reply = page.get_by_label("Your reply")
    reply.fill(FIRST_MESSAGE)
    reply.press("Enter")
    expect(conversation.get_by_text("Nice to meet you, Deniz!")).to_be_visible()
    expect(conversation.get_by_text("✓ Alex understood you.")).to_be_visible()
    expect(reply).to_have_value("")

    # The first correction of a conversation starts open (#120) and can be closed and opened again
    badge = conversation.get_by_role("button", name="1 correction")
    expect(badge).to_have_attribute("aria-expanded", "true")
    corrections = conversation.get_by_role("list", name="1 correction")
    expect(corrections.get_by_text("my name is Deniz")).to_be_visible()
    badge.click()
    expect(badge).to_have_attribute("aria-expanded", "false")
    expect(corrections).to_be_hidden()
    badge.click()
    expect(corrections).to_be_visible()
    expect(page.get_by_text("2 of 3 goals done")).to_be_visible()

    reply.fill(SECOND_MESSAGE)
    reply.press("Enter")
    expect(conversation.get_by_text("That sounds healthy!")).to_be_visible()
    expect(page.get_by_text("3 of 3 goals done")).to_be_visible()

    # All goals are done, but the story decision comes before "Complete quest"
    complete = page.locator("#complete-box").get_by_role("button", name="Complete quest")
    call = page.locator("#quest-call")
    expect(page.get_by_text('Make your choice in "Your choice"')).to_be_visible()
    expect(complete).to_be_hidden()
    # The same next step is shown next to the reply box (#119)
    expect(call.get_by_role("button", name="Make your choice")).to_be_visible()
    choice = page.get_by_role("group", name="Do you offer to help?")
    choice.get_by_role("button", name="Help Alex carry the boxes upstairs.").click()
    expect(choice.get_by_text("You chose: Help Alex carry the boxes upstairs.")).to_be_visible()
    expect(call.get_by_role("button", name="Complete quest")).to_be_visible()

    complete.click()
    # The celebration window (#119): level up and the way on
    celebration = page.get_by_role("dialog", name="Nicely done!")
    expect(celebration).to_be_visible()
    expect(celebration.get_by_text("Level 2! You moved up a level.")).to_be_visible()
    expect(celebration.get_by_text("Badge earned: Settling In")).to_be_visible()
    expect(celebration.get_by_role("button", name=re.compile(r"^Next quest: "))).to_be_visible()
    celebration.get_by_role("button", name="Read the summary").click()
    expect(celebration).to_be_hidden()
    # The button brings the player to the summary, not only out of the window
    expect(page.get_by_role("heading", name="Quest summary")).to_be_focused()
    expect(page.get_by_text("Alex understood 2 of your 2 messages.")).to_be_in_viewport()
    expect(page.get_by_text("Quest complete! +50 XP")).to_be_visible()
    expect(page.get_by_text("Level up! You are now level 2 with 50 XP.")).to_be_visible()
    summary = page.locator("section", has=page.get_by_role("heading", name="Quest summary"))
    expect(summary.get_by_text("Alex understood 2 of your 2 messages.")).to_be_visible()
    expect(summary.get_by_text("Most common mistake: Present Simple (1 in total).")).to_be_visible()
    expect(summary.get_by_text("my name are Deniz")).to_be_visible()
    expect(reply).to_be_disabled()
    # Nothing can be sent any more, so the buttons for it are gone (#184)
    expect(page.get_by_role("button", name="Send")).to_have_count(0)
    expect(page.locator("#message-form").get_by_role("link", name="Open the city map")).to_be_visible()
    assert console.errors == []


def test_quest_journal_lists_every_chapter_and_the_recommended_quest(page: Page, console, game_api, use_ai):
    finish_first_quest(game_api, use_ai)
    recommended = next(quest for quest in game_api.call("GET", "/quests").json() if quest["recommended"])
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Quest journal").click()

    # The contents: the four chapters by name, with how much of each is done (#122)
    contents = page.get_by_role("navigation", name="Contents")
    expect(contents.get_by_role("link")).to_have_text([
        re.compile(r"^Chapter 1 · A New Address\s*1 of 1 done$"),
        re.compile(r"^Chapter 2 · Settling In\s*0 of 4 done$"),
        re.compile(r"^Chapter 3 · Finding My Feet\s*0 of 4 done$"),
        re.compile(r"^Chapter 4 · The River Festival\s*0 of 1 done$"),
    ])
    expect(page.get_by_text("1 completed · 5 open · 4 locked")).to_be_visible()

    # Up next is the quest the Adaptive Quest Engine suggests, and its entry says why
    expect(page.locator("#journal-next").get_by_text(recommended["title"], exact=True)).to_be_visible()
    entry = page.get_by_role("article").filter(has=page.get_by_role("heading", name=recommended["title"]))
    expect(entry.get_by_text("Why this quest was suggested for you")).to_be_visible()
    expect(entry.get_by_text(recommended["recommendation_reason"])).to_be_visible()

    # Each chapter holds its quests; finished ones can be read again, locked ones say what opens them
    first = page.get_by_role("region", name="Chapter 1 · A New Address")
    expect(first.get_by_role("heading", name="Meet Your Neighbour")).to_be_visible()
    expect(first.get_by_role("link", name="Read the conversation")).to_be_visible()
    third = page.get_by_role("region", name="Chapter 3 · Finding My Feet")
    expect(third.get_by_role("heading", name="The Missing Backpack")).to_be_visible()
    expect(page.get_by_text("What opens it:")).to_have_count(4)
    expect(page.get_by_role("article")).to_have_count(10)
    assert console.errors == []


def test_learning_progress_shows_what_the_player_practised(page: Page, console, game_api, use_ai):
    finish_first_quest(game_api, use_ai)
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    page.get_by_role("link", name="Progress").click()
    expect(page).to_have_url(re.compile(r"/pages/progress\.html$"))

    skills = page.locator("section", has=page.get_by_role("heading", name="Skills"))
    present = skills.get_by_role("listitem").filter(has_text="Present simple")
    expect(present.get_by_text("Messages: 1 correct, 1 with a mistake")).to_be_visible()
    expect(present.get_by_role("progressbar", name="Present simple score")).to_be_visible()

    mistakes = page.locator("section", has=page.get_by_role("heading", name="Mistakes you make most"))
    expect(mistakes.get_by_text("Present simple · in 1 message")).to_be_visible()
    expect(mistakes.get_by_text("my name are Deniz")).to_be_visible()
    expect(mistakes.get_by_text("my name is Deniz")).to_be_visible()
    expect(mistakes.get_by_text("Meet Your Neighbour")).to_be_visible()

    expect(mistakes.locator('[lang="tr"]')).to_have_text("Açıklama: Tekil öznelerle 'is' kullanılır.")
    bands = page.get_by_role("region", name="What the scores mean")
    expect(bands.get_by_role("listitem")).to_have_text(["0–49 Needs practice", "50–74 Getting there", "75–100 Strong"])

    expect(page.get_by_role("region", name="What to practise next")).to_be_visible()
    expect(page.get_by_role("heading", name="Your skills over time")).to_be_visible()
    expect(page.get_by_text("Nothing to show yet")).to_be_hidden()
    assert console.errors == []


def test_the_riverside_market_opens_after_the_first_quest(page: Page, console, game_api, use_ai):
    finish_first_quest(game_api, use_ai)
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    page.goto("/pages/map.html")

    page.get_by_role("button", name=re.compile(r"^Riverside Market")).click()
    place = page.locator("#place-detail")
    expect(place.get_by_role("heading", name="Riverside Market")).to_be_visible()
    expect(place.get_by_text("Rosa", exact=True)).to_be_visible()
    expect(place.get_by_role("heading", name="A Walk to the Market")).to_be_visible()
    # The festival needs a choice the player has not made yet
    expect(place.get_by_role("heading", name="The River Festival")).to_be_visible()
    place.get_by_role("button", name="Start quest").click()

    expect(page).to_have_url(re.compile(r"/pages/dialogue\.html\?quest=\d+$"))
    expect(page.get_by_role("heading", name="A Walk to the Market")).to_be_visible()
    expect(page.get_by_role("log").get_by_text("First time at the Riverside Market?")).to_be_visible()
    # The market's own scene and Rosa's portrait load instead of a broken image
    scene = page.locator("#scene-bg")
    expect(scene).to_have_attribute("src", "/assets/scenes/market.svg")
    page.wait_for_function("document.querySelector('#scene-bg').naturalWidth > 0")
    assert console.errors == []
