"""The unsent message of a free chat survives a reload, as a quest's does (#130), and goes when it is
sent or the chat ends. Starting a quest ends an open chat, so the player is asked first."""

import re

import pytest
from playwright.sync_api import Page, expect

from app.models import DialogueMessage
from tests.ai_fakes import reply_json
from tests.browser.game import PASSWORD, all_goals_reply, log_in

pytestmark = pytest.mark.browser

DRAFT = "I am still thinking about what to say."
CHAT_REPLY = reply_json(npc_reply="That sounds fun! What else did you do?")
MESSAGES = "**/api/chats/*/messages"


def chat_drafts(page: Page) -> list[str]:
    return page.evaluate("Object.keys(localStorage).filter((key) => /^speakquest\\.draft\\.\\d+\\.chat-/.test(key))")


def reply_box(page: Page):
    return page.get_by_label("Your reply")


@pytest.fixture
def chat(page: Page, game_api, use_ai) -> dict:
    """An open chat with Alex, shown on the page."""
    use_ai(all_goals_reply("meet_your_neighbor"))
    game_api.register_with_character()
    game_api.finish("meet_your_neighbor", ("help_alex_move", "help"))
    opened = game_api.call("POST", "/chats", json={"npc_slug": "alex"}).json()
    log_in(page, "player@example.com")
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    page.goto("/pages/chat.html")
    expect(page.get_by_role("heading", name="Chat with Alex")).to_be_visible()
    return opened


def write_draft(page: Page) -> None:
    reply_box(page).fill(DRAFT)
    assert len(chat_drafts(page)) == 1


# --- the draft ------------------------------------------------------------------------------------


def test_the_draft_comes_back_after_a_reload_and_goes_when_it_is_sent(page: Page, chat, console, use_ai):
    write_draft(page)

    page.reload()

    expect(reply_box(page)).to_have_value(DRAFT)
    expect(page.locator("#chat-count")).to_have_text(f"{len(DRAFT)} / 500")
    use_ai(CHAT_REPLY)
    reply_box(page).press("Enter")
    expect(page.get_by_text("That sounds fun!")).to_be_visible()
    assert chat_drafts(page) == []
    page.reload()
    expect(page.get_by_text("That sounds fun!")).to_be_visible()
    expect(reply_box(page)).to_have_value("")
    assert console.errors == []


def test_write_it_correctly_still_counts_as_practice_after_a_reload(
    page: Page, chat, console, use_ai, browser_database
):
    use_ai(CHAT_REPLY, CHAT_REPLY)
    reply_box(page).fill("Last year I work in a restaurant.")
    reply_box(page).press("Enter")
    page.get_by_role("button", name="Write it correctly").click()

    page.reload()
    expect(reply_box(page)).to_have_value("Last year I worked in a restaurant.")
    reply_box(page).press("Enter")

    expect(page.get_by_text("Practice · not counted in your scores")).to_be_visible()
    with browser_database.connect() as connection:
        rows = connection.execute(DialogueMessage.__table__.select().where(DialogueMessage.practice)).fetchall()
    assert len(rows) == 1
    assert console.errors == []


def test_a_message_the_server_got_while_the_page_was_left_is_not_offered_again(
    page: Page, chat, console, use_ai, game_api
):
    page.route(MESSAGES, lambda route: None)
    reply_box(page).fill("I had lunch.")
    reply_box(page).press("Enter")
    expect(page.locator("#pending-turn")).to_be_visible()
    use_ai(CHAT_REPLY)
    game_api.call("POST", f"/chats/{chat['id']}/messages", json={"message": "I had lunch."})

    page.reload()

    expect(page.locator("#conversation")).to_contain_text("I had lunch.")
    expect(reply_box(page)).to_have_value("")
    assert chat_drafts(page) == []


@pytest.mark.parametrize("problem", ["refused", "ai_unavailable", "lost"])
def test_a_message_that_was_not_saved_keeps_the_draft(page: Page, chat, console, problem):
    answers = {
        "refused": lambda route: route.fulfill(status=429, json={"detail": "Not now."}),
        "ai_unavailable": lambda route: route.fulfill(
            json={"status": "ai_unavailable", "ai_problem": "temporary", "chat": chat, "npc_reply": "Sorry?"}
        ),
        "lost": lambda route: route.abort(),
    }
    page.route(MESSAGES, answers[problem])
    reply_box(page).fill(DRAFT)
    reply_box(page).press("Enter")
    expect(page.get_by_role("button", name="Send")).to_be_enabled()

    page.reload()

    expect(reply_box(page)).to_have_value(DRAFT)


def test_reading_an_old_chat_does_not_lose_the_draft(page: Page, chat, console, use_ai, game_api):
    use_ai(CHAT_REPLY)
    game_api.call("POST", f"/chats/{chat['id']}/messages", json={"message": "Hello."})
    game_api.call("POST", f"/chats/{chat['id']}/finish")
    game_api.call("POST", "/chats", json={"npc_slug": "alex"})
    page.goto("/pages/chat.html")
    write_draft(page)

    page.locator("#past-chats a").last.click()
    expect(page.locator("#chat-form")).to_be_hidden()
    page.locator("#past-chats a").first.click()

    expect(reply_box(page)).to_have_value(DRAFT)
    assert console.errors == []


def test_ending_the_chat_removes_the_draft(page: Page, chat, console):
    write_draft(page)

    page.get_by_role("button", name="End the chat").click()
    page.get_by_role("dialog").get_by_role("button", name="End the chat").click()

    expect(page.get_by_role("heading", name="How the chat went")).to_be_focused()
    assert chat_drafts(page) == []
    # Nothing was said in it, so it is not kept among the chats
    expect(page.locator("#past-chats")).to_have_text("No chats yet.")
    assert console.errors == []


def test_a_chat_that_ended_elsewhere_leaves_no_draft(page: Page, chat, console, game_api):
    write_draft(page)
    game_api.call("POST", f"/chats/{chat['id']}/finish")

    page.goto("/pages/chat.html")

    expect(page.get_by_role("button", name="Start a chat with Alex")).to_be_visible()
    assert chat_drafts(page) == []
    assert console.errors == []


@pytest.mark.parametrize("way", ["Log out", "Reset game progress", "Delete account"])
def test_logging_out_or_throwing_the_game_away_removes_the_draft(page: Page, chat, console, way):
    write_draft(page)
    if way == "Log out":
        page.get_by_role("button", name=way).click()
        expect(page.get_by_role("button", name=way)).to_have_count(0)
    else:
        page.goto("/pages/profile.html")
        page.get_by_role("button", name=way).click()
        dialog = page.get_by_role("dialog")
        dialog.get_by_role("checkbox").check()
        if way == "Delete account":
            dialog.get_by_label("Current password").fill(PASSWORD)
            dialog.get_by_role("button", name="Delete my account").click()
            expect(page.get_by_role("button", name="Log out")).to_have_count(0)
        else:
            dialog.get_by_role("button", name=re.compile("Reset")).click()
            expect(page.get_by_text("Your game progress was reset.")).to_be_visible()

    assert chat_drafts(page) == []
    assert console.errors == []


# --- a quest ends the chat ------------------------------------------------------------------------


def start_from(page: Page, where: str):
    """The "Start quest" button of the dashboard or of the first open place on the map."""
    page.goto(f"/pages/{where}.html")
    if where == "map":
        page.get_by_role("button", name=re.compile("Suggested for you")).last.click()
    # Not by its name: that is "Starting…" while the player is asked, and the window has the same button
    return page.locator("#start-recommended, #place-detail .place-quests button").first


def chat_status(game_api, chat) -> str:
    return game_api.call("GET", f"/chats/{chat['id']}").json()["chat"]["status"]


@pytest.mark.parametrize("where", ["dashboard", "map"])
def test_starting_a_quest_asks_before_it_ends_the_chat(page: Page, chat, console, game_api, where):
    write_draft(page)
    start = start_from(page, where)
    start.click()

    dialog = page.get_by_role("dialog", name="End your chat with Alex?")
    expect(dialog).to_contain_text("Starting a quest ends this chat")
    # The choice that loses nothing comes first
    expect(dialog.get_by_role("button", name="Keep the chat")).to_be_focused()
    page.keyboard.press("Enter")
    expect(dialog).to_have_count(0)
    expect(start).to_be_enabled()
    expect(start).to_be_focused()
    start.click()
    expect(dialog).to_be_visible()
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    expect(start).to_be_enabled()
    assert chat_status(game_api, chat) == "active"
    assert len(chat_drafts(page)) == 1

    start.click()
    dialog.get_by_role("button", name="Start quest").click()

    expect(page).to_have_url(re.compile(r"/pages/dialogue\.html\?quest=\d+$"))
    assert chat_status(game_api, chat) == "finished"
    assert chat_drafts(page) == []
    assert console.errors == []


def test_without_an_open_chat_the_quest_starts_at_once(page: Page, chat, console, game_api):
    game_api.call("POST", f"/chats/{chat['id']}/finish")

    start_from(page, "dashboard").click()

    expect(page).to_have_url(re.compile(r"/pages/dialogue\.html\?quest=\d+$"))
    assert console.errors == []


def test_a_quest_does_not_start_when_the_open_chat_is_not_known(page: Page, chat, console, game_api):
    start = start_from(page, "dashboard")
    page.route("**/api/chats/options", lambda route: route.abort())

    start.click()

    expect(page.get_by_text("The server could not be reached.")).to_be_visible()
    expect(start).to_be_enabled()
    assert chat_status(game_api, chat) == "active"


def test_the_next_quest_after_a_finished_one_asks_too(page: Page, console, game_api, use_ai):
    """The window of a finished quest stays open while a chat is started in another tab."""
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    use_ai(all_goals_reply("meet_your_neighbor"))
    game_api.say("Hello, nice to meet you.")
    game_api.decide("meet_your_neighbor", "help_alex_move", "help")
    log_in(page, "player@example.com")
    page.get_by_role("link", name="Continue quest").click()
    page.locator("#complete-box").get_by_role("button", name="Complete quest").click()
    finished = game_api.quest("meet_your_neighbor")["id"]
    following = page.locator("#celebration-next")
    expect(following).to_contain_text("Next quest")
    chat = game_api.call("POST", "/chats", json={"npc_slug": "alex"}).json()

    following.click()
    page.get_by_role("button", name="Keep the chat").click()

    expect(following).to_be_enabled()
    assert chat_status(game_api, chat) == "active"
    following.click()
    page.get_by_role("dialog", name="End your chat with Alex?").get_by_role("button", name="Start quest").click()
    expect(page).to_have_url(re.compile(rf"/pages/dialogue\.html\?quest=(?!{finished}$)\d+$"))
    assert chat_status(game_api, chat) == "finished"
    assert console.errors == []
