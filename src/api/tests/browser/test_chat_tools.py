"""The free chat has the tools of a quest's conversation (speak, hint, voice settings) and asks before
it ends; a quest is started from the map and the journal only when it can be started."""

import re

import pytest
from playwright.sync_api import Page, expect

from tests.browser.game import all_goals_reply, log_in
from tests.browser.test_chat_draft import CHAT_REPLY, chat, chat_drafts, reply_box, write_draft  # noqa: F401
from tests.browser.test_listening import FAKE_MICROPHONE, open_new_chat

pytestmark = pytest.mark.browser


def chat_status(game_api, opened: dict) -> str:
    return game_api.call("GET", f"/chats/{opened['id']}").json()["chat"]["status"]


# --- ending a chat --------------------------------------------------------------------------------


def test_ending_a_chat_asks_first(page: Page, chat, console, game_api):  # noqa: F811
    write_draft(page)
    end = page.get_by_role("button", name="End the chat")
    dialog = page.get_by_role("dialog", name="End your chat with Alex?")

    end.click()
    dialog.get_by_role("button", name="Keep chatting").click()
    expect(dialog).to_have_count(0)
    end.click()
    page.keyboard.press("Escape")

    expect(dialog).to_have_count(0)
    expect(reply_box(page)).to_be_editable()
    assert chat_status(game_api, chat) == "active"
    assert len(chat_drafts(page)) == 1

    end.click()
    dialog.get_by_role("button", name="End the chat").click()
    expect(page.get_by_role("heading", name="How the chat went")).to_be_visible()
    assert chat_status(game_api, chat) == "finished"
    assert console.errors == []


def test_a_sent_message_is_enough_to_be_asked_and_an_empty_chat_is_not(page: Page, chat, console, game_api, use_ai):  # noqa: F811
    use_ai(CHAT_REPLY)
    reply_box(page).fill("Hello Alex!")
    reply_box(page).press("Enter")
    expect(page.get_by_text("That sounds fun!")).to_be_visible()
    page.get_by_role("button", name="End the chat").click()
    page.get_by_role("dialog").get_by_role("button", name="End the chat").click()
    expect(page.get_by_role("heading", name="How the chat went")).to_be_visible()

    empty = game_api.call("POST", "/chats", json={"npc_slug": "alex"}).json()
    page.goto("/pages/chat.html")
    expect(reply_box(page)).to_be_visible()
    page.get_by_role("button", name="End the chat").click()

    expect(page.get_by_role("heading", name="How the chat went")).to_be_visible()
    assert chat_status(game_api, empty) == "finished"
    assert console.errors == []


# --- speak, hint and voice ------------------------------------------------------------------------


def test_the_hint_of_a_chat_offers_sentences_for_its_topic(page: Page, chat, console, use_ai):  # noqa: F811
    hint = page.get_by_role("button", name="Stuck? Get a hint")
    panel = page.locator("#hint-panel")
    expect(panel).to_be_hidden()

    hint.click()
    expect(panel).to_contain_text("Tell Alex about your day, or ask a question.")
    starter = panel.locator(".sq-starter").first
    words = starter.inner_text().split("…")[0]
    starter.click()

    expect(reply_box(page)).to_have_value(words)
    expect(reply_box(page)).to_be_focused()
    assert len(chat_drafts(page)) == 1
    with page.expect_response(re.compile(r"/api/chats/\d+$")):
        page.get_by_role("button", name="Continue the chat").click()
    expect(page.get_by_role("button", name="Send")).to_be_enabled()
    expect(panel).to_be_visible()
    page.get_by_role("button", name="Hide the hint").click()
    expect(panel).to_be_hidden()
    assert console.errors == []


def test_words_are_spoken_into_the_reply_box_of_a_chat(page: Page, game_api, console, use_ai):
    open_new_chat(page, game_api, use_ai, "{}", FAKE_MICROPHONE)
    speak = page.locator("#voice-button")

    speak.click()
    expect(speak).to_have_attribute("aria-pressed", "true")
    page.evaluate("window.hear('I like tea')")
    speak.click()

    expect(reply_box(page)).to_have_value("I like tea")
    expect(page.locator("#voice-status")).to_contain_text("Nothing is sent yet")
    assert len(chat_drafts(page)) == 1
    use_ai(CHAT_REPLY)
    page.get_by_role("button", name="Send").click()
    expect(page.get_by_text("That sounds fun!")).to_be_visible()
    expect(page.locator("#voice-status")).to_be_hidden()
    assert console.errors == []


def test_the_voice_section_of_a_chat_and_the_note_agree(page: Page, game_api, console, use_ai):
    open_new_chat(page, game_api, use_ai, "{}")
    listening = page.get_by_role("switch", name="Listening mode")
    note = page.locator("#chat-voice")
    expect(note).to_be_hidden()

    listening.check()
    expect(note).to_contain_text("Listening mode is on")
    note.get_by_role("button", name="Turn off").click()

    expect(listening).not_to_be_checked()
    expect(note).to_be_hidden()
    page.get_by_role("switch", name="Read replies aloud").check()
    expect(note).to_contain_text("New replies are read aloud.")
    assert console.errors == []


# --- starting a quest -----------------------------------------------------------------------------


@pytest.fixture
def two_open_quests(page: Page, game_api, use_ai) -> list[dict]:
    use_ai(all_goals_reply("meet_your_neighbor"))
    game_api.register_with_character()
    game_api.finish("meet_your_neighbor", ("help_alex_move", "help"))
    quests = [quest for quest in game_api.call("GET", "/quests").json() if quest["status"] == "available"]
    assert len(quests) >= 2
    log_in(page, "player@example.com")
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    return quests


def entry(page: Page, title: str):
    return page.locator(".sq-journal-entry").filter(has=page.get_by_role("heading", name=title, exact=True))


def test_a_quest_starts_from_the_journal(page: Page, two_open_quests, console, game_api):
    chosen = two_open_quests[1]
    page.goto("/pages/journal.html")

    entry(page, chosen["title"]).get_by_role("button", name="Start quest").click()

    expect(page).to_have_url(re.compile(rf"/pages/dialogue\.html\?quest={chosen['id']}$"))
    assert game_api.call("GET", "/quests/active").json()["id"] == chosen["id"]
    assert console.errors == []


def test_while_a_quest_is_active_the_others_say_what_to_do_first(page: Page, two_open_quests, console, game_api):
    active, waiting = two_open_quests[:2]
    game_api.start(active["slug"])

    page.goto("/pages/journal.html")
    note = entry(page, waiting["title"])
    expect(note).to_contain_text(f"Finish {active['title']} first")
    expect(page.get_by_role("button", name="Start quest")).to_have_count(0)

    page.goto("/pages/map.html")
    page.locator(f".sq-place-button[data-location={waiting['location_slug']}]").click()
    place = page.locator("#place-detail")
    expect(place).to_contain_text(f"Finish {active['title']} first")
    expect(place.get_by_role("button", name="Start quest")).to_have_count(0)
    place.get_by_role("link", name=active["title"]).first.click()
    expect(page).to_have_url(re.compile(rf"/pages/dialogue\.html\?quest={active['id']}$"))
    assert console.errors == []


@pytest.mark.parametrize("where", ["dashboard", "map", "journal"])
def test_a_refused_start_is_explained_at_the_button(page: Page, two_open_quests, game_api, where):
    """Another tab started a quest after this page was loaded."""
    suggested = next(quest for quest in two_open_quests if quest["recommended"])
    page.goto(f"/pages/{where}.html")
    if where == "map":
        page.locator(f".sq-place-button[data-location={suggested['location_slug']}]").click()
    start = page.get_by_role("button", name="Start quest").first
    expect(start).to_be_visible()
    game_api.start(next(quest for quest in two_open_quests if not quest["recommended"])["slug"])

    start.click()

    problem = page.get_by_role("alert").filter(has_text="Finish your active quest before starting another one.")
    expect(problem).to_be_visible()
    expect(start).to_be_enabled()
    # Both places in one reading: the page scrolls to the explanation, so two readings are two moments
    distance = problem.evaluate(
        "(problem, start) => problem.getBoundingClientRect().top - start.getBoundingClientRect().bottom",
        start.element_handle(),
    )
    assert 0 <= distance < 60


def test_a_locked_place_looks_like_something_to_open(page: Page, game_api, console):
    game_api.register_with_character()
    log_in(page, "player@example.com")
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    page.goto("/pages/map.html")
    place = page.locator(".sq-place.is-locked").first
    expect(place).to_be_visible()

    assert place.evaluate("element => getComputedStyle(element).cursor") == "pointer"
    place.click()
    expect(page.locator("#place-detail .sq-lock-reason").first).to_be_visible()
    assert console.errors == []
