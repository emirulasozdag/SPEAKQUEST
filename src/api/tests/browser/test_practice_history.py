"""Browser smoke tests for the practice history (#186): the finished rounds, their chart, one old
round, and rounds of mistakes."""

import re
from datetime import datetime, timezone

import pytest
from playwright.sync_api import Browser, Page, Route, expect
from sqlalchemy import update

from app.core.database import get_db
from app.engines.exercises import PAIR_MARK
from app.main import app
from app.models.exercise import ExerciseRound
from tests.browser.game import log_in
from tests.browser.test_player_pages import EMAIL, logged_in
from tests.browser.test_practice import (
    BY_ID,
    PHONE,
    answer_by_api,
    hold,
    matches,
    other_player,
    round_of,
    round_with,
    wait_for,
)

pytestmark = pytest.mark.browser

HISTORY = "/pages/practice-history.html"
ROUNDS = "**/api/exercises/rounds"


def play(game_api, category: str = "past_simple", level: str = "A2", wrong: int = 0, answers: int = 10) -> dict:
    """A finished round, its first `wrong` answers wrong; it is ended after `answers` of them."""
    data = game_api.call("POST", "/exercises/rounds", json={"category": category, "level": level}).json()
    for number, exercise in enumerate(data["exercises"][:answers]):
        answer_by_api(game_api, data, exercise, right=number >= wrong)
    return game_api.call("POST", f"/exercises/rounds/{data['id']}/finish").json()


def open_history(page: Page, query: str = "") -> None:
    logged_in(page)
    page.goto(HISTORY + query)
    expect(page.locator("#history-loading")).to_be_hidden()


def no_wider_than_the_screen(page: Page) -> bool:
    return page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


# --- nothing yet --------------------------------------------------------------------------------


def test_a_new_player_is_led_to_the_first_round(page: Page, console, game_api):
    game_api.register_with_character()
    logged_in(page)
    page.goto("/pages/practice.html")

    page.get_by_role("link", name="See your practice history").click()

    expect(page.get_by_role("heading", name="No rounds yet")).to_be_visible()
    expect(page.locator("#history-overview")).to_be_hidden()
    current = page.get_by_role("navigation", name="Main").locator("[aria-current=page]")
    expect(current).to_have_text("Practice")
    page.get_by_role("link", name="Start your first round").click()
    expect(page.get_by_role("heading", name="Choose what to practise")).to_be_visible()
    assert console.errors == []


def test_a_first_round_that_is_still_open_is_gone_on_with(page: Page, console, game_api):
    game_api.register_with_character()
    game_api.call("POST", "/exercises/rounds", json={})
    open_history(page)

    page.get_by_role("link", name="Go on with your round").click()

    expect(page.get_by_role("heading", name="Question 1 of 10")).to_be_visible()
    assert console.errors == []


def test_without_a_character_the_page_leads_to_the_character_form(page: Page, console, game_api):
    game_api.register()
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/character\.html$"))

    page.goto(HISTORY)

    expect(page).to_have_url(re.compile(r"/pages/character\.html$"))


# --- the rounds ---------------------------------------------------------------------------------


def test_the_rounds_are_listed_and_one_can_be_read_again(page: Page, console, game_api):
    game_api.register_with_character()
    done = play(game_api, wrong=2)
    play(game_api, "prepositions", "B1", answers=3)
    open_history(page)

    rounds = page.locator("#rounds-list > li")
    expect(rounds).to_have_count(2)
    expect(rounds.nth(0)).to_contain_text("Prepositions · B1")
    expect(rounds.nth(0)).to_contain_text("3 of 3 right · ended after 3 of 10 questions")
    expect(rounds.nth(1)).to_contain_text("8 of 10 right")
    expect(page.get_by_text("Showing 2 of 2 rounds")).to_be_visible()
    expect(page.get_by_role("button", name="Load more")).to_be_hidden()
    page.get_by_role("link", name=re.compile("^Past Simple · A2")).click()

    expect(page).to_have_url(re.compile(rf"\?round={done['id']}$"))
    expect(page.get_by_role("heading", level=1, name="Past Simple · A2")).to_be_visible()
    questions = page.locator("#round-questions > li")
    expect(questions).to_have_count(10)
    for number, exercise in enumerate(done["exercises"]):
        item, right = questions.nth(number), BY_ID[exercise["id"]]
        expect(item.get_by_role("heading")).to_have_text(
            f"Question {number + 1} · {'Not right' if number < 2 else 'Right'}"
        )
        for text in getattr(right, "partners", [right.answer]):
            expect(item).to_contain_text(text)
        expect(item).to_contain_text(exercise["result"]["explanation"])
        if number < 2:
            wrong = ["no answer"] * len(right.pairs) if exercise["type"] == "match" else ["zzz"]
            expect(item.locator(".sq-wrong")).to_have_text(wrong)
    # The browser's own Back leads to the list again
    page.go_back()
    expect(rounds).to_have_count(2)
    assert console.errors == []


def test_a_question_that_was_not_answered_keeps_its_answer_to_itself(page: Page, console, game_api):
    game_api.register_with_character()
    data = round_with(game_api, "choice")
    first = next(exercise for exercise in data["exercises"] if exercise["type"] != "choice")
    answer_by_api(game_api, data, first)
    done = game_api.call("POST", f"/exercises/rounds/{data['id']}/finish").json()
    open_history(page, f"?round={done['id']}")

    questions = page.locator("#round-questions > li")
    expect(questions).to_have_count(10)
    expect(page.locator("#round-score")).to_contain_text("1 of 1 right · ended after 1 of 10 questions")
    for number, exercise in enumerate(done["exercises"]):
        if exercise["id"] == first["id"]:
            continue
        expect(questions.nth(number).get_by_role("heading")).to_have_text(f"Question {number + 1} · Not answered")
        assert BY_ID[exercise["id"]].explanation not in questions.nth(number).inner_text()
        # What it asked can be read, in the order it was shown in the round
        options = questions.nth(number).get_by_text(f"Options: {' / '.join(exercise['options'])}", exact=True)
        expect(options).to_have_count(1 if exercise["type"] == "choice" else 0)
        expect(questions.nth(number).locator(".sq-right, .sq-wrong")).to_have_count(0)
    assert console.errors == []


def test_matching_questions_are_read_again_pair_by_pair(page: Page, console, game_api, monkeypatch):
    game_api.register_with_character()
    right, changed_over, left = matches()[:3]
    data = round_of(game_api, monkeypatch, [right, changed_over, left])
    one, two, *others = changed_over.partners
    for exercise, partners in ((right, right.partners), (changed_over, [two, one, *others])):
        body = {"exercise_id": exercise.id, "answer": PAIR_MARK.join(partners)}
        game_api.call("POST", f"/exercises/rounds/{data['id']}/answers", json=body)
    game_api.call("POST", f"/exercises/rounds/{data['id']}/finish")
    open_history(page, f"?round={data['id']}")

    questions = page.locator("#round-questions > li")
    expect(questions).to_have_count(3)
    expect(questions.nth(0).locator(".sq-pairs li")).to_have_text(
        [f"✓Right: {pair.item} · {pair.partner}" for pair in right.pairs]
    )
    first, second, *rest = changed_over.items
    expect(questions.nth(1)).to_contain_text(f"{len(rest)} of {len(rest) + 2} pairs are right.")
    expect(questions.nth(1).locator(".sq-pairs li")).to_have_text(
        [
            f"✗Not right: {first} · {two} → {one}",
            f"✗Not right: {second} · {one} → {two}",
            *(f"✓Right: {item} · {partner}" for item, partner in zip(rest, others)),
        ]
    )
    # Nobody answered this one: what it asked, in the order of the round, and not what is right
    expect(questions.nth(2).get_by_role("heading")).to_have_text("Question 3 · Not answered")
    expect(questions.nth(2).get_by_text(f"Lines: {' / '.join(left.items)}", exact=True)).to_be_visible()
    shown = data["exercises"][2]["partners"]
    expect(questions.nth(2).get_by_text(f"Partners: {' / '.join(shown)}", exact=True)).to_be_visible()
    expect(questions.nth(2).locator(".sq-pairs")).to_have_count(0)
    assert left.explanation not in questions.nth(2).inner_text()
    assert console.errors == []


def test_the_summary_of_a_round_leads_to_all_its_questions(page: Page, console, game_api):
    game_api.register_with_character()
    done = play(game_api, wrong=1)
    logged_in(page)
    page.goto(f"/pages/practice.html?round={done['id']}")

    page.get_by_role("link", name="See every question of this round").click()

    expect(page.locator("#round-questions > li")).to_have_count(10)
    page.get_by_role("link", name="Back to all rounds").click()
    expect(page.get_by_role("heading", name="Practice history")).to_be_visible()
    assert console.errors == []


def test_a_round_of_somebody_else_is_not_shown(page: Page, console, game_api, live_server):
    game_api.register_with_character()
    play(game_api)
    other = other_player(live_server)
    theirs = play(other, "prepositions", "B1")
    logged_in(page)

    page.goto(f"{HISTORY}?round={theirs['id']}")

    expect(page.get_by_text("This round is not in your history.")).to_be_visible()
    expect(page.locator("#rounds-list > li")).to_have_count(1)
    expect(page.locator("#rounds-list > li")).to_contain_text("Past Simple · A2")
    expect(page.locator("#round-questions > li")).to_have_count(0)
    expect(page).to_have_url(re.compile(rf"{HISTORY}$"))
    other.http.close()
    assert console.errors == []


def test_an_open_round_is_played_and_not_read(page: Page, console, game_api):
    game_api.register_with_character()
    data = game_api.call("POST", "/exercises/rounds", json={}).json()
    logged_in(page)

    page.goto(f"{HISTORY}?round={data['id']}")

    expect(page).to_have_url(re.compile(r"/pages/practice\.html$"))
    expect(page.get_by_role("heading", name="Question 1 of 10")).to_be_visible()
    assert console.errors == []


def test_more_rounds_are_loaded_and_the_keyboard_goes_on_with_them(page: Page, console, game_api):
    game_api.register_with_character()
    ids = [play(game_api, answers=0)["id"] for _ in range(22)]
    open_history(page)
    rounds = page.locator("#rounds-list > li")
    expect(rounds).to_have_count(10)
    expect(page.get_by_text("Showing 10 of 22 rounds")).to_be_visible()

    page.get_by_role("button", name="Load more").press("Enter")

    expect(rounds).to_have_count(20)
    expect(rounds.nth(10).get_by_role("link")).to_be_focused()
    # A round finished meanwhile is there as well, and no other one is missing or shown twice
    ids.append(play(game_api, answers=0)["id"])
    page.get_by_role("button", name="Load more").press("Enter")
    expect(rounds).to_have_count(23)
    expect(rounds.nth(21).get_by_role("link")).to_be_focused()
    expect(page.get_by_text("Showing 23 of 23 rounds")).to_be_visible()
    expect(page.get_by_role("button", name="Load more")).to_be_hidden()
    links = page.locator("#rounds-list a").evaluate_all("(all) => all.map((link) => link.search)")
    assert links == [f"?round={number}" for number in reversed(ids)]
    assert console.errors == []


def test_a_round_finished_while_the_list_is_read_again_is_not_left_out(page: Page, console, game_api):
    game_api.register_with_character()
    for _ in range(12):
        play(game_api, answers=0)
    open_history(page)
    expect(page.locator("#rounds-list > li")).to_have_count(10)
    play(game_api, answers=0)
    asked = []

    def finish_another(route: Route) -> None:
        asked.append(route.request.url)
        # The next page, then the first and the second one of the list that is read again
        if len(asked) == 3:
            play(game_api, answers=0)
        route.continue_()

    page.route(f"{ROUNDS}?*", finish_another)
    page.get_by_role("button", name="Load more").click()

    expect(page.get_by_text("Showing 14 of 14 rounds")).to_be_visible()
    expect(page.locator("#rounds-list > li")).to_have_count(14)
    assert len(asked) == 5
    assert console.errors == []


def test_a_list_that_keeps_changing_is_not_shown_as_complete(page: Page, console, game_api):
    game_api.register_with_character()
    for _ in range(12):
        play(game_api, answers=0)
    open_history(page)
    rounds, load_more = page.locator("#rounds-list > li"), page.get_by_role("button", name="Load more")
    expect(rounds).to_have_count(10)

    def finish_another(route: Route) -> None:
        if "before=" in route.request.url:
            play(game_api, answers=0)
        route.continue_()

    page.route(f"{ROUNDS}?*", finish_another)
    load_more.click()

    expect(page.get_by_text("More rounds could not be loaded. Try again.")).to_be_visible()
    # What was there stays, and so does the way to the rest
    expect(rounds).to_have_count(10)
    page.unroute(f"{ROUNDS}?*")
    load_more.click()
    expect(page.get_by_text(re.compile(r"^Showing (\d+) of \1 rounds$"))).to_be_visible()
    assert console.errors == []


def test_back_from_a_round_leads_to_its_place_in_the_list(page: Page, console, game_api):
    game_api.register_with_character()
    ids = [play(game_api, answers=0)["id"] for _ in range(22)]
    open_history(page)
    rounds, questions = page.locator("#rounds-list > li"), page.locator("#round-questions > li")
    page.get_by_role("button", name="Load more").click()
    expect(rounds).to_have_count(20)
    opened = page.locator(f"#rounds-list a[href$='round={ids[2]}']")
    opened.press("Enter")
    expect(questions).to_have_count(10)

    page.go_back()

    expect(rounds).to_have_count(20)
    expect(rounds.nth(19).get_by_role("link")).to_be_focused()
    expect(opened).to_be_focused()
    # Again, after another tab finished a round: the opened one is one place further down now
    page.go_forward()
    expect(questions).to_have_count(10)
    play(game_api, answers=0)
    page.go_back()
    expect(rounds).to_have_count(23)
    expect(rounds.nth(20).get_by_role("link")).to_be_focused()
    expect(opened).to_be_focused()
    # Opening the page again is a new visit
    page.reload()
    expect(rounds).to_have_count(10)
    expect(page.locator("#rounds-list a:focus")).to_have_count(0)
    assert console.errors == []


def test_no_two_rounds_have_the_same_link(page: Page, console, game_api):
    """The same day, skill, level and score: in a screen reader's list only the number is different."""
    game_api.register_with_character()
    play(game_api, answers=0)
    play(game_api, answers=0)
    open_history(page)

    for number in (1, 2):
        expect(page.get_by_role("link", name=re.compile(rf"^Past Simple · A2 ?, .+, round {number}$"))).to_have_count(1)
    assert console.errors == []


# --- the chart and the table --------------------------------------------------------------------


def test_the_chart_shows_one_skill_and_its_numbers_as_a_table(page: Page, console, game_api):
    game_api.register_with_character()
    play(game_api, "prepositions", "A2", wrong=5)
    play(game_api, wrong=6)
    play(game_api, level="B1", wrong=1)
    open_history(page)

    skill = page.get_by_label("Skill", exact=True)
    expect(skill).to_have_value("past_simple")
    expect(page.locator("#chart circle")).to_have_count(2)
    expect(page.locator("#chart-readout")).to_contain_text("B1 · 9 of 10 right (90%)")
    page.locator("#chart svg").hover(position={"x": 60, "y": 100})
    expect(page.locator("#chart-readout")).to_contain_text("A2 · 4 of 10 right (40%)")
    page.get_by_text("Show the numbers in a table").click()
    rows = page.get_by_role("table", name="Your Past Simple rounds, the oldest first").locator("tbody tr")
    expect(rows).to_have_count(2)
    expect(rows.nth(0)).to_contain_text("4 of 10")
    expect(rows.nth(1)).to_contain_text("90%")

    skill.select_option("prepositions")
    expect(page.locator("#chart circle")).to_have_count(1)
    skill.select_option("vocabulary_usage")
    expect(page.get_by_text("No answers in Vocabulary Usage yet.")).to_be_visible()
    expect(page.locator("#chart-data")).to_be_hidden()
    assert console.errors == []


def test_the_table_counts_what_was_tried_and_known(page: Page, console, game_api):
    game_api.register_with_character()
    play(game_api, wrong=3)
    open_history(page)

    table = page.get_by_role("table", name="Questions tried and right, by skill and level")
    row = table.get_by_role("row", name=re.compile("^Past Simple"))
    expect(row.get_by_role("cell")).to_have_text(["–not yet", "10/357 right", "–not yet", "–not yet"])
    assert console.errors == []


def test_the_days_are_those_of_the_players_time_zone(browser: Browser, base_url, game_api):
    game_api.register_with_character()
    done = play(game_api, answers=1)
    # Half past ten in the evening in London is already the next day in Istanbul
    with next(app.dependency_overrides[get_db]()) as db:
        db.execute(update(ExerciseRound).values(finished_at=datetime(2026, 1, 2, 22, 30, tzinfo=timezone.utc)))
        db.commit()
    for zone, day in (("Europe/Istanbul", "3 Jan 2026"), ("Europe/London", "2 Jan 2026")):
        context = browser.new_context(base_url=base_url, timezone_id=zone)
        page = context.new_page()
        logged_in(page)
        page.goto(HISTORY)
        expect(page.locator("#rounds-list time")).to_have_text(day)
        expect(page.locator("#chart-readout")).to_contain_text(day)
        page.goto(f"{HISTORY}?round={done['id']}")
        expect(page.locator("#round-score")).to_contain_text(day)
        context.close()


# --- rounds of mistakes -------------------------------------------------------------------------


def test_the_mistakes_can_be_practised_until_none_is_left(page: Page, console, game_api):
    game_api.register_with_character()
    done = play(game_api, wrong=2)
    open_history(page)
    # Only one place has mistakes: there is nothing to choose
    expect(page.locator("#mistakes-sets")).to_be_hidden()

    page.get_by_role("button", name="Practise my mistakes").click()

    expect(page.get_by_role("heading", name="Question 1 of 2")).to_be_visible()
    open_id = game_api.call("GET", "/exercises/options").json()["open_round_id"]
    again = game_api.call("GET", f"/exercises/rounds/{open_id}").json()
    assert {exercise["id"] for exercise in again["exercises"]} == {exercise["id"] for exercise in done["exercises"][:2]}
    page.goto(HISTORY)
    # One round at a time
    expect(page.get_by_text("You have a round open.")).to_be_visible()
    expect(page.get_by_role("button", name="Practise my mistakes")).to_be_hidden()
    for exercise in again["exercises"]:
        answer_by_api(game_api, again, exercise)
    page.reload()
    expect(page.get_by_text("You have no mistakes left to practise. Well done!")).to_be_visible()
    expect(page.get_by_role("button", name="Practise my mistakes")).to_be_hidden()
    assert console.errors == []


def test_the_player_chooses_whose_mistakes_to_practise(page: Page, console, game_api):
    game_api.register_with_character()
    play(game_api, wrong=1)
    play(game_api, "prepositions", "B1", wrong=3)
    open_history(page)
    sets = page.get_by_role("list", name="Practise the mistakes of one skill and level").get_by_role("button")
    expect(sets).to_have_text(["Prepositions · B1: 3 questions", "Past Simple · A2: 1 question"])

    sets.nth(1).click()

    expect(page.get_by_role("heading", name="Past Simple · A2")).to_be_visible()
    expect(page.get_by_role("heading", name="Question 1 of 1")).to_be_visible()
    assert console.errors == []


def test_two_clicks_start_one_round(page: Page, console, game_api):
    game_api.register_with_character()
    play(game_api, wrong=1)
    open_history(page)
    sent = hold(page, ROUNDS)
    start = page.get_by_role("button", name="Practise my mistakes")

    start.click()
    wait_for(page, sent)
    start.click(force=True)
    page.wait_for_timeout(200)

    assert len(sent) == 1
    sent[0].continue_()
    expect(page.get_by_role("heading", name="Question 1 of 1")).to_be_visible()
    assert console.errors == []


def test_a_round_opened_in_another_tab_is_said_and_shown(page: Page, console, game_api):
    game_api.register_with_character()
    play(game_api, wrong=1)
    open_history(page)
    game_api.call("POST", "/exercises/rounds", json={})

    page.get_by_role("button", name="Practise my mistakes").press("Enter")

    expect(page.locator("#history-alert")).to_contain_text("You are already in a round.")
    # The pressed button is gone; the keyboard is not lost with it
    expect(page.get_by_role("link", name="Go on with it")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.get_by_role("heading", name="Question 1 of 10")).to_be_visible()


def test_mistakes_practised_in_another_tab_are_gone_here_as_well(page: Page, console, game_api):
    game_api.register_with_character()
    play(game_api, wrong=1)
    open_history(page)
    again = game_api.call("POST", "/exercises/rounds", json={"mistakes": True}).json()
    answer_by_api(game_api, again, again["exercises"][0])

    page.get_by_role("button", name="Practise my mistakes").press("Enter")

    expect(page.get_by_text("You have no mistakes left to practise. Well done!")).to_be_focused()
    expect(page.get_by_role("button", name="Practise my mistakes")).to_be_hidden()


def test_a_round_whose_answer_got_lost_is_gone_on_with(page: Page, console, game_api):
    """The server opened the round, but the page never heard of it."""
    game_api.register_with_character()
    play(game_api, wrong=1)
    open_history(page)
    opened: list[dict] = []

    def lose_the_answer(route) -> None:
        opened.append(route.fetch().json())
        route.abort()

    page.route(ROUNDS, lose_the_answer)
    start = page.get_by_role("button", name="Practise my mistakes")
    start.click()
    expect(page.locator("#history-alert")).to_contain_text("We did not get an answer from the server.")
    page.unroute(ROUNDS)

    start.click()
    page.get_by_role("link", name="Go on with it").click()

    expect(page.get_by_role("heading", name="Question 1 of 1")).to_be_visible()
    assert len(opened) == 1
    assert game_api.call("GET", "/exercises/options").json()["open_round_id"] == opened[0]["id"]


def test_a_lost_connection_leaves_the_button_usable(page: Page, console, game_api):
    game_api.register_with_character()
    play(game_api, wrong=1)
    open_history(page)
    page.route(ROUNDS, lambda route: route.abort())
    start = page.get_by_role("button", name="Practise my mistakes")

    start.click()

    expect(page.locator("#history-alert")).to_contain_text("We did not get an answer from the server.")
    page.unroute(ROUNDS)
    start.click()
    expect(page.get_by_role("heading", name="Question 1 of 1")).to_be_visible()


def test_half_an_answer_is_not_shown_as_an_empty_history(page: Page, console, game_api):
    game_api.register_with_character()
    play(game_api)
    logged_in(page)
    page.route(re.compile(r"/api/exercises/rounds\?"), lambda route: route.fulfill(json={}))

    page.goto(HISTORY)

    expect(page.get_by_text("Your practice history could not be loaded.")).to_be_visible()
    expect(page.get_by_role("heading", name="No rounds yet")).to_be_hidden()
    assert console.errors == []


def test_everything_fits_on_a_phone(page: Page, console, game_api):
    game_api.register_with_character()
    page.set_viewport_size(PHONE)
    done = play(game_api, "question_formation", "B2", wrong=2)
    play(game_api, "vocabulary_usage", "A1", wrong=1)
    open_history(page)
    page.get_by_text("Show the numbers in a table").click()
    assert no_wider_than_the_screen(page)
    # Not even in their own boxes do the tables have to be scrolled
    for box in page.locator(".sq-table-scroll").all():
        assert box.evaluate("(element) => element.scrollWidth <= element.clientWidth")

    page.goto(f"{HISTORY}?round={done['id']}")

    expect(page.locator("#round-questions > li")).to_have_count(10)
    assert no_wider_than_the_screen(page)
    assert console.errors == []
