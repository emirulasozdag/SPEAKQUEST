"""While the reply is on its way (#129): the player's line shows at once with "Alex is writing…", and
is replaced by the real turn or taken away. The request is held in the browser, so the waiting state
stays long enough to look at."""

import re

import pytest
from playwright.sync_api import Page, Route, expect

from app.services.ai.client import AiError
from tests.browser.game import FIRST_MESSAGE, FIRST_REPLY, SECOND_MESSAGE, SECOND_REPLY, log_in

pytestmark = pytest.mark.browser

MESSAGE_URL = "**/api/dialogue/message"


@pytest.fixture
def in_conversation(page: Page, game_api):
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    log_in(page, "player@example.com")
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    # Before the page that sets the timer is loaded, so the test can move the time forward
    page.clock.install()
    page.get_by_role("link", name="Open conversation").click()
    expect(page.get_by_role("heading", name="Meet Your Neighbour")).to_be_visible()
    return page


def send_and_hold(page: Page) -> list[Route]:
    held: list[Route] = []
    page.route(MESSAGE_URL, lambda route: held.append(route))
    page.get_by_label("Your reply").fill(FIRST_MESSAGE)
    page.get_by_label("Your reply").press("Enter")
    expect(page.locator("#pending-turn")).to_be_visible()
    return held


def expect_nothing_pending(page: Page) -> None:
    expect(page.locator("#pending-turn")).to_be_hidden()
    expect(page.locator("#pending-turn > *")).to_have_count(0)
    expect(page.locator("#typing-status")).to_have_text("")


def test_the_line_shows_at_once_and_the_real_turn_replaces_it(in_conversation: Page, console, use_ai):
    page = in_conversation
    use_ai(FIRST_REPLY)
    lines = page.locator(".sq-bubble-player")

    held = send_and_hold(page)

    pending = page.locator("#pending-turn")
    expect(pending.locator(".sq-bubble-player")).to_have_text(FIRST_MESSAGE)
    expect(pending.get_by_text("Alex is writing…")).to_be_visible()
    expect(pending.locator("img.sq-portrait")).to_be_visible()
    # Announced once: by the status line, not by the log or the indicator itself
    expect(page.locator("#typing-status")).to_have_text("Alex is writing…")
    expect(pending.locator(".sq-bubble-row")).to_have_attribute("aria-hidden", "true")
    expect(page.get_by_role("log")).not_to_contain_text(FIRST_MESSAGE)

    page.clock.fast_forward(8000)
    expect(pending.get_by_text("Still thinking…")).to_be_visible()
    expect(page.locator("#typing-status")).to_have_text("Alex is writing…")

    held[0].continue_()

    expect(page.get_by_role("log").get_by_text("Nice to meet you, Deniz!")).to_be_visible()
    expect_nothing_pending(page)
    expect(lines).to_have_count(1)
    expect(lines.locator(".sq-pencil")).to_have_count(1)
    assert console.errors == []


def test_without_the_ai_the_line_is_taken_back_and_the_text_is_kept(in_conversation: Page, console, use_ai):
    page = in_conversation
    use_ai(AiError("auth"))

    held = send_and_hold(page)
    held[0].continue_()

    expect(page.locator("#retry-box")).to_be_visible()
    expect_nothing_pending(page)
    expect(page.locator(".sq-bubble-player")).to_have_count(0)
    expect(page.get_by_label("Your reply")).to_have_value(FIRST_MESSAGE)
    assert console.errors == []


@pytest.mark.parametrize(
    ("status", "detail"),
    [(409, "You have no active quest."), (429, "Too many messages. Wait a moment and try again.")],
)
def test_a_rejected_message_leaves_no_line_behind(in_conversation: Page, console, status, detail):
    page = in_conversation

    held = send_and_hold(page)
    held[0].fulfill(status=status, json={"detail": detail})

    expect(page.locator("#dialogue-alert")).to_have_text(detail)
    expect_nothing_pending(page)
    expect(page.locator(".sq-bubble-player")).to_have_count(0)
    expect(page.get_by_label("Your reply")).to_have_value(FIRST_MESSAGE)
    assert console.errors == []


def test_a_reload_while_waiting_forgets_the_unconfirmed_line(in_conversation: Page, console):
    page = in_conversation
    send_and_hold(page)

    page.reload()

    expect(page.get_by_role("heading", name="Meet Your Neighbour")).to_be_visible()
    expect_nothing_pending(page)
    expect(page.locator(".sq-bubble-player")).to_have_count(0)


@pytest.mark.parametrize(("motion", "animation"), [("no-preference", "sq-typing"), ("reduce", "none")])
def test_the_indicator_stands_still_with_reduced_motion(in_conversation: Page, motion, animation):
    page = in_conversation
    page.emulate_media(reduced_motion=motion)

    send_and_hold(page)

    expect(page.locator(".sq-typing-dots span").first).to_have_css("animation-name", animation)


def test_a_long_page_scrolls_back_to_show_the_line_and_the_indicator(in_conversation: Page):
    # On a desktop the reply box sits far below a short conversation
    page = in_conversation
    page.set_viewport_size({"width": 1280, "height": 800})
    page.route(MESSAGE_URL, lambda route: None)
    reply = page.get_by_label("Your reply")
    reply.click()
    reply.press_sequentially(FIRST_MESSAGE)

    reply.press("Enter")

    pending = page.locator("#pending-turn")
    expect(pending.locator(".sq-bubble-player")).to_be_in_viewport(ratio=0.9)
    expect(pending.locator(".sq-bubble-row")).to_be_in_viewport(ratio=0.9)


def send_by_button_from_a_desktop(page: Page) -> list[Route]:
    """Pressing Send moves the focus off the reply box, unlike Enter."""
    page.set_viewport_size({"width": 1280, "height": 800})
    held: list[Route] = []
    page.route(MESSAGE_URL, lambda route: held.append(route))
    reply = page.get_by_label("Your reply")
    reply.click()
    reply.press_sequentially(FIRST_MESSAGE)
    page.get_by_role("button", name="Send").click()
    expect(page.locator("#pending-turn .sq-bubble-player")).to_be_in_viewport(ratio=0.9)
    return held


def test_the_answer_stays_in_view_after_pressing_send(in_conversation: Page, console, use_ai):
    page = in_conversation
    use_ai(FIRST_REPLY)

    send_by_button_from_a_desktop(page)[0].continue_()

    answer = page.locator("#conversation .sq-bubble-row").last
    expect(answer).to_contain_text("Nice to meet you, Deniz!")
    expect(page.get_by_label("Your reply")).to_be_focused()
    # Focusing and scrolling happen together; look once the scrolling has ended
    page.wait_for_timeout(1000)
    expect(answer).to_be_in_viewport(ratio=0.9)
    assert console.errors == []


@pytest.mark.parametrize(("status", "shown"), [(200, "#retry-box"), (429, "#dialogue-alert")])
def test_a_failure_is_in_view_after_waiting(in_conversation: Page, console, status, shown):
    page = in_conversation
    held = send_by_button_from_a_desktop(page)

    body = {"status": "ai_unavailable", "ai_problem": "busy"} if status == 200 else {"detail": "Too many messages."}
    held[0].fulfill(status=status, json=body)

    expect(page.locator(shown)).to_be_visible()
    page.wait_for_timeout(1000)
    expect(page.locator(shown)).to_be_in_viewport(ratio=0.9)
    assert console.errors == []


def test_nothing_writes_into_the_reply_box_while_waiting(in_conversation: Page, console, use_ai):
    page = in_conversation
    use_ai(FIRST_REPLY, SECOND_REPLY)
    reply = page.get_by_label("Your reply")
    reply.fill(FIRST_MESSAGE)
    reply.press("Enter")
    rewrite = page.get_by_role("button", name="Write it correctly")
    expect(rewrite).to_be_enabled()
    page.get_by_role("button", name="Stuck? Get a hint").click()
    starter = page.locator(".sq-starter").first

    held: list[Route] = []
    page.route(MESSAGE_URL, lambda route: held.append(route))
    reply.fill(SECOND_MESSAGE)
    reply.press("Enter")

    expect(rewrite).to_be_disabled()
    expect(starter).to_be_disabled()
    held[0].continue_()
    expect(page.get_by_role("log")).to_contain_text("That sounds healthy!")
    expect(rewrite).to_be_enabled()
    expect(starter).to_be_enabled()
    assert console.errors == []
