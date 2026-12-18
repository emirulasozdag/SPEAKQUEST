"""The unsent reply (#130): it survives a reload and an ended session, goes when it is sent or thrown
away on purpose, and belongs to one player in this browser."""

import re

import pytest
from playwright.sync_api import Page, expect

from app.models import DialogueMessage
from tests.browser.game import (
    FIRST_MESSAGE,
    FIRST_REPLY,
    PASSWORD,
    SECOND_MESSAGE,
    SECOND_REPLY,
    GameApi,
    all_goals_reply,
    log_in,
)

pytestmark = pytest.mark.browser

MESSAGE_URL = "**/api/dialogue/message"
DRAFT = "I am still thinking about what to say."


def draft_keys(page: Page) -> list[str]:
    return page.evaluate("Object.keys(localStorage).filter((key) => key.startsWith('speakquest.draft.'))")


def reply_box(page: Page):
    return page.get_by_label("Your reply")


def open_conversation(page: Page) -> None:
    page.get_by_role("link", name="Open conversation").click()
    expect(page.get_by_role("heading", name="Meet Your Neighbour")).to_be_visible()


def write_draft(page: Page) -> None:
    reply_box(page).fill(DRAFT)
    assert len(draft_keys(page)) == 1


@pytest.fixture
def in_conversation(page: Page, game_api):
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    log_in(page, "player@example.com")
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    open_conversation(page)
    return page


def test_the_draft_comes_back_after_a_reload_and_is_not_sent(in_conversation: Page, console):
    page = in_conversation
    sent = []
    page.on("request", lambda request: sent.append(request.post_data or "") if "/api/" in request.url else None)
    write_draft(page)

    page.reload()

    expect(reply_box(page)).to_have_value(DRAFT)
    expect(page.locator("#message-count")).to_have_text(f"{len(DRAFT)} / 500")
    assert not any(DRAFT in body for body in sent)

    reply_box(page).fill("")
    assert draft_keys(page) == []
    assert console.errors == []


def test_a_sentence_start_from_the_hint_is_kept(in_conversation: Page, console):
    page = in_conversation
    page.get_by_role("button", name="Stuck? Get a hint").click()
    page.locator(".sq-starter").first.click()
    started = reply_box(page).input_value()
    assert started

    page.reload()

    expect(reply_box(page)).to_have_value(started)
    assert console.errors == []


def test_a_sent_message_leaves_no_draft(in_conversation: Page, console, use_ai):
    page = in_conversation
    use_ai(FIRST_REPLY)
    reply_box(page).fill(FIRST_MESSAGE)
    reply_box(page).press("Enter")
    expect(page.get_by_role("log")).to_contain_text("Nice to meet you, Deniz!")
    assert draft_keys(page) == []

    page.reload()

    expect(page.get_by_role("log")).to_contain_text("Nice to meet you, Deniz!")
    expect(reply_box(page)).to_have_value("")
    assert console.errors == []


def test_a_message_the_server_got_while_the_page_was_left_is_not_offered_again(
    in_conversation: Page, console, game_api, use_ai
):
    page = in_conversation
    page.route(MESSAGE_URL, lambda route: None)
    reply_box(page).fill(SECOND_MESSAGE)
    reply_box(page).press("Enter")
    expect(page.locator("#pending-turn")).to_be_visible()
    # The same message reaches the server, but its answer never reaches this page
    use_ai(SECOND_REPLY)
    game_api.say(SECOND_MESSAGE)

    page.reload()

    expect(page.get_by_role("log")).to_contain_text(SECOND_MESSAGE)
    expect(reply_box(page)).to_have_value("")
    assert draft_keys(page) == []


def test_the_last_message_typed_again_but_not_sent_is_kept(in_conversation: Page, console, use_ai):
    page = in_conversation
    use_ai(SECOND_REPLY)
    reply_box(page).fill(SECOND_MESSAGE)
    reply_box(page).press("Enter")
    expect(page.get_by_role("log")).to_contain_text("That sounds healthy!")
    reply_box(page).fill(SECOND_MESSAGE)

    page.reload()

    expect(reply_box(page)).to_have_value(SECOND_MESSAGE)
    assert console.errors == []


@pytest.mark.parametrize("status", [401, 429])
def test_a_refused_message_keeps_the_draft(in_conversation: Page, console, status):
    page = in_conversation
    page.route(MESSAGE_URL, lambda route: route.fulfill(status=status, json={"detail": "Not now."}))
    reply_box(page).fill(DRAFT)
    reply_box(page).press("Enter")
    if status == 401:
        expect(page).to_have_url(re.compile(r"/pages/login\.html\?next=.+&expired=1$"))
        expect(page.get_by_text("Your session ended. Log in to continue where you left off.")).to_be_visible()
        page.get_by_label("Email").fill("player@example.com")
        page.get_by_label("Password", exact=True).fill(PASSWORD)
        page.get_by_role("button", name="Log in").click()
    else:
        expect(page.locator("#dialogue-alert")).to_have_text("Not now.")
        page.reload()

    expect(reply_box(page)).to_have_value(DRAFT)
    assert console.errors == []


def test_write_it_correctly_still_counts_as_practice_after_a_reload(
    in_conversation: Page, console, use_ai, browser_database
):
    page = in_conversation
    use_ai(FIRST_REPLY, SECOND_REPLY)
    reply_box(page).fill(FIRST_MESSAGE)
    reply_box(page).press("Enter")
    page.get_by_role("button", name="Write it correctly").click()
    corrected = reply_box(page).input_value()

    page.reload()
    expect(reply_box(page)).to_have_value(corrected)
    reply_box(page).press("Enter")

    expect(page.get_by_text("Practice · not counted in your scores")).to_be_visible()
    with browser_database.connect() as connection:
        rows = connection.execute(DialogueMessage.__table__.select().where(DialogueMessage.practice)).fetchall()
    assert len(rows) == 1
    assert console.errors == []


def test_an_ended_session_keeps_the_draft(in_conversation: Page, console):
    page = in_conversation
    write_draft(page)
    page.evaluate(
        """() => {
            const session = JSON.parse(localStorage.getItem("speakquest.session"));
            localStorage.setItem("speakquest.session", JSON.stringify({ ...session, tokenExpiresAt: 0 }));
        }"""
    )

    page.reload()
    expect(page).to_have_url(re.compile(r"expired=1$"))
    page.get_by_label("Email").fill("player@example.com")
    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.get_by_role("button", name="Log in").click()

    expect(reply_box(page)).to_have_value(DRAFT)
    assert console.errors == []


def test_logging_out_removes_the_draft(in_conversation: Page, console):
    page = in_conversation
    write_draft(page)

    page.get_by_role("button", name="Log out").click()

    expect(page.get_by_role("button", name="Log out")).to_have_count(0)
    assert draft_keys(page) == []
    assert console.errors == []


def test_another_player_does_not_see_the_draft(in_conversation: Page, console, live_server):
    page = in_conversation
    write_draft(page)
    other = GameApi(live_server, "other@example.com")
    other.register_with_character("Ece")
    other.start("meet_your_neighbor")
    other.http.close()
    # The first player's session ends without a log out, so their draft stays behind
    page.evaluate("localStorage.removeItem('speakquest.session')")

    log_in(page, "other@example.com")
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    open_conversation(page)

    expect(reply_box(page)).to_have_value("")
    assert len(draft_keys(page)) == 1
    assert console.errors == []


def test_completing_the_quest_removes_the_draft(in_conversation: Page, console, game_api, use_ai):
    page = in_conversation
    use_ai(all_goals_reply("meet_your_neighbor"))
    reply_box(page).fill("Hello, nice to meet you.")
    reply_box(page).press("Enter")
    complete = page.locator("#complete-box").get_by_role("button", name="Complete quest")
    decision = page.locator("#decision-panel button").first
    expect(complete.or_(page.locator("#decision-note"))).to_be_visible()
    if not complete.is_visible():
        decision.click()
    write_draft(page)

    complete.click()

    expect(page.locator("#result-box")).to_be_visible()
    assert draft_keys(page) == []
    assert console.errors == []


@pytest.mark.parametrize("dialog_button", ["Reset game progress", "Delete account"])
def test_throwing_the_game_away_removes_the_draft(in_conversation: Page, console, dialog_button):
    page = in_conversation
    write_draft(page)
    page.goto("/pages/profile.html")

    page.get_by_role("button", name=dialog_button).click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("checkbox").check()
    if dialog_button == "Delete account":
        dialog.get_by_label("Current password").fill(PASSWORD)
        dialog.get_by_role("button", name="Delete my account").click()
        expect(page.get_by_role("button", name="Log out")).to_have_count(0)
    else:
        dialog.get_by_role("button", name=re.compile("Reset")).click()
        expect(page.get_by_text("Your game progress was reset.")).to_be_visible()

    assert draft_keys(page) == []
    assert console.errors == []


def test_without_storage_for_drafts_the_page_works_as_before(in_conversation: Page, console, use_ai):
    page = in_conversation
    page.add_init_script(
        """for (const name of ["getItem", "setItem", "removeItem"]) {
            const original = Storage.prototype[name];
            Storage.prototype[name] = function (key, ...rest) {
                if (key.startsWith("speakquest.draft.")) throw new DOMException("blocked", "SecurityError");
                return original.call(this, key, ...rest);
            };
        }"""
    )
    page.reload()
    use_ai(FIRST_REPLY)

    reply_box(page).fill(FIRST_MESSAGE)
    reply_box(page).press("Enter")

    expect(page.get_by_role("log")).to_contain_text("Nice to meet you, Deniz!")
    expect(reply_box(page)).to_have_value("")
    assert console.errors == []
