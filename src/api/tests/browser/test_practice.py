"""Browser smoke tests for the Practice page (#177), the exercise workshop.

Like test_game_flow.py: the real frontend against the real API, and every test ends with no
JavaScript error, no unexpected console error and no 5xx answer. The right answers come from the
exercise files, as the page itself never has them.
"""

import json
import re

import pytest
from playwright.sync_api import Locator, Page, Route, expect

from app.content.exercise_bank import ExerciseBank, MatchExercise, MatchPair, load_exercises
from app.engines.exercises import PAIR_MARK
from app.services import exercises as exercise_service
from tests.browser.conftest import Console
from tests.browser.game import FIRST_MESSAGE, FIRST_REPLY, PASSWORD, GameApi, log_in
from tests.browser.test_page_return import FROM_MEMORY, is_old, mark
from tests.browser.test_player_pages import EMAIL, logged_in

pytestmark = pytest.mark.browser

BANK = load_exercises()
BY_ID = {exercise.id: exercise for exercise in BANK.by_key.values()}
KINDS = ("choice", "gap", "order", "fix", "match")
PHONE = {"width": 360, "height": 740}
ANSWERS = "**/api/exercises/rounds/*/answers"
FINISH = "**/api/exercises/rounds/*/finish"
OPTIONS = "**/api/exercises/options"
NOT_SURE = "We could not find out whether your answer arrived. It is still here: press Check to send it again."


def open_round(game_api, level: str = "A2") -> dict:
    """A round started through the API; the page opens it."""
    return game_api.call("POST", "/exercises/rounds", json={"category": "present_simple", "level": level}).json()


def round_with(game_api, *kinds: str) -> dict:
    """A round with every one of these kinds. The server picks ten of them, so it can need a few."""
    for _ in range(30):
        data = open_round(game_api)
        if set(kinds) <= {exercise["type"] for exercise in data["exercises"]}:
            return data
        game_api.call("POST", f"/exercises/rounds/{data['id']}/finish")
    raise AssertionError(f"no round with {kinds}")


def answer_by_api(game_api, data: dict, exercise: dict, right: bool = True) -> dict:
    body = {"exercise_id": exercise["id"], "answer": BY_ID[exercise["id"]].answer if right else "zzz"}
    return game_api.call("POST", f"/exercises/rounds/{data['id']}/answers", json=body).json()


def leave_only(game_api, data: dict, kind: str) -> dict:
    """Answers every question but the first of this kind, so the page opens on that one."""
    left = next(exercise for exercise in data["exercises"] if exercise["type"] == kind)
    for exercise in data["exercises"]:
        if exercise is not left:
            answer_by_api(game_api, data, exercise)
    return left


def round_of(game_api, monkeypatch, exercises: list) -> dict:
    """A round of exactly these exercises."""
    keys = [exercise.key for exercise in exercises]
    with monkeypatch.context() as patch:
        patch.setattr(exercise_service, "pick_round", lambda *args: keys)
        return open_round(game_api)


def matches(level: str = "A2") -> list[MatchExercise]:
    return [exercise for exercise in BANK.sets["present_simple", level] if isinstance(exercise, MatchExercise)]


def no_wider_than_the_screen(page: Page) -> bool:
    return page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")


def open_practice(page: Page) -> None:
    logged_in(page)
    page.goto("/pages/practice.html")


def open_on(page: Page, game_api, kind: str) -> dict:
    """The page, open on the last question of a round; it is of this kind."""
    game_api.register_with_character()
    exercise = leave_only(game_api, round_with(game_api, kind), kind)
    open_practice(page)
    expect(page.locator("#practice-card")).to_be_visible()
    return exercise


def answer_anything(page: Page, exercise: dict) -> None:
    if exercise["type"] == "choice":
        page.get_by_role("radio").first.check()
    elif exercise["type"] == "order":
        for place in range(len(exercise["words"])):
            page.locator(f"#order-words button[data-place='{place}']").click()
    elif exercise["type"] == "match":
        for place in range(len(exercise["partners"])):
            page.locator(f"#match-partners button[data-place='{place}']").click()
    else:
        page.locator("#answer-text").fill("something")
    page.get_by_role("button", name="Check").click()


def tab_to(page: Page, target: Locator) -> None:
    """Moves the focus there as a player without a mouse does, with Tab or Shift+Tab only."""
    ahead = "(element) => Boolean(document.activeElement.compareDocumentPosition(element) & 4)"
    key = "Tab" if target.evaluate(ahead) else "Shift+Tab"
    for _ in range(60):
        if target.evaluate("(element) => element === document.activeElement"):
            return
        page.keyboard.press(key)
    raise AssertionError(f"{key} does not reach {target}")


def expect_error(page: Page, message: str | re.Pattern) -> None:
    """Under the answer, and where a screen reader hears it."""
    expect(page.locator("#answer-error")).to_have_text(message)
    expect(page.locator("#answer-error")).to_be_visible()
    expect(page.locator("#practice-news")).to_have_text(message)


def kept_answers(page: Page) -> list[str]:
    return page.evaluate("Object.keys(localStorage).filter((key) => key.startsWith('speakquest.draft.'))")


def hold(page: Page, address: str) -> list[Route]:
    """Requests to this address wait in the list until the test lets them go on."""
    held: list[Route] = []
    page.route(address, lambda route: held.append(route))
    return held


def wait_for(page: Page, held: list[Route]) -> Route:
    for _ in range(50):
        if held:
            return held[0]
        page.wait_for_timeout(100)
    raise AssertionError("nothing was sent")


def other_player(live_server) -> GameApi:
    other = GameApi(live_server, "other@example.com")
    other.register_with_character(name="Ece")
    return other


def places_in_order(exercise: dict) -> list[int]:
    """Which of the shown words come first, second, ... in the right sentence."""
    words = [word.strip(".,!?;:\"()").lower() for word in BY_ID[exercise["id"]].answer.split()]
    shown = [word.lower() for word in exercise["words"]]
    places: list[int] = []
    for word in words:
        places.append(next(at for at, other in enumerate(shown) if other == word and at not in places))
    return places


# --- choosing -----------------------------------------------------------------------------------


def test_the_menu_opens_the_page_with_the_suggestion_chosen(page: Page, console, game_api):
    game_api.register_with_character(level="B1")
    logged_in(page)

    page.get_by_role("navigation").get_by_role("link", name="Practice").click()

    expect(page.get_by_role("heading", name="Choose what to practise")).to_be_visible()
    expect(page.get_by_role("navigation").get_by_role("link", name="Practice")).to_have_attribute("aria-current", "page")
    skills = page.get_by_role("group", name="Skill")
    expect(skills.get_by_role("radio", name="Past Simple Suggested")).to_be_checked()
    expect(page.get_by_role("radio", name=re.compile(r"^B1 Your level"))).to_be_checked()
    expect(skills.locator("input:enabled")).to_have_count(5)

    page.get_by_role("radio", name=re.compile("^A1 35 questions, all new$")).check()
    page.get_by_role("button", name="Start the round").click()

    expect(page.get_by_role("heading", name="Question 1 of 10")).to_be_visible()
    expect(page.get_by_role("heading", name="Past Simple · A1")).to_be_visible()
    assert console.errors == []


@pytest.mark.parametrize("width", [992, 1199])
def test_the_menu_keeps_its_words_whole_next_to_the_server_status(page: Page, console, game_api, width):
    game_api.register_with_character()
    page.route("**/api/health", lambda route: route.fulfill(json={"database": "ok", "database_schema": "outdated"}))
    logged_in(page)
    page.set_viewport_size({"width": width, "height": 700})
    expect(page.get_by_text("Server online, database update needed")).to_be_visible()

    menu = page.get_by_role("navigation", name="Main")
    items = [*menu.locator(".nav-link").all(), menu.get_by_role("button", name="Log out")]

    assert len(items) == 8
    lines = [item.evaluate("(e) => { const r = document.createRange(); r.selectNodeContents(e); return r.getClientRects().length }") for item in items]
    assert lines == [1] * 8
    assert page.evaluate("document.documentElement.scrollWidth - window.innerWidth") <= 0
    assert console.errors == []


def test_practise_next_leads_to_the_exercises(page: Page, console, game_api, use_ai):
    use_ai(FIRST_REPLY)
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    game_api.say(FIRST_MESSAGE)
    logged_in(page)
    page.goto("/pages/progress.html")

    link = page.locator("#target-panel").get_by_role("link", name="Practise with exercises")
    # The skill the player should work on is the one that opens
    expect(link).to_have_attribute("href", "/pages/practice.html?category=present_simple")
    link.click()

    expect(page).to_have_url(re.compile(r"/pages/practice\.html"))
    expect(page.get_by_role("heading", name="Choose what to practise")).to_be_visible()
    expect(page.get_by_role("radio", name=re.compile("^Present Simple"))).to_be_checked()
    assert console.errors == []


def test_a_skill_without_exercises_is_named_and_another_one_is_chosen(page: Page, console, game_api):
    """Every skill has its exercises now, but a new one would open before they are written."""
    game_api.register_with_character()
    logged_in(page)

    def without_vocabulary(route: Route) -> None:
        body = route.fetch().json()
        body["skills"] = [skill for skill in body["skills"] if skill["category"] != "vocabulary_usage"]
        route.fulfill(json=body)

    page.route(OPTIONS, without_vocabulary)

    page.goto("/pages/practice.html?category=vocabulary_usage")

    expect(page.get_by_text("The Vocabulary Usage exercises are not ready yet.")).to_be_visible()
    later = page.get_by_role("radio", name="Vocabulary Usage Exercises are coming later")
    expect(later).to_be_disabled()
    expect(page.get_by_role("radio", name="Present Simple Suggested")).to_be_checked()
    assert console.errors == []


def test_without_a_character_the_page_leads_to_the_character_form(page: Page, console, game_api):
    game_api.register()
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/character\.html$"))

    page.goto("/pages/practice.html")

    expect(page).to_have_url(re.compile(r"/pages/character\.html$"))
    assert console.errors == []


# --- the kinds of question, with the keyboard alone ----------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_each_kind_of_question_is_answered_with_the_keyboard(page: Page, console, game_api, kind):
    game_api.register_with_character()
    exercise = leave_only(game_api, round_with(game_api, kind), kind)
    right = BY_ID[exercise["id"]]
    open_practice(page)
    expect(page.locator("#card-title")).to_have_text(re.compile(r"^Question \d+ of 10$"))

    if kind == "choice":
        # Tab goes into the group, the arrow keys choose
        tab_to(page, page.locator("#answer-fields input").first)
        for _ in range(exercise["options"].index(right.answer)):
            page.keyboard.press("ArrowDown")
        page.keyboard.press("Space")
    elif kind == "order":
        places = places_in_order(exercise)
        # A word put in by mistake is taken out again
        tab_to(page, page.locator(f"#order-words button[data-place='{places[1]}']"))
        page.keyboard.press("Space")
        tab_to(page, page.locator("#order-sentence button"))
        page.keyboard.press("Enter")
        expect(page.locator("#order-sentence button")).to_have_count(0)
        for number, place in enumerate(places, start=1):
            tab_to(page, page.locator(f"#order-words button[data-place='{place}']"))
            page.keyboard.press("Enter")
            expect(page.locator("#order-sentence button")).to_have_count(number)
        # Every word is used: the keyboard is already on Check
        expect(page.get_by_role("button", name="Check")).to_be_focused()
    elif kind == "match":
        places = [exercise["partners"].index(partner) for partner in right.partners]
        lines = page.locator("#match-lines button")
        partner = page.locator("#match-partners button")
        # A partner on the wrong line is taken back, and the line waits for another one
        tab_to(page, partner.nth(places[1]))
        page.keyboard.press("Space")
        tab_to(page, lines.first)
        page.keyboard.press("Enter")
        expect(lines.first).to_have_text("Choose below")
        expect(partner.nth(places[1])).to_be_focused()
        for number, place in enumerate(places):
            tab_to(page, partner.nth(place))
            page.keyboard.press("Enter")
            expect(lines.nth(number)).to_have_text(right.partners[number])
        expect(page.get_by_role("button", name="Check")).to_be_focused()
    else:
        name = "Your answer" if kind == "gap" else f"Write “{right.mistake}” correctly"
        tab_to(page, page.get_by_label(name))
        page.keyboard.type(right.answer)
    page.keyboard.press("Enter")

    result = page.locator("#answer-result")
    expect(result.get_by_text("✓ Right!")).to_be_visible()
    # A screen reader hears it, and goes on from there
    expect(page.get_by_role("status").filter(has_text=re.compile("^Right!$"))).to_have_count(1)
    expect(result).to_be_focused()
    if kind == "match":
        pairs = [f"✓Right: {pair.item} · {pair.partner}" for pair in right.pairs]
        expect(result.locator(".sq-pairs li")).to_have_text(pairs)
    else:
        note = "Your sentence" if kind == "order" else "The whole sentence"
        expect(result.get_by_text(f"{note}: {right.solution}")).to_be_visible()
    expect(result.get_by_text(right.explanation_tr)).to_be_visible()
    expect(result.get_by_role("button", name="See the rule: Present Simple")).to_be_visible()
    tab_to(page, page.get_by_role("button", name="See the result"))
    page.keyboard.press("Enter")
    expect(page.get_by_text("10 of 10 right")).to_be_visible()
    expect(page.get_by_text("Every answer was right. Well done!")).to_be_visible()
    assert console.errors == []


def test_words_are_put_in_and_taken_out_by_touch(browser, live_server, game_api):
    game_api.register_with_character()
    exercise = leave_only(game_api, round_with(game_api, "order"), "order")
    context = browser.new_context(base_url=live_server, viewport=PHONE, has_touch=True, is_mobile=True)
    page = context.new_page()
    console = Console()
    console.watch(page)
    open_practice(page)
    first, second, *others = places_in_order(exercise)

    page.locator(f"#order-words button[data-place='{second}']").tap()
    expect(page.locator("#practice-news")).to_have_text(f"{exercise['words'][second]} is word 1.")
    page.get_by_role("button", name="Check").tap()
    expect_error(page, re.compile(r"^Use every word: \d+ (is|are) left\.$"))

    page.locator("#order-sentence button").tap()
    expect(page.locator("#order-sentence")).to_have_text("Choose the words in the right order.")
    expect(page.locator(f"#order-words button[data-place='{second}']")).to_be_focused()
    page.locator(f"#order-words button[data-place='{first}']").tap()
    page.locator(f"#order-words button[data-place='{second}']").tap()
    expect(page.locator("#order-sentence button")).to_have_text([exercise["words"][first], exercise["words"][second]])
    for place in others:
        page.locator(f"#order-words button[data-place='{place}']").tap()
    page.get_by_role("button", name="Check").tap()
    expect(page.get_by_text("✓ Right!")).to_be_visible()
    assert console.errors == []
    context.close()


def test_pairs_are_made_and_changed_by_touch(browser, live_server, game_api):
    game_api.register_with_character()
    exercise = leave_only(game_api, round_with(game_api, "match"), "match")
    right = BY_ID[exercise["id"]]
    places = [exercise["partners"].index(partner) for partner in right.partners]
    context = browser.new_context(base_url=live_server, viewport=PHONE, has_touch=True, is_mobile=True)
    page = context.new_page()
    console = Console()
    console.watch(page)
    open_practice(page)
    lines, partners = page.locator("#match-lines button"), page.locator("#match-partners button")
    news, count = page.locator("#practice-news"), len(places)

    # The first line is marked; a tap on another one marks that
    expect(lines.first).to_have_attribute("aria-current", "true")
    lines.nth(1).tap()
    expect(news).to_have_text(f"Choose the partner of: {right.items[1]}")
    expect(lines.nth(1)).to_have_attribute("aria-current", "true")
    expect(page.locator("#match-lines [aria-current]")).to_have_count(1)
    partners.nth(places[1]).tap()
    expect(news).to_have_text(f"{right.items[1]} – {right.partners[1]}. Next: {right.items[2]}")
    expect(partners.nth(places[1])).to_be_disabled()
    page.get_by_role("button", name="Check").tap()
    expect_error(page, f"Match every line: {count - 1} are left.")

    # After a reload the pair is still there
    page.reload()
    expect(lines.nth(1)).to_have_text(right.partners[1])
    expect(lines.nth(1)).to_have_accessible_name(f"{right.items[1]} – {right.partners[1]}. Take it out")
    # The first and the third change places
    lines.first.tap()
    partners.nth(places[2]).tap()
    for number in range(3, count):
        lines.nth(number).tap()
        partners.nth(places[number]).tap()
    lines.nth(2).tap()
    partners.nth(places[0]).tap()
    expect(news).to_have_text(f"{right.items[2]} – {right.partners[0]}. Every line has a partner.")
    page.get_by_role("button", name="Check").tap()

    result = page.locator("#answer-result")
    expect(result.get_by_text("✗ Not quite.")).to_be_visible()
    expect(result.get_by_text(f"{count - 2} of {count} pairs are right.")).to_be_visible()
    expect(news).to_have_text(f"Not quite. {count - 2} of {count} pairs are right.")
    rows = result.locator(".sq-pairs li")
    expect(rows.nth(0)).to_have_text(f"✗Not right: {right.items[0]} · {right.partners[2]} → {right.partners[0]}")
    expect(rows.nth(1)).to_have_text(f"✓Right: {right.items[1]} · {right.partners[1]}")
    page.get_by_role("button", name="See the result").tap()
    expect(page.locator("#summary-mistakes .sq-pairs li")).to_have_count(count)
    assert kept_answers(page) == []
    assert console.errors == []
    context.close()


@pytest.mark.parametrize("kind", KINDS)
def test_a_phone_shows_the_whole_question_without_scrolling_sideways(page: Page, console, game_api, kind):
    page.set_viewport_size(PHONE)
    game_api.register_with_character()
    leave_only(game_api, round_with(game_api, kind), kind)
    open_practice(page)

    expect(page.locator("#card-title")).to_be_visible()
    # The introduction does not stand between the player and the question
    expect(page.get_by_role("heading", name="How it works")).to_be_hidden()
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    # Big enough for a finger
    for control in page.locator("#answer-fields :is(label.sq-pick, button, #answer-text)").all():
        assert control.bounding_box()["height"] >= 37, control
    assert console.errors == []


def test_a_long_answer_without_spaces_stays_on_a_phone(page: Page, console, game_api):
    page.set_viewport_size(PHONE)
    open_on(page, game_api, "gap")
    fits = "document.documentElement.scrollWidth <= document.documentElement.clientWidth"

    page.get_by_label("Your answer").fill("a" * 200)
    page.get_by_role("button", name="Check").click()

    expect(page.locator("#answer-result .sq-wrong")).to_have_text("a" * 200)
    assert page.evaluate(fits)
    page.get_by_role("button", name="See the result").click()
    expect(page.locator("#summary-mistakes .sq-wrong")).to_have_text("a" * 200)
    assert page.evaluate(fits)
    assert console.errors == []


def test_long_pairs_without_spaces_stay_on_a_phone(page: Page, console, game_api, monkeypatch):
    """The longest texts a file can have, in every place that shows them."""
    first, *_ = matches()
    long = [
        MatchPair(item=f"{line}".ljust(60, "w"), partner=f"{line}".ljust(size, "m"))
        for line, size in enumerate((60, 60, 40, 28), start=1)
    ]
    changed = first.model_copy(update={"pairs": long})
    bank = ExerciseBank({key: (changed,) if first in exercises else exercises for key, exercises in BANK.sets.items()})
    monkeypatch.setattr(exercise_service, "exercise_bank", lambda: bank)
    page.set_viewport_size(PHONE)
    game_api.register_with_character()
    data = open_round(game_api)
    open_practice(page)
    partners, lines = page.locator("#match-partners button"), page.locator("#match-lines button")

    expect(partners).to_have_count(4)
    assert no_wider_than_the_screen(page)
    # The first two are changed over, so the result has a wrong, a right and a chosen text
    [exercise] = data["exercises"]
    for line in (1, 0, 2, 3):
        page.locator(f"#match-partners button[data-place='{exercise['partners'].index(long[line].partner)}']").click()
    expect(lines).to_have_text([long[line].partner for line in (1, 0, 2, 3)])
    assert no_wider_than_the_screen(page)
    page.get_by_role("button", name="Check").click()
    expect(page.locator("#answer-result .sq-pairs li")).to_have_count(4)
    assert no_wider_than_the_screen(page)
    page.get_by_role("button", name="See the result").click()
    expect(page.locator("#summary-mistakes .sq-pairs li")).to_have_count(4)
    assert no_wider_than_the_screen(page)
    page.get_by_role("link", name="See every question of this round").click()
    expect(page.locator("#round-questions .sq-pairs li")).to_have_count(4)
    assert no_wider_than_the_screen(page)
    assert console.errors == []


# --- a wrong answer, and the end of a round -----------------------------------------------------


def test_a_wrong_answer_shows_the_right_one_and_comes_back_in_the_summary(page: Page, console, game_api):
    game_api.register_with_character()
    data = round_with(game_api, "fix")
    exercise = leave_only(game_api, data, "fix")
    right = BY_ID[exercise["id"]]
    open_practice(page)

    # The wrong words are marked in the sentence
    expect(page.locator("#card-sentence mark")).to_have_text(right.mistake)
    expect(page.get_by_text("Write the marked words correctly. Change only what is wrong.")).to_be_visible()
    # An empty answer is refused on the page
    page.get_by_role("button", name="Check").click()
    expect_error(page, "Write your answer first.")
    field = page.get_by_label(f"Write “{right.mistake}” correctly")
    expect(field).to_be_focused()

    field.fill("nonsense")
    expect(page.locator("#answer-error")).to_be_hidden()
    page.get_by_role("button", name="Check").click()

    result = page.locator("#answer-result")
    expect(result.get_by_text("✗ Not quite.")).to_be_visible()
    expect(result.locator(".sq-wrong")).to_have_text("nonsense")
    expect(result.locator(".sq-right")).to_have_text(right.answer)
    expect(result.get_by_text(f"The whole sentence: {right.solution}")).to_be_visible()
    expect(page.locator("#round-steps .is-wrong")).to_have_count(1)

    page.get_by_role("button", name="See the result").click()
    expect(page.get_by_role("heading", name="Round finished")).to_be_focused()
    expect(page.get_by_text("9 of 10 right")).to_be_visible()
    mistakes = page.get_by_role("list", name="Your mistakes in this round").get_by_role("listitem")
    expect(mistakes).to_have_count(1)
    expect(mistakes).to_contain_text(right.solution)

    # The summary is still there after a reload, and leads to the next round
    page.reload()
    expect(page.get_by_text("9 of 10 right")).to_be_visible()
    page.get_by_role("button", name="Choose another skill or level").click()
    expect(page.get_by_role("radio", name=re.compile(r"^A2 Your level ?10 of 35 tried · 9 right last time$"))).to_be_checked()
    assert console.errors == []


def test_the_next_question_opens_with_the_keyboard_on_its_answer(page: Page, console, game_api):
    game_api.register_with_character()
    data = open_round(game_api)
    open_practice(page)
    answer_anything(page, data["exercises"][0])
    expect(page.locator("#answer-result")).to_be_focused()

    tab_to(page, page.get_by_role("button", name="Next question"))
    page.keyboard.press("Enter")

    expect(page.get_by_role("heading", name="Question 2 of 10")).to_be_visible()
    expect(page.locator("#answer-fields :focus")).to_have_count(1)
    expect(page.locator("#answer-result")).to_be_hidden()
    expect(page.locator("#practice-news")).to_be_empty()
    # Leaving now loses nothing: the page opens on this question
    page.reload()
    expect(page.get_by_role("heading", name="Question 2 of 10")).to_be_visible()
    assert console.errors == []


def test_a_reload_after_the_last_answer_shows_the_result_of_the_round(page: Page, console, game_api):
    exercise = open_on(page, game_api, "gap")
    page.get_by_label("Your answer").fill(BY_ID[exercise["id"]].answer)
    page.get_by_role("button", name="Check").click()
    expect(page.get_by_role("button", name="See the result")).to_be_visible()

    page.reload()

    expect(page.get_by_role("heading", name="Round finished")).to_be_visible()
    expect(page.get_by_text("10 of 10 right")).to_be_visible()
    assert console.errors == []


def test_a_round_is_ended_early_and_another_one_starts(page: Page, console, game_api):
    game_api.register_with_character()
    data = open_round(game_api)
    answer_by_api(game_api, data, data["exercises"][0], right=False)
    open_practice(page)

    expect(page.get_by_role("heading", name="Question 2 of 10")).to_be_visible()
    expect(page.get_by_text("0 of 1 right so far")).to_be_visible()
    page.get_by_role("button", name="End this round").click()

    expect(page.get_by_text("You ended this round after 1 of 10 questions.")).to_be_visible()
    expect(page.get_by_role("button", name="End this round")).to_be_hidden()
    page.get_by_role("button", name="Practise again").click()
    expect(page.get_by_role("heading", name="Question 1 of 10")).to_be_visible()
    expect(page.get_by_role("heading", name="Present Simple · A2")).to_be_visible()
    assert console.errors == []


# --- nothing is lost ----------------------------------------------------------------------------


def test_the_round_and_the_unsent_answer_are_there_after_a_reload(page: Page, console, game_api):
    game_api.register_with_character()
    data = round_with(game_api, "order", "gap")
    order = leave_only(game_api, data, "order")
    open_practice(page)
    first, second = places_in_order(order)[:2]
    page.locator(f"#order-words button[data-place='{first}']").click()
    page.locator(f"#order-words button[data-place='{second}']").click()

    page.reload()

    expect(page.locator("#order-sentence button")).to_have_text([order["words"][first], order["words"][second]])
    expect(page.locator(f"#order-words button[data-place='{first}']")).to_be_disabled()
    assert console.errors == []


def test_a_lost_connection_keeps_the_answer(page: Page, console, game_api):
    game_api.register_with_character()
    exercise = leave_only(game_api, round_with(game_api, "gap"), "gap")
    right = BY_ID[exercise["id"]].answer
    open_practice(page)
    page.route(ANSWERS, lambda route: route.abort())
    page.get_by_label("Your answer").fill(right)
    page.get_by_role("button", name="Check").click()

    expect_error(page, NOT_SURE)
    expect(page.get_by_label("Your answer")).to_have_value(right)
    expect(page.get_by_label("Your answer")).to_be_focused()
    # Also after the page was opened again
    page.reload()
    expect(page.get_by_label("Your answer")).to_have_value(right)

    page.unroute(ANSWERS)
    page.get_by_role("button", name="Check").click()
    expect(page.get_by_text("✓ Right!")).to_be_visible()
    # The kept answer is gone once the server has it
    assert kept_answers(page) == []
    assert console.errors == []


def without_result(data: dict, instead: dict | None = None) -> str:
    for exercise in data["exercises"]:
        exercise["result"] = instead
    return json.dumps(data)


# What can come back although the server has the answer
BROKEN = {
    "half of it": lambda saved: saved.text()[:40],
    "nothing": lambda saved: "null",
    "only a part": lambda saved: json.dumps({"id": saved.json()["id"]}),
    "no result": lambda saved: without_result(saved.json()),
    "an empty result": lambda saved: without_result(saved.json(), {}),
    "a gateway's error": None,
}


@pytest.mark.parametrize("broken", BROKEN)
def test_an_answer_the_server_has_but_could_not_say_so_is_sent_again(page: Page, console, game_api, broken):
    exercise = open_on(page, game_api, "gap")
    right = BY_ID[exercise["id"]].answer

    def break_the_answer(route: Route) -> None:
        saved = route.fetch()
        assert saved.ok
        if BROKEN[broken]:
            route.fulfill(status=200, content_type="application/json", body=BROKEN[broken](saved))
        else:
            route.fulfill(status=502, content_type="text/html", body="<h1>Bad gateway</h1>")

    page.route(ANSWERS, break_the_answer)
    page.get_by_label("Your answer").fill(right)
    page.get_by_role("button", name="Check").click()

    expect_error(page, NOT_SURE)
    expect(page.get_by_label("Your answer")).to_have_value(right)
    assert len(kept_answers(page)) == 1

    page.unroute(ANSWERS)
    page.get_by_role("button", name="Check").click()
    expect(page.get_by_text("✓ Right!")).to_be_visible()
    # The same answer again is nothing to tell the player about
    expect(page.get_by_text("You had already answered this question")).to_be_hidden()
    assert kept_answers(page) == []
    assert [error for error in console.errors if not error.startswith("Server error 502")] == []


def first_pair_only(saved) -> str:
    data = saved.json()
    for exercise in data["exercises"]:
        exercise["result"]["pairs"] = exercise["result"]["pairs"][:1]
    return json.dumps(data)


# The connection breaks before the server has the answer, after it, or in the middle of the reply
PAIRS_LOST = {
    "before": lambda route: route.abort(),
    "after": lambda route: route.fetch() and route.abort(),
    "half": lambda route: route.fulfill(content_type="application/json", body=first_pair_only(route.fetch())),
}


@pytest.mark.parametrize("lost", PAIRS_LOST)
def test_pairs_are_sent_again_after_a_broken_connection(page: Page, console, game_api, monkeypatch, lost):
    game_api.register_with_character()
    first, right = matches()[:2]
    shown, exercise = round_of(game_api, monkeypatch, [first, right])["exercises"]
    open_practice(page)
    answer_anything(page, shown)
    page.get_by_role("button", name="Next question").press("Enter")
    lines, check = page.locator("#match-lines button"), page.get_by_role("button", name="Check")
    # From here on only keys. They start on the partners, and the group says whose partner it is
    group = page.get_by_role("group", name=f"Choose the partner of: {right.items[0]}")
    expect(group.get_by_role("button").first).to_be_focused()
    for partner in right.partners:
        tab_to(page, page.locator(f"#match-partners button[data-place='{exercise['partners'].index(partner)}']"))
        page.keyboard.press("Enter")
    expect(page.get_by_role("group", name="Partners to use")).to_be_visible()
    expect(check).to_be_focused()
    page.route(ANSWERS, PAIRS_LOST[lost])
    page.keyboard.press("Enter")

    expect_error(page, NOT_SURE)
    expect(lines).to_have_text(right.partners)
    expect(check).to_be_focused()
    page.unroute(ANSWERS)
    assert len(kept_answers(page)) == 1
    if lost == "before":
        # The pairs are there after opening the page again, which starts at its top like every page
        page.reload()
        expect(lines).to_have_text(right.partners)
        expect(page.locator("main :focus")).to_have_count(0)
        tab_to(page, check)
    page.keyboard.press("Enter")

    result = page.locator("#answer-result")
    expect(result.get_by_text("✓ Right!")).to_be_visible()
    expect(result.locator(".sq-pairs li")).to_have_count(len(right.pairs))
    expect(page.get_by_text("You had already answered this question")).to_be_hidden()
    assert kept_answers(page) == []
    assert console.errors == []


def test_pairs_answered_differently_in_another_tab_are_the_ones_that_count(page: Page, console, game_api, monkeypatch):
    game_api.register_with_character()
    right = matches()[0]
    data = round_of(game_api, monkeypatch, [right])
    [exercise] = data["exercises"]
    open_practice(page)
    for partner in right.partners:
        page.locator(f"#match-partners button[data-place='{exercise['partners'].index(partner)}']").click()
    one, two, *others = right.partners
    body = {"exercise_id": right.id, "answer": PAIR_MARK.join([two, one, *others])}
    game_api.call("POST", f"/exercises/rounds/{data['id']}/answers", json=body)

    page.get_by_role("button", name="Check").click()

    result = page.locator("#answer-result")
    expect(result.get_by_text("You had already answered this question. The first answer counts.")).to_be_visible()
    expect(result.get_by_text(f"{len(others)} of {len(right.pairs)} pairs are right.")).to_be_visible()
    expect(result.locator(".sq-pairs li").first).to_have_text(f"✗Not right: {right.items[0]} · {two} → {one}")
    assert kept_answers(page) == []
    assert console.errors == []


def test_an_answer_that_only_the_server_knows_about_leaves_nothing_behind(page: Page, console, game_api):
    game_api.register_with_character()
    data = round_with(game_api, "gap")
    left = next(exercise for exercise in data["exercises"] if exercise["type"] == "gap")
    for exercise in data["exercises"][: data["exercises"].index(left)]:
        answer_by_api(game_api, data, exercise)
    open_practice(page)
    page.get_by_label("Your answer").fill("something")
    assert len(kept_answers(page)) == 1
    answer_by_api(game_api, data, left)

    page.reload()

    expect(page.locator("#practice-content")).to_be_visible()
    assert kept_answers(page) == []
    assert console.errors == []


def test_a_refused_answer_stays_with_the_reason(page: Page, console, game_api):
    open_on(page, game_api, "gap")
    page.route(ANSWERS, lambda route: route.fulfill(status=422, json={"detail": "Write a shorter answer."}))
    page.get_by_label("Your answer").fill("something")

    page.get_by_role("button", name="Check").click()

    expect_error(page, "Write a shorter answer.")
    expect(page.get_by_label("Your answer")).to_have_value("something")
    expect(page.get_by_label("Your answer")).to_be_focused()
    assert console.errors == []


def test_a_question_that_is_gone_cannot_be_answered_while_the_page_is_out_of_date(page: Page, console, game_api):
    open_on(page, game_api, "gap")
    page.route(ANSWERS, lambda route: route.fulfill(status=404, json={"detail": "Round not found."}))
    page.route(OPTIONS, lambda route: route.abort())
    page.get_by_label("Your answer").fill("something")

    page.get_by_role("button", name="Check").click()

    expect(page.get_by_text("Your exercises could not be loaded. Refresh the page to try again.")).to_be_visible()
    expect(page.locator("#practice-content")).to_be_hidden()
    assert console.errors == []


def test_a_start_that_fails_gives_the_keyboard_back(page: Page, console, game_api):
    game_api.register_with_character()
    open_practice(page)
    page.route("**/api/exercises/rounds", lambda route: route.abort())

    page.get_by_role("button", name="Start the round").press("Enter")

    expect(page.get_by_text("We did not get an answer from the server. Please try again.")).to_be_visible()
    expect(page.get_by_role("button", name="Start the round")).to_be_focused()
    assert console.errors == []


def test_an_answer_to_a_question_that_was_taken_out_is_forgotten(page: Page, console, game_api):
    game_api.register_with_character()
    data = open_round(game_api)
    open_practice(page)
    # The page has the question before it is taken out
    expect(page.get_by_role("heading", name="Question 1 of 10")).to_be_visible()
    gone = data["exercises"][0]

    def without_it(route: Route) -> None:
        body = route.fetch().json()
        body["exercises"] = [exercise for exercise in body["exercises"] if exercise["id"] != gone["id"]]
        route.fulfill(json=body)

    page.route(ANSWERS, lambda route: route.fulfill(status=404, json={"detail": "This question has changed."}))
    page.route(f"**/api/exercises/rounds/{data['id']}", without_it)
    answer_anything(page, gone)

    expect(page.get_by_text("This question has changed.")).to_be_visible()
    # Loaded again, and usable
    expect(page.locator("#practice-content:not([inert])")).to_be_visible()
    expect(page.locator("#answer-fields :focus")).to_have_count(1)
    assert kept_answers(page) == []
    assert console.errors == []


# --- one thing at a time ------------------------------------------------------------------------

# dispatch_event reaches a button that the page has locked, as a click that was already on its way


def test_an_answer_is_sent_once_and_nothing_else_happens_meanwhile(page: Page, console, game_api):
    exercise = open_on(page, game_api, "gap")
    answers, ends = hold(page, ANSWERS), hold(page, FINISH)
    page.get_by_label("Your answer").fill(BY_ID[exercise["id"]].answer)

    page.get_by_role("button", name="Check").dblclick()
    wait_for(page, answers)
    page.locator("#answer-form").dispatch_event("submit")
    page.locator("#round-end").dispatch_event("click")
    page.wait_for_timeout(300)

    assert (len(answers), len(ends)) == (1, 0)
    answers[0].continue_()
    expect(page.get_by_text("✓ Right!")).to_be_visible()
    assert console.errors == []


def test_no_question_opens_while_the_round_is_ending(page: Page, console, game_api):
    game_api.register_with_character()
    data = open_round(game_api)
    open_practice(page)
    answer_anything(page, data["exercises"][0])
    expect(page.get_by_role("button", name="Next question")).to_be_visible()
    ends = hold(page, FINISH)

    page.get_by_role("button", name="End this round").click()
    wait_for(page, ends)
    page.locator("#answer-next").dispatch_event("click")

    expect(page.get_by_role("heading", name="Question 1 of 10")).to_be_visible()
    ends[0].continue_()
    expect(page.get_by_role("heading", name="Round finished")).to_be_focused()
    assert console.errors == []


def test_the_two_buttons_of_the_result_do_not_race(page: Page, console, game_api):
    game_api.register_with_character()
    data = open_round(game_api)
    game_api.call("POST", f"/exercises/rounds/{data['id']}/finish")
    logged_in(page)
    page.goto(f"/pages/practice.html?round={data['id']}")
    expect(page.get_by_role("heading", name="Round finished")).to_be_visible()
    options = hold(page, OPTIONS)

    page.get_by_role("button", name="Choose another skill or level").click()
    wait_for(page, options)
    page.locator("#summary-again").dispatch_event("click")
    options[0].continue_()

    expect(page.get_by_role("heading", name="Choose what to practise")).to_be_focused()
    # No round was started behind it
    assert game_api.call("GET", "/exercises/options").json()["open_round_id"] is None
    assert console.errors == []


# --- a page from the browser's memory, another tab and another player ---------------------------


def test_from_memory_only_an_unsent_answer_keeps_the_page(page: Page, console, game_api):
    order = open_on(page, game_api, "order")
    places = places_in_order(order)
    page.locator(f"#order-words button[data-place='{places[0]}']").click()
    mark(page)

    page.evaluate(FROM_MEMORY)

    page.wait_for_timeout(500)
    assert is_old(page)
    expect(page.locator("#order-sentence button")).to_have_count(1)

    for place in places[1:]:
        page.locator(f"#order-words button[data-place='{place}']").click()
    page.get_by_role("button", name="Check").click()
    expect(page.get_by_text("✓ Right!")).to_be_visible()

    page.evaluate(FROM_MEMORY)

    # Sent: the page is loaded again and shows how the round went
    expect(page.get_by_role("heading", name="Round finished")).to_be_visible()
    assert not is_old(page)
    assert console.errors == []


def test_from_memory_a_round_that_was_ended_with_an_answer_in_the_field_is_loaded_again(page: Page, console, game_api):
    open_on(page, game_api, "gap")
    page.get_by_label("Your answer").fill("something")
    page.get_by_role("button", name="End this round").click()
    expect(page.get_by_role("heading", name="Round finished")).to_be_focused()
    mark(page)

    page.evaluate(FROM_MEMORY)

    page.wait_for_function("window.oldPage === undefined")
    expect(page.get_by_role("heading", name="Round finished")).to_be_visible()
    assert console.errors == []


def test_a_late_answer_of_the_server_does_not_touch_the_round_of_another_tab(page: Page, console, game_api):
    game_api.register_with_character()
    logged_in(page)
    options = hold(page, OPTIONS)
    page.goto("/pages/practice.html")
    old = wait_for(page, options).fetch()
    tab = page.context.new_page()
    console.watch(tab)
    leave_only(game_api, round_with(game_api, "gap"), "gap")
    tab.goto("/pages/practice.html")
    tab.get_by_label("Your answer").fill("something")

    # The first tab only now hears that no round is open
    options[0].fulfill(response=old)

    expect(page.get_by_role("heading", name="Choose what to practise")).to_be_visible()
    assert len(kept_answers(tab)) == 1
    tab.reload()
    expect(tab.get_by_label("Your answer")).to_have_value("something")
    assert console.errors == []


def change_session(page: Page, changes: dict) -> None:
    page.evaluate(
        """(changes) => {
          const session = JSON.parse(localStorage.getItem("speakquest.session"));
          localStorage.setItem("speakquest.session", JSON.stringify({ ...session, ...changes }));
        }""",
        changes,
    )


def session_of(player) -> dict:
    token = player.headers["Authorization"].removeprefix("Bearer ")
    return {"token": token, "userId": player.call("GET", "/auth/me").json()["id"]}


def test_another_tab_sees_a_login_only_with_its_player(page: Page, console, game_api):
    game_api.register_with_character()
    asked = hold(page, re.compile(r"/api/auth/me$"))
    page.goto("/pages/login.html")
    page.get_by_label("Email").fill(EMAIL)
    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.get_by_role("button", name="Log in").click()
    wait_for(page, asked)

    assert page.evaluate("localStorage.getItem('speakquest.session')") is None
    asked[0].continue_()
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    session = page.evaluate("JSON.parse(localStorage.getItem('speakquest.session'))")
    assert session["token"] and session["userId"]
    assert console.errors == []


def test_a_session_without_its_player_opens_no_page(page: Page, console, game_api):
    open_on(page, game_api, "gap")
    change_session(page, {"userId": None})
    page.reload()
    expect(page).to_have_url(re.compile(r"/pages/login\.html\?"))
    assert console.errors == []


def test_a_late_answer_to_the_old_player_changes_nothing_for_the_new_one(page: Page, console, game_api, live_server):
    """The reset of the first player's game was done, but the drafts here are the second one's now."""
    game_api.register_with_character()
    logged_in(page)
    page.goto("/pages/profile.html")
    resets = hold(page, "**/api/player/reset")
    page.get_by_role("button", name="Reset game progress").first.click()
    page.locator("#reset-confirm").check()
    page.locator("#reset-form button[type=submit]").click()
    wait_for(page, resets)
    other = other_player(live_server)
    session = session_of(other)
    draft = f"speakquest.draft.{session['userId']}.exercise.9.q"
    page.evaluate("(key) => localStorage.setItem(key, JSON.stringify({ text: 'mine' }))", draft)
    change_session(page, session)

    resets[0].fulfill(status=204)

    expect(page.get_by_text(other.email).first).to_be_visible()
    assert page.evaluate("(key) => localStorage.getItem(key)", draft)
    assert page.evaluate("JSON.parse(localStorage.getItem('speakquest.session')).token") == session["token"]
    other.http.close()
    assert console.errors == []


def test_a_late_answer_does_not_bring_back_a_session_that_was_left(page: Page, console, game_api):
    """The new password's token comes after the player has logged out in another tab."""
    game_api.register_with_character()
    logged_in(page)
    page.goto("/pages/profile.html")
    changes = hold(page, "**/api/auth/change-password")
    page.get_by_role("button", name="Change password").first.click()
    page.locator("#current-password").fill(PASSWORD)
    page.locator("#new-password").fill("another-password")
    page.locator("#repeat-password").fill("another-password")
    page.locator("#password-form button[type=submit]").click()
    wait_for(page, changes)
    page.evaluate("localStorage.removeItem('speakquest.session')")

    changes[0].continue_()

    expect(page).to_have_url(re.compile(r"/pages/login\.html\?"))
    assert page.evaluate("localStorage.getItem('speakquest.session')") is None
    assert console.errors == []


def test_logging_out_ends_on_the_front_page_whatever_still_arrives(page: Page, console, game_api):
    open_on(page, game_api, "gap")
    answers = hold(page, ANSWERS)
    page.get_by_label("Your answer").fill("something")
    page.get_by_role("button", name="Check").click()
    wait_for(page, answers)
    front = hold(page, re.compile(r"^http://[^/]+/$"))

    page.locator('[data-action="logout"]').first.evaluate("(button) => button.click()")
    wait_for(page, front)
    # The front page is still on its way when the answer comes
    answers[0].continue_()
    page.wait_for_timeout(300)
    front[0].continue_()

    expect(page).to_have_url(re.compile(r"^http://[^/]+/$"))
    assert console.errors == []


def test_a_slow_login_does_not_push_out_the_player_who_was_faster(page: Page, console, game_api, live_server):
    game_api.register_with_character()
    other = other_player(live_server)
    asked = hold(page, re.compile(r"/api/auth/me$"))
    page.goto("/pages/login.html")
    page.get_by_label("Email").fill(EMAIL)
    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.get_by_role("button", name="Log in").click()
    wait_for(page, asked)
    tab = page.context.new_page()
    console.watch(tab)
    log_in(tab, other.email)
    expect(tab).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    session = tab.evaluate("localStorage.getItem('speakquest.session')")

    asked[0].continue_()

    expect(page.get_by_text("Somebody else has just logged in in another tab.")).to_be_visible()
    assert tab.evaluate("localStorage.getItem('speakquest.session')") == session
    # Trying again is a choice: this browser changes hands
    page.unroute(re.compile(r"/api/auth/me$"))
    page.get_by_role("button", name="Log in").click()
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    mine = game_api.call("GET", "/auth/me").json()["id"]
    assert page.evaluate("JSON.parse(localStorage.getItem('speakquest.session')).userId") == mine
    other.http.close()
    assert console.errors == []


def test_a_round_whose_questions_have_all_changed_can_be_opened(page: Page, console, game_api):
    game_api.register_with_character()
    data = open_round(game_api)
    logged_in(page)
    gone = {**data, "status": "finished", "total": 0, "answered": 0, "correct": 0, "exercises": []}
    page.route(f"**/api/exercises/rounds/{data['id']}", lambda route: route.fulfill(json=gone))

    page.goto(f"/pages/practice.html?round={data['id']}")

    expect(page.get_by_text("The questions of this round have changed since you played it.")).to_be_visible()
    expect(page.get_by_role("button", name="Choose another skill or level")).to_be_visible()
    assert console.errors == []


def test_an_old_warning_goes_away_with_the_next_try(page: Page, console, game_api):
    open_on(page, game_api, "gap")
    page.get_by_role("button", name="End this round").click()
    expect(page.get_by_role("heading", name="Round finished")).to_be_focused()
    page.route(OPTIONS, lambda route: route.fulfill(json={}))
    choose = page.get_by_role("button", name="Choose another skill or level")
    choose.click()
    warning = page.get_by_text("We did not get an answer from the server. Please try again.")
    expect(warning).to_be_visible()

    page.unroute(OPTIONS)
    choose.click()

    expect(page.get_by_role("heading", name="Choose what to practise")).to_be_focused()
    expect(warning).to_be_hidden()
    assert console.errors == []


def test_another_player_in_another_tab_gets_a_page_of_their_own(page: Page, console, game_api, live_server):
    open_on(page, game_api, "gap")
    page.get_by_label("Your answer").fill("my secret answer")
    other = other_player(live_server)
    open_round(other, level="B2")
    tab = page.context.new_page()
    console.watch(tab)
    tab.goto("/pages/dashboard.html")
    # Or the page itself goes to the login page when the next answer comes
    tab.wait_for_load_state("networkidle")

    tab.evaluate("localStorage.removeItem('speakquest.session')")
    log_in(tab, other.email)
    expect(tab).to_have_url(re.compile(r"/pages/dashboard\.html$"))

    # The first tab does not wait for a click
    expect(page.get_by_role("heading", name="Present Simple · B2")).to_be_visible()
    expect(page.get_by_role("heading", name="Question 1 of 10")).to_be_visible()
    # The first player's answer is still theirs, and nobody else's
    mine = game_api.call("GET", "/auth/me").json()["id"]
    assert [key.split(".")[2] for key in kept_answers(page)] == [str(mine)]
    other.http.close()
    assert console.errors == []


def test_a_late_refusal_of_the_old_session_does_not_end_the_new_one(page: Page, console, game_api, live_server):
    open_on(page, game_api, "gap")
    other = other_player(live_server)
    user = other.call("GET", "/auth/me").json()["id"]
    token = other.headers["Authorization"].removeprefix("Bearer ")
    answers = hold(page, ANSWERS)
    page.get_by_label("Your answer").fill("something")
    page.get_by_role("button", name="Check").click()
    wait_for(page, answers)

    page.evaluate(
        """([token, userId]) => {
          const session = JSON.parse(localStorage.getItem("speakquest.session"));
          localStorage.setItem("speakquest.session", JSON.stringify({ ...session, token, userId }));
        }""",
        [token, user],
    )
    answers[0].fulfill(status=401, json={"detail": "Your session has ended."})

    expect(page.get_by_role("heading", name="Choose what to practise")).to_be_visible()
    assert page.evaluate("JSON.parse(localStorage.getItem('speakquest.session')).token") == token
    other.http.close()
    assert console.errors == []


def test_an_ended_session_brings_the_same_player_back_to_the_answer(page: Page, console, game_api):
    open_on(page, game_api, "gap")
    page.get_by_label("Your answer").fill("something")
    page.route(ANSWERS, lambda route: route.fulfill(status=401, json={"detail": "Your session has ended."}))
    page.get_by_role("button", name="Check").click()
    expect(page).to_have_url(re.compile(r"/pages/login\.html\?"))

    page.get_by_label("Email").fill(EMAIL)
    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.get_by_role("button", name="Log in").click()

    expect(page).to_have_url(re.compile(r"/pages/practice\.html$"))
    expect(page.get_by_label("Your answer")).to_have_value("something")
    assert console.errors == []


def test_an_answer_that_arrived_before_the_connection_broke_is_the_one_that_counts(page: Page, console, game_api):
    game_api.register_with_character()
    data = round_with(game_api, "gap")
    exercise = leave_only(game_api, data, "gap")
    open_practice(page)
    page.get_by_label("Your answer").fill("something else")
    answer_by_api(game_api, data, exercise)

    page.get_by_role("button", name="Check").click()

    first = BY_ID[exercise["id"]].answer
    expect(page.get_by_text(f"You had already answered this question: “{first}”. The first answer counts.")).to_be_visible()
    expect(page.get_by_text("✓ Right!")).to_be_visible()
    assert console.errors == []


def test_a_round_ended_in_another_tab_shows_its_result(page: Page, console, game_api):
    game_api.register_with_character()
    data = round_with(game_api, "gap")
    left = next(exercise for exercise in data["exercises"] if exercise["type"] == "gap")
    for exercise in data["exercises"][: data["exercises"].index(left)]:
        answer_by_api(game_api, data, exercise)
    open_practice(page)
    page.get_by_label("Your answer").fill("works")
    game_api.call("POST", f"/exercises/rounds/{data['id']}/finish")

    page.get_by_role("button", name="Check").click()

    expect(page.get_by_text("This round has ended. Start a new one to practise again.")).to_be_visible()
    expect(page.get_by_role("heading", name="Round finished")).to_be_focused()
    # The answer will never be sent, so it is not kept either
    assert kept_answers(page) == []
    assert console.errors == []


def test_a_round_opened_in_another_tab_is_gone_on_with(page: Page, console, game_api):
    game_api.register_with_character()
    data = open_round(game_api)
    game_api.call("POST", f"/exercises/rounds/{data['id']}/finish")
    logged_in(page)
    page.goto(f"/pages/practice.html?round={data['id']}")
    expect(page.get_by_text("No answers yet")).to_be_visible()
    open_round(game_api, level="B2")

    page.get_by_role("button", name="Practise again").click()

    expect(page.get_by_text("You are already in a round.")).to_be_visible()
    expect(page.get_by_role("heading", name="Present Simple · B2")).to_be_visible()
    expect(page.get_by_role("heading", name="Question 1 of 10")).to_be_visible()
    assert console.errors == []


@pytest.mark.parametrize("ended", [False, True])
def test_a_round_of_someone_else_is_not_opened(page: Page, console, game_api, live_server, ended):
    game_api.register_with_character()
    other = other_player(live_server)
    data = open_round(other, level="B2")
    answer_by_api(other, data, data["exercises"][0], right=False)
    if ended:
        other.call("POST", f"/exercises/rounds/{data['id']}/finish")
    logged_in(page)

    page.goto(f"/pages/practice.html?round={data['id']}")

    expect(page.get_by_role("heading", name="Choose what to practise")).to_be_visible()
    expect(page.get_by_text("zzz")).to_have_count(0)
    # Nor does the address go on naming it
    expect(page).to_have_url(re.compile(r"/pages/practice\.html$"))
    other.http.close()
    assert console.errors == []
