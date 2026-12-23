"""Browser tests for how the pages look to players at different points of the story (#184): the
menu, the map labels, the chat buttons, and the left pages of the dashboard and the journal."""

import json
import re

import pytest
from playwright.sync_api import Page, expect

from app.core.config import Settings
from app.routers import demo as demo_router
from tests.browser.game import FIRST_MESSAGE, FIRST_REPLY, SECOND_MESSAGE, SECOND_REPLY, all_goals_reply, log_in
from tests.browser.test_demo_login import seed_demo

pytestmark = pytest.mark.browser

EMAIL = "player@example.com"
NEW, MIDWAY, FINISHED = "Elif", "Ayşe", "Burak"
PHONE, TABLET, DESKTOP = 360, 768, 1280

# The pages of the game a player can open from a link without anything in the address
PAGES = ("dashboard", "map", "chat", "journal", "progress", "errors", "report", "review", "dictation", "reading", "ending", "profile")

# The free space on each side of every text in a map label, in the map's own units
LABEL_SPACE = """() => [...document.querySelectorAll('.sq-place-label')].flatMap((label) => {
    const box = label.querySelector('rect').getBBox();
    return [...label.querySelectorAll('text')].map((text) => {
        const line = text.getBBox();
        return [text.textContent, Math.min(line.x - box.x, box.x + box.width - line.x - line.width)];
    });
})"""

# How many lines of text each button of the list takes
BUTTON_LINES = """(list) => [...list.querySelectorAll('button')].map((button) => {
    const range = document.createRange();
    range.selectNodeContents(button);
    return new Set([...range.getClientRects()].map((line) => Math.round(line.top))).size;
})"""


@pytest.fixture
def play_as(page: Page, monkeypatch):
    """play_as(name): opens the game as one of the demo players on the login page."""
    monkeypatch.setattr(demo_router, "get_settings", lambda: Settings(demo_mode=True))
    seed_demo()

    def open_game(name: str) -> None:
        page.goto("/pages/login.html")
        page.get_by_role("button", name=re.compile(f"^{name} ·")).click()
        # "Good to see you, Burak", or only the name next to a new player's "Welcome to London"
        expect(page.locator("#player-name")).to_contain_text(name)

    return open_game


def section(page: Page, heading: str):
    return page.locator("section", has=page.get_by_role("heading", name=heading, exact=True))


def width(page: Page, pixels: int) -> None:
    page.set_viewport_size({"width": pixels, "height": 800})


# --- the menu ---------------------------------------------------------------------------------


def test_free_chat_opens_from_the_menu(page: Page, console, play_as):
    play_as(FINISHED)
    menu = page.get_by_role("navigation", name="Main")

    menu.get_by_role("link", name="Chat", exact=True).click()

    expect(page).to_have_url(re.compile(r"/pages/chat\.html$"))
    expect(page.get_by_role("heading", name="Start a chat")).to_be_visible()
    expect(menu.locator("[aria-current=page]")).to_have_text("Chat")
    assert console.errors == []


def test_a_player_who_met_nobody_yet_is_told_how_to_start_chatting(page: Page, console, play_as):
    play_as(NEW)

    page.get_by_role("navigation", name="Main").get_by_role("link", name="Chat", exact=True).click()

    expect(page.locator("#start-blocked")).to_be_visible()
    expect(page.get_by_role("button", name="Start a chat")).to_have_count(0)
    assert console.errors == []


def test_the_menu_stays_on_one_line_on_a_small_desktop(page: Page, console, play_as):
    play_as(MIDWAY)
    width(page, 992)

    links = page.get_by_role("navigation", name="Main").locator(".nav-link")

    expect(links).to_have_count(7)
    assert len({round(link.bounding_box()["y"]) for link in links.all()}) == 1
    assert console.errors == []


# --- the map ----------------------------------------------------------------------------------


@pytest.mark.parametrize("pixels", [PHONE, TABLET, DESKTOP])
def test_every_map_label_fits_its_box(page: Page, console, play_as, pixels):
    play_as(MIDWAY)
    width(page, pixels)
    page.goto("/pages/map.html")
    expect(page.locator("[data-place-status]", has_text="Loading")).to_have_count(0)
    page.evaluate("document.fonts.ready.then(() => true)")

    spaces = page.evaluate(LABEL_SPACE)

    assert len(spaces) == 8
    assert [text for text, space in spaces if space < 8] == []
    assert console.errors == []


# The height of every text on the map as the player sees it, in pixels
TEXT_SIZES = """() => {
    const map = document.querySelector('.sq-map');
    const scale = map.getBoundingClientRect().width / map.viewBox.baseVal.width;
    return [...map.querySelectorAll('text')].map((text) => parseFloat(getComputedStyle(text).fontSize) * scale);
}"""


@pytest.mark.parametrize("pixels", [PHONE, 992])
def test_the_map_can_be_read_and_the_page_never_scrolls_sideways(page: Page, console, play_as, pixels):
    play_as(MIDWAY)
    width(page, pixels)
    page.goto("/pages/map.html")
    expect(page.locator("[data-place-status]", has_text="Loading")).to_have_count(0)

    assert min(page.evaluate(TEXT_SIZES)) >= 12
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    assert console.errors == []


# --- windows over the page --------------------------------------------------------------------


def test_the_page_behind_a_rule_does_not_scroll(page: Page, console, play_as):
    play_as(MIDWAY)
    page.goto("/pages/progress.html")
    rule = page.get_by_role("button", name=re.compile("^See the rule")).first
    rule.click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    before = page.evaluate("window.scrollY")

    page.mouse.move(5, 400)
    page.mouse.wheel(0, 600)
    page.wait_for_timeout(300)
    assert page.evaluate("window.scrollY") == before

    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    page.evaluate("window.scrollTo(0, 0)")
    page.mouse.wheel(0, 600)
    # Not wait_for_function: when it has to wait, the page's CSP refuses its eval
    for _ in range(50):
        if page.evaluate("window.scrollY") > 0:
            break
        page.wait_for_timeout(100)
    assert page.evaluate("window.scrollY") > 0
    assert console.errors == []


# --- the chat page ----------------------------------------------------------------------------


def test_during_a_quest_the_chat_page_leads_back_to_it(page: Page, console, play_as):
    play_as("Ayşe")
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Chat").click()

    expect(page.get_by_text("Finish your current quest before starting a chat.")).to_be_visible()
    expect(page.get_by_text("Choose someone to start a chat")).to_have_count(0)
    page.get_by_role("link", name="Continue quest").click()

    expect(page).to_have_url(re.compile(r"/pages/dialogue\.html$"))
    expect(page.get_by_role("heading", name="A Walk to the Market")).to_be_visible()
    assert console.errors == []


def test_a_click_on_an_empty_spot_does_not_frame_the_page(page: Page, console, play_as):
    play_as("Ayşe")
    page.goto("/pages/chat.html")
    expect(page.get_by_role("heading", name="Your chats")).to_be_visible()
    page.locator("main").click(position={"x": 2, "y": 2})
    page.keyboard.press("Shift")

    assert page.evaluate("document.activeElement.tagName") == "MAIN"
    assert page.locator("main").evaluate("main => getComputedStyle(main).outlineStyle") == "none"
    assert console.errors == []


@pytest.mark.parametrize("pixels", [PHONE, DESKTOP])
def test_the_chat_buttons_stay_on_one_line(page: Page, console, play_as, pixels):
    play_as(FINISHED)
    width(page, pixels)
    page.goto("/pages/chat.html")
    people = page.locator("#partner-list")
    expect(people.get_by_role("button")).to_have_count(4)

    assert people.evaluate(BUTTON_LINES) == [1, 1, 1, 1]
    # The place is not repeated after a role that names it
    expect(people.get_by_text("Hiring manager at Bright Path Travel", exact=False)).to_have_text(
        "Olivia · Hiring manager at Bright Path Travel"
    )
    assert console.errors == []


# --- the dashboard ----------------------------------------------------------------------------


def test_the_dashboard_of_a_finished_story_says_what_to_do_now(page: Page, console, play_as):
    play_as(FINISHED)

    story = section(page, "Your story")
    expect(story.get_by_text("Your story has ended")).to_be_visible()
    expect(story.get_by_role("link", name="See how your story ended")).to_be_visible()
    expect(page.get_by_role("heading", name="Active quest")).to_have_count(0)
    # The journal has every quest, so the dashboard keeps to the last five
    expect(page.locator("#completed-list li")).to_have_count(5)
    expect(page.get_by_role("link", name="See all 10 in the quest journal")).to_be_visible()

    story.get_by_role("link", name="Chat with the people you met").click()
    expect(page).to_have_url(re.compile(r"/pages/chat\.html$"))
    assert console.errors == []


def test_the_dashboard_names_the_quest_the_player_is_in(page: Page, console, play_as):
    play_as(MIDWAY)

    expect(section(page, "Active quest").get_by_role("link", name="Continue quest")).to_be_visible()
    expect(page.locator("#completed-list li")).to_have_count(3)
    expect(page.locator("#completed-all")).to_be_hidden()
    assert console.errors == []


@pytest.mark.parametrize("player", [NEW, MIDWAY, FINISHED])
def test_the_left_page_of_the_dashboard_is_not_left_empty(page: Page, console, play_as, player):
    width(page, DESKTOP)
    play_as(player)
    left = page.locator(".sq-book-left")
    expect(left.get_by_role("heading", name="Review")).to_be_visible()
    expect(left.get_by_role("heading", name="Your streak")).to_be_visible()

    filled = left.evaluate(
        """(left) => {
            const page = left.getBoundingClientRect();
            return (left.lastElementChild.getBoundingClientRect().bottom - page.top) / page.height;
        }"""
    )

    assert filled > 0.6
    assert console.errors == []


# --- the journal ------------------------------------------------------------------------------


def test_the_journal_lists_the_choices_of_a_story_in_progress(page: Page, console, play_as):
    play_as(MIDWAY)
    page.goto("/pages/journal.html")

    choices = section(page, "Your choices").get_by_role("listitem")
    expect(choices).to_have_text(
        [
            re.compile("Meet Your Neighbour.*Help Alex carry the boxes upstairs"),
            re.compile("Morning at the Café.*watch the backpack"),
        ]
    )
    assert console.errors == []


def test_the_journal_lists_every_choice_of_a_finished_story(page: Page, console, play_as):
    play_as(FINISHED)
    page.goto("/pages/journal.html")

    choices = section(page, "Your choices").get_by_role("listitem")
    expect(choices).to_have_count(5)
    expect(choices.last).to_contain_text("The River Festival")
    assert console.errors == []


def test_without_a_choice_the_journal_has_no_empty_section(page: Page, console, play_as):
    play_as(NEW)
    with page.expect_response("**/api/quests"):
        page.goto("/pages/journal.html")

    expect(page.get_by_role("heading", name="Contents")).to_be_visible()
    expect(page.locator("#journal-choices")).to_be_hidden()
    assert console.errors == []


def test_the_journal_works_when_the_choices_cannot_be_loaded(page: Page, game_api, use_ai):
    game_api.register_with_character()
    use_ai(all_goals_reply("meet_your_neighbor"))
    game_api.finish("meet_your_neighbor", ("help_alex_move", "help"))
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    page.route(
        "**/api/story/decisions/*",
        lambda route: route.fulfill(status=503, content_type="application/json", body=json.dumps({"detail": "Busy"})),
    )

    with page.expect_response("**/api/story/decisions/*"):
        page.goto("/pages/journal.html")

    expect(page.get_by_role("heading", name="Contents")).to_be_visible()
    expect(page.locator("#journal-choices")).to_be_hidden()
    expect(page.locator("#journal-alert")).to_be_hidden()


def test_the_contents_stay_in_view_while_the_chapters_scroll(page: Page, console, play_as):
    width(page, DESKTOP)
    play_as(FINISHED)
    page.goto("/pages/journal.html")
    expect(section(page, "Your choices")).to_be_visible()

    page.get_by_role("link", name=re.compile("^Chapter 4")).click()

    expect(page.get_by_role("heading", name="Chapter 4 · The River Festival")).to_be_in_viewport()
    expect(page.get_by_role("link", name=re.compile("^Chapter 1"))).to_be_in_viewport()
    assert console.errors == []


# --- the dialogue -----------------------------------------------------------------------------


@pytest.fixture
def new_quest(page: Page, game_api):
    """new_quest(pixels): the first quest, just opened, without the guide."""

    def open_quest(pixels: int) -> None:
        width(page, pixels)
        game_api.register_with_character()
        game_api.start("meet_your_neighbor")
        log_in(page, EMAIL)
        page.get_by_role("link", name="Continue quest").click()
        page.get_by_role("button", name="Skip the guide").click()

    return open_quest


def top(page: Page, selector: str) -> float:
    return page.locator(selector).bounding_box()["y"]


def test_a_new_quest_shows_the_reply_box_without_scrolling(page: Page, console, new_quest):
    new_quest(DESKTOP)

    expect(page.get_by_role("log").get_by_text("You must be the new neighbour")).to_be_in_viewport()
    expect(page.get_by_role("button", name="Send")).to_be_in_viewport(ratio=1)
    # The words and the voice settings stay on the left page, under the goals
    assert top(page, "#culture-panel") > top(page, "#quest-panel")
    assert page.locator("#culture-panel").bounding_box()["x"] < page.locator("#conversation").bounding_box()["x"]
    assert console.errors == []


def test_on_a_phone_the_conversation_comes_before_the_settings(page: Page, console, new_quest):
    new_quest(PHONE)

    order = ["#quest-panel", "#conversation", "#message-form", "#culture-panel", "#voice-panel"]

    assert [top(page, part) for part in order] == sorted(top(page, part) for part in order)
    assert console.errors == []


@pytest.mark.parametrize("pixels", [PHONE, DESKTOP])
def test_after_a_reply_the_player_can_answer_without_scrolling(page: Page, console, new_quest, use_ai, pixels):
    new_quest(pixels)
    use_ai(FIRST_REPLY, SECOND_REPLY)
    reply = page.get_by_label("Your reply")

    for message, answer in ((FIRST_MESSAGE, "Nice to meet you, Deniz!"), (SECOND_MESSAGE, "That sounds healthy!")):
        reply.fill(message)
        reply.press("Enter")
        expect(page.get_by_role("log").get_by_text(answer)).to_be_in_viewport()
        expect(page.get_by_role("button", name="Send")).to_be_in_viewport(ratio=1)
    assert console.errors == []


def test_a_new_badge_does_not_cover_the_reply_box(page: Page, console, new_quest, use_ai):
    new_quest(PHONE)
    use_ai(FIRST_REPLY)
    page.get_by_label("Your reply").fill(FIRST_MESSAGE)
    page.get_by_label("Your reply").press("Enter")
    notice = page.locator(".toast", has_text="New badge: First Words")
    expect(notice).to_be_visible()
    expect(page.get_by_role("button", name="Send")).to_be_in_viewport(ratio=1)

    box = notice.bounding_box()

    assert box["y"] + box["height"] < top(page, "#message-form")
    assert console.errors == []


# --- every page -------------------------------------------------------------------------------


@pytest.mark.parametrize("player", [NEW, MIDWAY, FINISHED])
def test_no_page_is_wider_than_a_phone(page: Page, console, play_as, player):
    play_as(player)
    width(page, PHONE)
    too_wide = []
    for name in PAGES:
        page.goto(f"/pages/{name}.html")
        page.wait_for_load_state("networkidle")
        if page.evaluate("document.documentElement.scrollWidth > window.innerWidth"):
            too_wide.append(name)

    assert too_wide == []
    assert console.errors == []


# --- the keyboard focus -----------------------------------------------------------------------

INK, PEN = "rgb(30, 42, 71)", "rgb(36, 64, 142)"

# How well the text of a field stands out from the field itself (WCAG contrast ratio)
TEXT_CONTRAST = """(field) => {
    const light = (colour) => {
        const [r, g, b] = colour.match(/[0-9.]+/g).slice(0, 3).map((part) => {
            const c = part / 255;
            return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
        });
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const style = getComputedStyle(field);
    const [dark, bright] = [light(style.color), light(style.backgroundColor)].sort((a, b) => a - b);
    return (bright + 0.05) / (dark + 0.05);
}"""


def expect_focus_ring(control) -> None:
    """The game's own ring, not the browser's or Bootstrap's."""
    expect(control).to_be_focused()
    expect(control).to_have_css("outline", f"{PEN} solid 3px")
    expect(control).to_have_css("box-shadow", "none")


def test_a_field_stays_readable_while_the_player_types(page: Page, console):
    page.goto("/pages/login.html")

    for label in ("Email", "Password"):
        field = page.get_by_label(label, exact=True)
        field.click()

        expect_focus_ring(field)
        assert field.evaluate(TEXT_CONTRAST) >= 4.5
    assert console.errors == []


def test_every_kind_of_control_shows_the_same_focus_ring(page: Page, console, play_as):
    play_as(NEW)
    page.goto("/pages/profile.html")
    level = page.get_by_label("English level")
    expect(level).to_be_visible()

    # From here on with the keyboard: a button shows the ring only then
    page.keyboard.press("Tab")
    level.focus()
    expect_focus_ring(level)
    assert level.evaluate(TEXT_CONTRAST) >= 4.5

    page.get_by_role("button", name="Reset game progress").focus()
    expect_focus_ring(page.get_by_role("button", name="Reset game progress"))
    page.keyboard.press("Enter")
    window = page.get_by_role("dialog")
    expect(window).to_be_visible()

    close = window.get_by_role("button", name="Close")
    close.focus()
    expect_focus_ring(close)
    expect(close).to_have_css("background-color", "rgba(0, 0, 0, 0)")

    # A ticked box is in ink with and without the focus (#184)
    box = window.get_by_role("checkbox")
    box.focus()
    page.keyboard.press("Space")
    expect(box).to_be_checked()
    expect_focus_ring(box)
    expect(box).to_have_css("background-color", INK)
    close.focus()
    expect(box).to_have_css("background-color", INK)
    assert console.errors == []
