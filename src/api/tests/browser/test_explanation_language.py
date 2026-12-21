"""Browser test for the explanation language (#133): chosen on the profile page, kept per mistake."""

import re

import pytest
from playwright.sync_api import Page, expect

from tests.ai_fakes import reply_json
from tests.browser.game import FIRST_MESSAGE, FIRST_REPLY, log_in

pytestmark = pytest.mark.browser

EMAIL = "player@example.com"
ENGLISH_NOTE = "Use the third person form with he, she and it."
ENGLISH_REPLY = reply_json(
    npc_reply="Oh, that is interesting! Where does she work?",
    detected_errors=[
        {
            "category": "present_simple",
            "original": "my sister work in a bank",
            "corrected": "my sister works in a bank",
            "explanation": ENGLISH_NOTE,
        }
    ],
    correctly_used=[],
    feedback="Nearly there.",
    suggested_story_action="continue",
    objectives_met=[],
)


def test_a_player_chooses_english_and_earlier_turkish_notes_stay_turkish(page: Page, console, game_api, use_ai):
    use_ai(FIRST_REPLY, ENGLISH_REPLY)
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    game_api.say(FIRST_MESSAGE)
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))

    page.get_by_role("link", name="Profile").click()
    language = page.get_by_label("Explanations in:")
    expect(language).to_have_value("tr")
    language.select_option("en")
    page.get_by_role("button", name="Save changes").click()
    expect(page.get_by_text("Your character was saved.")).to_be_visible()
    assert game_api.call("GET", "/player/profile").json()["explanation_language"] == "en"

    game_api.say("My sister work in a bank.")
    page.goto("/pages/progress.html")
    mistakes = page.locator("section", has=page.get_by_role("heading", name="Mistakes you make most"))
    expect(mistakes.locator('[lang="en"]')).to_have_text(f"Explanation: {ENGLISH_NOTE}")
    expect(mistakes.locator('[lang="tr"]')).to_have_text("Açıklama: Tekil öznelerle 'is' kullanılır.")
    assert console.errors == []


def test_the_character_form_offers_both_languages_with_turkish_first(page: Page, console, game_api):
    game_api.register()
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/character\.html$"))

    language = page.get_by_label("Explanations in:")

    expect(language).to_have_value("tr")
    assert language.locator("option").all_text_contents() == ["Türkçe", "English"]
    page.get_by_label("Character name").fill("Deniz")
    language.select_option("en")
    page.get_by_role("button", name="Move to London").click()
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    assert game_api.call("GET", "/player/profile").json()["explanation_language"] == "en"
    assert console.errors == []
