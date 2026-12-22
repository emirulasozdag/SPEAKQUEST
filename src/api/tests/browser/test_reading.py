"""The reading corner (#188) in a real browser: a whole text, stopping and going on, the hard words,
the marked sentence, and all of it with the keyboard alone."""

import re

import pytest
from playwright.sync_api import Page, expect

from app.content.reading import ReadingText, Statement, load_reading
from app.models.player import EnglishLevel
from tests.browser.game import log_in

pytestmark = pytest.mark.browser

EMAIL = "player@example.com"
BANK = load_reading()
# The helper's player is an A2 player
TEXTS = BANK.levels[EnglishLevel.A2]
TEXT = TEXTS[0]
LABELS = {"true": "True", "false": "False", "not_given": "The text does not say"}


def label(answer: str) -> str:
    return LABELS.get(answer, answer)


def right(text: ReadingText, name: str) -> str:
    return str(text.by_id[name].answer)


def wrong(text: ReadingText, name: str) -> str:
    return next(option for option in text.by_id[name].options if option != right(text, name))


@pytest.fixture
def player(page: Page, game_api) -> Page:
    game_api.register_with_character()
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    return page


def open_text(page: Page, text: ReadingText = TEXT) -> None:
    page.goto(f"/pages/reading.html?text={text.id}")
    expect(page.get_by_role("heading", name=text.title, level=1)).to_be_visible()


def choose(page: Page, option: str) -> None:
    page.get_by_role("radio", name=label(option), exact=True).check()
    page.get_by_role("button", name="Check").click()


def test_a_whole_text_from_the_dashboard_to_the_shelf(player, console):
    page = player
    page.get_by_role("link", name="Practise reading").click()
    expect(page.get_by_role("heading", name="Reading corner", level=1)).to_be_visible()
    expect(page.get_by_label("Level")).to_have_value("A2")
    expect(page.locator("#reading-list").get_by_role("listitem")).to_have_count(len(TEXTS))
    expect(page.get_by_text(f"0 of {len(TEXTS)} texts read")).to_be_visible()
    page.get_by_role("link", name="Read this text").click()
    expect(page.get_by_role("heading", name=TEXT.title, level=1)).to_be_visible()

    total = len(TEXT.questions)
    for number, (name, question) in enumerate(TEXT.by_id.items(), start=1):
        expect(page.get_by_text(f"Question {number} of {total}")).to_be_visible()
        # Nothing is marked before the answer
        expect(page.locator("#reading-body mark")).to_have_count(0)
        choose(page, wrong(TEXT, name) if number == 1 else right(TEXT, name))
        result = page.locator("#reading-result")
        expect(result).to_be_focused()
        expect(result).to_contain_text("Not quite." if number == 1 else "That's right!")
        if number == 1:
            expect(result).to_contain_text(f"Right answer: {label(right(TEXT, name))}")
        if question.evidence:
            expect(page.locator("#reading-body mark")).to_have_text(question.evidence)
        else:
            expect(page.locator("#reading-body mark")).to_have_count(0)
            expect(result).to_contain_text(question.note_tr)
        page.get_by_role("button", name="Next question" if number < total else "See how you did").click()

    expect(page.get_by_role("heading", name="Text finished")).to_be_focused()
    expect(page.get_by_text(f"You got {total - 1} of {total} questions right.")).to_be_visible()
    expect(page.locator("#reading-answers").locator("> li")).to_have_count(total)

    page.get_by_role("link", name="Choose another text").click()
    item = page.locator("#reading-list").get_by_role("listitem").first
    expect(item).to_contain_text(f"✓ Read · {total - 1} of {total} right")
    expect(page.get_by_text(f"1 of {len(TEXTS)} texts read")).to_be_visible()
    expect(page.locator("#reading-suggested-name")).to_have_text(TEXTS[1].title)
    assert console.errors == []


def test_a_text_goes_on_where_the_player_stopped(player, console):
    page = player
    open_text(page)
    choose(page, right(TEXT, "q1"))
    expect(page.locator("#reading-result")).to_be_visible()

    page.goto("/pages/reading.html")
    expect(page.get_by_role("heading", name="Go on reading")).to_be_visible()
    page.get_by_role("link", name="Continue reading").click()

    expect(page.get_by_text(f"Question 2 of {len(TEXT.questions)}")).to_be_visible()
    expect(page.locator("#reading-question")).to_have_text(TEXT.by_id["q2"].question)
    assert console.errors == []


def test_a_finished_text_shows_its_answers_and_their_sentences(player, game_api, console):
    page = player
    for name in TEXT.by_id:
        game_api.call("POST", f"/reading/texts/{TEXT.id}/answers", json={"question_id": name, "answer": right(TEXT, name)})
    open_text(page)
    expect(page.get_by_text(f"You got all {len(TEXT.questions)} questions right.")).to_be_visible()
    expect(page.get_by_role("button", name="Check")).to_be_hidden()

    proven = [question.evidence for question in TEXT.questions if question.evidence]
    buttons = page.get_by_role("button", name="Show it in the text")
    expect(buttons).to_have_count(len(proven))
    for number in (0, len(proven) - 1):
        buttons.nth(number).click()
        expect(page.locator("#reading-body mark")).to_have_text(proven[number])
        expect(page.locator("#reading-body mark")).to_be_focused()
        expect(page.locator("#reading-body mark")).to_be_in_viewport()
    assert console.errors == []


def test_a_hard_word_opens_and_closes(player, console):
    page = player
    open_text(page)
    first, second = TEXT.words[0], TEXT.words[1]
    words = page.locator("#reading-body").get_by_role("button")
    expect(words).to_have_count(len(TEXT.words))
    note = page.locator(".sq-gloss-note")

    words.filter(has_text=first.word).first.click()
    expect(note).to_contain_text(first.meaning)
    expect(note.locator("[lang=tr]")).to_have_text(first.turkish)
    expect(page.locator("#reading-word-live")).to_contain_text(first.meaning)

    # One at a time
    page.locator("#reading-body").get_by_role("button", name=second.word, exact=True).click()
    expect(note).to_have_count(1)
    expect(note).to_contain_text(second.meaning)
    page.keyboard.press("Escape")
    expect(note).to_have_count(0)
    expect(page.locator(".sq-gloss[aria-expanded=true]")).to_have_count(0)
    # The text itself is whole
    assert page.locator("#reading-body > p").all_inner_texts() == TEXT.paragraphs
    assert console.errors == []


def test_the_keyboard_is_enough(player, console):
    page = player
    page.goto("/pages/reading.html")
    page.get_by_role("link", name="Read this text").focus()
    page.keyboard.press("Enter")
    expect(page.get_by_role("heading", name=TEXT.title, level=1)).to_be_visible()

    # Tab goes through the hard words, in the order of the text, to the answers
    page.locator("[data-reading-back]").first.focus()
    for _ in TEXT.words:
        page.keyboard.press("Tab")
        expect(page.locator(".sq-gloss:focus")).to_have_count(1)
    page.keyboard.press("Enter")
    expect(page.locator(".sq-gloss-note")).to_be_visible()
    page.keyboard.press("Tab")
    options = TEXT.options(TEXT.by_id["q1"])
    expect(page.get_by_role("radio").first).to_be_focused()
    page.keyboard.press("Space")
    for _ in range(options.index(right(TEXT, "q1"))):
        page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")

    expect(page.locator("#reading-result")).to_be_focused()
    expect(page.locator("#reading-result")).to_contain_text("That's right!")
    page.keyboard.press("Tab")
    page.keyboard.press("Tab")
    expect(page.get_by_role("button", name="Next question")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("#reading-question")).to_be_focused()
    expect(page.locator("#reading-question")).to_have_text(TEXT.by_id["q2"].question)
    assert console.errors == []


def test_nothing_is_sent_without_a_choice(player, console):
    page = player
    open_text(page)
    page.get_by_role("button", name="Check").click()

    expect(page.get_by_text("Choose an answer first.")).to_be_visible()
    expect(page.get_by_role("radio").first).to_be_focused()
    page.get_by_role("radio").first.check()
    expect(page.get_by_text("Choose an answer first.")).to_be_hidden()
    assert console.errors == []


def test_a_lost_connection_keeps_the_choice(player):
    page = player
    open_text(page)
    page.route("**/api/reading/texts/*/answers", lambda route: route.abort())
    choose(page, right(TEXT, "q1"))
    expect(page.get_by_text("Your answer could not be checked. Please try again.")).to_be_visible()
    expect(page.get_by_role("radio", name=label(right(TEXT, "q1")), exact=True)).to_be_checked()

    page.unroute("**/api/reading/texts/*/answers")
    page.get_by_role("button", name="Check").click()

    expect(page.locator("#reading-result")).to_contain_text("That's right!")
    expect(page.get_by_text("Your answer could not be checked. Please try again.")).to_be_hidden()


def test_another_level_stays_after_reading_one_of_its_texts(player, console):
    page = player
    page.goto("/pages/reading.html")
    page.get_by_label("Level").select_option("B2")
    text = BANK.levels[EnglishLevel.B2][2]
    page.get_by_role("link", name=text.title).click()
    expect(page.get_by_role("heading", name=text.title, level=1)).to_be_visible()

    page.get_by_role("link", name="← All texts").click()

    expect(page.get_by_label("Level")).to_have_value("B2")
    expect(page.locator("#reading-list").get_by_role("listitem")).to_have_count(len(BANK.levels[EnglishLevel.B2]))
    assert console.errors == []


def test_an_unknown_text_leads_back_to_the_shelf(player, console):
    page = player
    page.goto("/pages/reading.html?text=a1_nothing")
    expect(page.get_by_text("This text does not exist.")).to_be_visible()
    page.get_by_role("link", name="Go to the reading corner").click()
    expect(page.get_by_role("heading", name="Reading corner", level=1)).to_be_visible()
    assert console.errors == []


@pytest.mark.parametrize("pixels", [360, 768, 1280])
def test_the_longest_text_fits_the_screen(player, console, pixels):
    page = player
    page.set_viewport_size({"width": pixels, "height": 800})
    text = max(BANK.texts, key=lambda one: one.word_count)
    open_text(page, text)
    name = next(name for name, question in text.by_id.items() if question.type == "find")
    for before in list(text.by_id)[: list(text.by_id).index(name)]:
        choose(page, right(text, before))
        page.get_by_role("button", name="Next question").click()
    expect(page.get_by_role("radio")).to_have_count(4)
    page.locator(".sq-gloss").last.click()

    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    assert any(question.answer == Statement.NOT_GIVEN for question in text.questions)
    assert console.errors == []


# --- the badge, and the text in the player's own words --------------------------------------------


def finish(game_api, text: ReadingText) -> None:
    for name in text.by_id:
        game_api.call("POST", f"/reading/texts/{text.id}/answers", json={"question_id": name, "answer": right(text, name)})


def test_the_fifth_text_earns_a_badge(player, game_api, console):
    page = player
    for text in TEXTS[:4]:
        finish(game_api, text)
    fifth = TEXTS[4]
    names = list(fifth.by_id)
    for name in names[:-1]:
        game_api.call("POST", f"/reading/texts/{fifth.id}/answers", json={"question_id": name, "answer": right(fifth, name)})
    open_text(page, fifth)
    choose(page, right(fifth, names[-1]))

    expect(page.get_by_text("New badge: Bookworm.")).to_be_visible()
    page.goto("/pages/dashboard.html")
    expect(page.locator(".sq-badge", has_text="Bookworm")).to_contain_text("Earned")
    assert console.errors == []


def test_the_ai_teacher_reads_the_players_own_words(player, game_api, use_ai, console):
    page = player
    use_ai(
        '{"match": "yes", "comment": "Good! You understood the main idea.", "corrections": [{"original": '
        '"It are about flowers", "corrected": "It is about flowers", "explanation": "It ile is kullanılır."}]}'
    )
    finish(game_api, TEXT)
    open_text(page)
    box = page.get_by_label("What is the text about?")

    box.fill("Flowers.")
    page.get_by_role("button", name="Ask the AI teacher").click()
    expect(page.get_by_text("Write at least 5 words.")).to_be_visible()
    expect(box).to_be_focused()

    box.fill("It are about flowers and water.")
    page.get_by_role("button", name="Ask the AI teacher").click()
    result = page.locator("#reading-retell-result")
    expect(result).to_be_focused()
    expect(result).to_contain_text("That is what the text says.")
    expect(result).to_contain_text("You understood the main idea.")
    expect(result.locator("strong", has_text="It is about flowers")).to_be_visible()
    expect(result.locator("[lang=tr]")).to_contain_text("It ile is kullanılır.")
    expect(page.get_by_text("Write at least 5 words.")).to_be_hidden()
    assert console.errors == []


def test_without_the_ai_the_words_stay_and_the_page_works(player, game_api, console):
    from app.main import app
    from app.services.ai.client import get_ai_client

    app.dependency_overrides[get_ai_client] = lambda: None
    page = player
    finish(game_api, TEXT)
    open_text(page)
    box = page.get_by_label("What is the text about?")
    box.fill("It is about flowers and water.")
    page.get_by_role("button", name="Ask the AI teacher").click()

    expect(page.get_by_text("The AI teacher is not set up on this server.")).to_be_visible()
    expect(box).to_have_value("It is about flowers and water.")
    page.get_by_role("button", name="Show it in the text").first.click()
    expect(page.locator("#reading-body mark")).to_have_count(1)
    assert console.errors == []
