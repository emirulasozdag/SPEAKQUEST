"""Help under an NPC line (#137): the line more simply or in Turkish, kept after a reload."""

import json
import re

import pytest
from playwright.sync_api import Page, expect

from app.services.ai.client import AiError
from tests.browser.game import log_in

pytestmark = pytest.mark.browser

SIMPLER = "Hi! I am Alex. I live next door."
TURKISH = "Merhaba! Ben Alex. Yan dairede oturuyorum."


@pytest.fixture
def in_conversation(page: Page, game_api):
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    log_in(page, "player@example.com")
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    page.get_by_role("link", name="Continue quest").click()
    expect(page.get_by_role("heading", name="Meet Your Neighbour")).to_be_visible()
    return page


def test_the_player_gets_the_line_more_simply_and_in_turkish(in_conversation: Page, console, use_ai):
    page = in_conversation
    fake = use_ai(json.dumps({"text": SIMPLER}), json.dumps({"text": TURKISH}))
    help_button = page.get_by_role("button", name="Help with Alex's line")

    expect(help_button).to_have_attribute("aria-expanded", "false")
    help_button.click()
    expect(help_button).to_have_attribute("aria-expanded", "true")
    page.get_by_role("button", name="Say it more simply").click()
    expect(page.get_by_text(f"More simply: {SIMPLER}")).to_be_visible()
    page.get_by_role("button", name="Türkçesi").click()
    turkish = page.locator(".sq-line-help-text[data-kind='turkish'] [lang='tr']")
    expect(turkish).to_have_text(TURKISH)
    # Each kind is asked once; the button for it is used up
    expect(page.get_by_role("button", name="Say it more simply")).to_be_disabled()

    page.reload()
    expect(page.get_by_text(f"More simply: {SIMPLER}")).to_be_visible()
    expect(page.locator("[lang='tr']").filter(has_text=TURKISH)).to_be_visible()
    assert len(fake.calls) == 2


def test_without_the_ai_the_player_reads_a_calm_note_and_can_go_on(in_conversation: Page, console, use_ai):
    page = in_conversation
    # The provider rejected the key: a setup problem that trying again does not fix
    use_ai(AiError("auth"))
    page.get_by_role("button", name="Help with Alex's line").click()
    page.get_by_role("button", name="Türkçesi").click()

    expect(page.get_by_text("Help is not set up on this server right now.")).to_be_visible()
    expect(page.get_by_role("button", name="Türkçesi")).to_be_enabled()
    expect(page.get_by_label("Your reply")).to_be_enabled()
