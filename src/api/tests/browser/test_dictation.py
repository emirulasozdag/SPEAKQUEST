"""Listen and write (#187) with a fake voice: `window.spoken` collects what would be read aloud."""

import re

import pytest
from playwright.sync_api import Page, expect

from app.content.dictation import load_dictation
from app.engines.dictation import ROUND_SIZE
from tests.browser.game import log_in
from tests.browser.test_listening import BRITISH, FAKE_VOICE, NO_SPEECH_SUPPORT, TURKISH_ONLY

pytestmark = pytest.mark.browser

EMAIL = "player@example.com"
SENTENCES = {sentence.text: sentence for sentence in load_dictation().by_id.values()}


@pytest.fixture
def open_page(page: Page, game_api):
    """open_page(script): the page of a new A2 player in a browser with that voice."""

    def go(script: str = FAKE_VOICE.replace("VOICES", BRITISH)) -> Page:
        page.add_init_script(script)
        game_api.register_with_character()
        log_in(page, EMAIL)
        expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
        page.get_by_role("link", name="Practise listening").click()
        expect(page.get_by_role("heading", name="Listen and write", level=1)).to_be_visible()
        return page

    return go


def spoken(page: Page, times: int) -> str:
    """The sentence read last, once the voice has started `times` times."""
    page.wait_for_function("times => window.spoken.length === times", arg=times)
    return page.evaluate("window.spoken.at(-1)")


def answer(page: Page, text: str) -> None:
    page.get_by_label("What did you hear?").fill(text)
    page.get_by_label("What did you hear?").press("Enter")


def test_a_whole_round(open_page, console):
    page = open_page()
    expect(page.get_by_label("Level")).to_have_value("A2")
    expect(page.get_by_text(f"Sentence 1 of {ROUND_SIZE}")).to_be_visible()
    # Nothing is read before the player asks for it
    assert page.evaluate("window.spoken") == []
    page.get_by_role("button", name="Listen", exact=True).click()

    for number in range(1, ROUND_SIZE + 1):
        sentence = spoken(page, number)
        assert SENTENCES[sentence].id.startswith("a2_")
        expect(page.get_by_role("heading", name=f"{SENTENCES[sentence].npc.capitalize()} says:")).to_be_visible()
        # The sentence is nowhere to be read before the answer
        assert sentence not in page.locator("body").inner_text()
        # The last word of the first sentence is left out
        answer(page, sentence if number > 1 else sentence.rsplit(" ", 1)[0])
        result = page.locator("#dictation-result")
        expect(result).to_be_focused()
        expect(result.get_by_text(sentence)).to_be_visible()
        if number == 1:
            total = len(sentence.split())
            expect(result.get_by_text(f"You heard {total - 1} of {total} words.")).to_be_visible()
            missed = sentence.rsplit(" ", 1)[1].strip(".?!")
            expect(result.get_by_role("listitem").last).to_contain_text(f"missing: {missed}")
            first = sentence
        else:
            expect(result.get_by_text("You heard every word!")).to_be_visible()
        page.get_by_role("button", name="Next sentence" if number < ROUND_SIZE else "See how you did").click()

    expect(page.get_by_role("heading", name="Round finished")).to_be_focused()
    expect(page.get_by_text(f"{ROUND_SIZE - 1} of {ROUND_SIZE} sentences completely right.")).to_be_visible()
    expect(page.locator("#dictation-again-list").get_by_role("listitem")).to_have_count(1)
    expect(page.locator("#dictation-again-list")).to_contain_text(first)
    assert console.errors == []


def test_a_sentence_can_be_heard_again_slowly_and_stopped(open_page, console):
    page = open_page()
    page.get_by_role("button", name="Listen", exact=True).click()
    sentence = spoken(page, 1)
    normal = page.evaluate("window.lastUtterance.rate")
    page.get_by_role("button", name="Stop").click()
    expect(page.get_by_role("button", name="Stop")).to_have_count(0)

    page.get_by_role("button", name="Listen slowly").click()

    assert spoken(page, 2) == sentence
    assert page.evaluate("window.lastUtterance.rate") < normal
    page.evaluate("window.lastUtterance.onend()")
    expect(page.get_by_role("button", name="Listen slowly")).to_be_visible()
    # Also after the answer, to hear what was missed
    answer(page, "something else")
    page.get_by_role("button", name="Listen", exact=True).click()
    assert spoken(page, 3) == sentence
    assert console.errors == []


def test_the_text_is_hidden_until_the_player_asks_for_it(open_page, console):
    page = open_page()
    page.get_by_role("button", name="Listen", exact=True).click()
    sentence = spoken(page, 1)
    text = page.locator("#dictation-text")
    expect(text).to_be_hidden()

    page.get_by_role("button", name="Show the text").click()
    expect(text).to_have_text(sentence)
    expect(page.get_by_role("button", name="Hide the text")).to_have_attribute("aria-expanded", "true")
    page.get_by_role("button", name="Hide the text").click()
    expect(text).to_be_hidden()

    # After the answer the result shows the sentence
    page.get_by_role("button", name="Show the text").click()
    answer(page, sentence)
    expect(page.locator("#dictation-result")).to_be_visible()
    expect(text).to_be_hidden()
    expect(page.get_by_role("button", name="Show the text")).to_be_hidden()

    # The next sentence starts without its text
    page.get_by_role("button", name="Next sentence").click()
    expect(page.get_by_role("button", name="Show the text")).to_be_visible()
    expect(text).to_be_hidden()
    assert console.errors == []


def test_extra_and_different_words_are_marked(open_page, console):
    page = open_page()
    page.get_by_role("button", name="Listen", exact=True).click()
    words = spoken(page, 1).strip(".?!").split()

    answer(page, " ".join(["xylophone", *words[1:], "banana"]))

    items = page.locator("#dictation-result").get_by_role("listitem")
    expect(items.first).to_contain_text(f"you wrote xylophone, it was {words[0]}")
    expect(items.last).to_contain_text("extra: banana")
    assert console.errors == []


def test_an_empty_answer_is_not_checked_and_a_sentence_can_be_skipped(open_page, console):
    page = open_page()
    page.get_by_role("button", name="Check").click()
    expect(page.get_by_text("Write what you heard first.")).to_be_visible()
    expect(page.get_by_label("What did you hear?")).to_be_focused()

    page.get_by_role("button", name="Skip this sentence").click()

    expect(page.get_by_text(f"Sentence 2 of {ROUND_SIZE}")).to_be_visible()
    expect(page.get_by_text("Write what you heard first.")).to_be_hidden()
    # The next one is read by itself
    spoken(page, 1)
    assert console.errors == []


def test_another_level_starts_a_new_round(open_page, console):
    page = open_page()
    page.get_by_label("Level").select_option("B2")
    page.get_by_role("button", name="Start a new round").click()

    assert SENTENCES[spoken(page, 1)].id.startswith("b2_")
    expect(page.get_by_text(f"Sentence 1 of {ROUND_SIZE}")).to_be_visible()
    assert console.errors == []


def test_a_lost_connection_keeps_the_answer(open_page):
    page = open_page()
    page.route("**/api/dictation/check", lambda route: route.abort())
    answer(page, "I bought a plant")
    expect(page.get_by_text("Your answer could not be checked. Please try again.")).to_be_visible()
    expect(page.get_by_label("What did you hear?")).to_have_value("I bought a plant")
    expect(page.get_by_label("What did you hear?")).to_be_focused()

    page.unroute("**/api/dictation/check")
    page.get_by_role("button", name="Check").click()

    expect(page.locator("#dictation-result")).to_be_visible()
    expect(page.get_by_text("Your answer could not be checked. Please try again.")).to_be_hidden()


def test_a_sentence_that_cannot_be_played_does_not_end_the_round(open_page, console):
    page = open_page()
    page.get_by_role("button", name="Listen", exact=True).click()
    spoken(page, 1)
    page.evaluate("window.lastUtterance.onerror({ error: 'synthesis-failed' })")
    expect(page.get_by_text("The sentence could not be played.")).to_be_visible()

    page.get_by_role("button", name="Listen", exact=True).click()

    spoken(page, 2)
    expect(page.get_by_text("The sentence could not be played.")).to_be_hidden()
    assert console.errors == []


@pytest.mark.parametrize("script", [NO_SPEECH_SUPPORT, FAKE_VOICE.replace("VOICES", TURKISH_ONLY)])
def test_without_an_english_voice_the_page_says_so(open_page, console, script):
    page = open_page(script)
    expect(page.get_by_role("heading", name="Your browser cannot read this aloud")).to_be_visible()
    expect(page.get_by_role("button", name="Listen", exact=True)).to_be_hidden()
    expect(page.get_by_role("button", name="Start a new round")).to_be_hidden()
    page.get_by_role("link", name="Back to progress").click()
    expect(page).to_have_url(re.compile(r"/pages/progress\.html$"))
    assert console.errors == []
