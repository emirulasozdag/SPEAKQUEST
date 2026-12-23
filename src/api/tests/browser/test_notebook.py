"""Browser checks for the teaching parts of the London notebook on the dialogue page: the red
pencil on the player's own words, writing the corrected sentence again, hints and word cards."""

import re

import pytest
from playwright.sync_api import Page, expect

from tests.ai_fakes import reply_json
from tests.browser.game import FIRST_MESSAGE, FIRST_REPLY, SECOND_MESSAGE, SECOND_REPLY, log_in

pytestmark = pytest.mark.browser

EMAIL = "player@example.com"


@pytest.fixture
def in_conversation(page: Page, game_api):
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    page.get_by_role("link", name="Continue quest").click()
    expect(page.get_by_role("heading", name="Meet Your Neighbour")).to_be_visible()
    return page


def test_the_red_pencil_writes_the_correction_above_the_mistake(in_conversation: Page, console, use_ai):
    page = in_conversation
    use_ai(FIRST_REPLY)
    reply = page.get_by_label("Your reply")
    reply.fill(FIRST_MESSAGE)
    reply.press("Enter")

    line = page.locator(".sq-bubble-player").last
    mark = line.locator(".sq-pencil")
    expect(mark).to_have_count(1)
    expect(mark).to_contain_text("my name are Deniz")
    # Closed: the mistake is only underlined, its correction is not shown
    badge = page.get_by_role("log").get_by_role("button", name="1 correction")
    badge.click()
    expect(line.locator(".sq-pencil-fix")).to_have_css("opacity", "0")

    badge.click()
    expect(line).to_have_class(re.compile(r"\bis-revealed\b"))
    expect(line.locator(".sq-pencil-fix")).to_have_css("opacity", "1")
    expect(line.locator(".sq-pencil-fix")).to_have_text("my name is Deniz")

    # The two goals this message met are ticked in
    expect(page.locator(".sq-goal.is-new")).to_have_count(2)

    page.get_by_role("button", name="Write it correctly").click()
    expect(reply).to_have_value("Hi Alex, my name is Deniz. I am from Izmir.")
    expect(reply).to_be_focused()
    assert console.errors == []


def test_a_hint_names_the_next_goal_and_starts_a_sentence(in_conversation: Page, console):
    page = in_conversation
    hint = page.get_by_role("button", name="Stuck? Get a hint")
    expect(hint).to_have_attribute("aria-expanded", "false")

    hint.click()

    expect(page.get_by_text("Next goal: Greet Alex.")).to_be_visible()
    starters = page.get_by_role("group", name="Start your sentence with:")
    # The starters fit the goal the hint names, not another goal of the quest
    expect(starters.get_by_role("button", name="Every morning I …")).to_have_count(0)
    starters.get_by_role("button", name="Nice to meet you, …").click()
    expect(page.get_by_label("Your reply")).to_have_value("Nice to meet you, ")
    page.get_by_role("button", name="Hide the hint").click()
    expect(page.get_by_text("Next goal: Greet Alex.")).to_be_hidden()
    assert console.errors == []


def test_a_word_card_turns_to_show_its_meaning(in_conversation: Page, console):
    page = in_conversation
    card = page.locator("#culture-panel").get_by_role("button", name=re.compile(r"^flat"))
    expect(card).to_have_attribute("aria-expanded", "false")
    expect(card.get_by_text("British English for an apartment", exact=False)).to_be_hidden()

    card.click()

    expect(card).to_have_attribute("aria-expanded", "true")
    expect(card.get_by_text("British English for an apartment", exact=False)).to_be_visible()
    # The phrase stays on the back, so word and meaning are seen together
    expect(card.get_by_text("flat", exact=True)).to_be_visible()
    assert console.errors == []


# --- the teaching core (#120) ---------------------------------------------------------------------


def say(page: Page, message: str) -> None:
    reply = page.get_by_label("Your reply")
    reply.fill(message)
    reply.press("Enter")
    expect(reply).to_have_value("")


def test_the_comment_and_the_skills_used_well_stay_after_a_reload(in_conversation: Page, console, use_ai):
    page = in_conversation
    use_ai(FIRST_REPLY, SECOND_REPLY)
    say(page, FIRST_MESSAGE)
    say(page, SECOND_MESSAGE)
    first, second = (page.locator(".sq-turn-feedback").nth(index) for index in range(2))

    for reloaded in (False, True):
        if reloaded:
            page.reload()
        expect(first.get_by_text("Nice greeting! Remember: my name is.")).to_be_visible()
        expect(first.locator('[lang="tr"]')).to_have_text("Açıklama: Tekil öznelerle 'is' kullanılır.")
        expect(first.get_by_text("Well used")).to_have_count(0)
        expect(second.get_by_text("Perfect sentence.")).to_be_visible()
        expect(second.get_by_text("Well used: Present Simple", exact=True)).to_be_visible()
    assert console.errors == []


def test_only_the_first_correction_of_a_conversation_starts_open(in_conversation: Page, console, use_ai):
    page = in_conversation
    use_ai(FIRST_REPLY, FIRST_REPLY)
    say(page, FIRST_MESSAGE)
    say(page, FIRST_MESSAGE)

    badges = page.get_by_role("log").get_by_role("button", name="1 correction")
    for reloaded in (False, True):
        if reloaded:
            page.reload()
        expect(badges).to_have_count(2)
        expect(badges.nth(0)).to_have_attribute("aria-expanded", "true")
        expect(badges.nth(1)).to_have_attribute("aria-expanded", "false")
    assert console.errors == []


def test_an_unclear_message_gets_a_reason_and_opens_the_hint(in_conversation: Page, console, use_ai):
    page = in_conversation
    reason = "I could not tell who you mean. For example: 'I live with my sister.'"
    unclear = {"communication_success": False, "detected_errors": [], "objectives_met": []}
    use_ai(reply_json(**unclear, feedback=reason), reply_json(**unclear, feedback=""), SECOND_REPLY)
    hint = page.locator("#hint-panel")
    log = page.get_by_role("log")
    expect(hint).to_be_hidden()

    say(page, "Banana window yesterday.")
    for reloaded in (False, True):
        if reloaded:
            page.reload()
        expect(log.get_by_text("✗ Alex did not fully understand.")).to_be_visible()
        expect(log.get_by_text(reason)).to_be_visible()
        expect(hint).to_be_visible()
        expect(page.get_by_role("button", name="Hide the hint")).to_have_attribute("aria-expanded", "true")

    # Without a reason from the AI the player still gets advice
    say(page, "Window banana.")
    expect(log.get_by_text("Try saying it another way, in one short and complete sentence.")).to_be_visible()

    # The next message that is understood puts the hint away again
    say(page, SECOND_MESSAGE)
    expect(hint).to_be_hidden()
    assert console.errors == []


def test_a_hint_the_player_opened_stays_open(in_conversation: Page, console, use_ai):
    page = in_conversation
    use_ai(reply_json(communication_success=False, detected_errors=[], objectives_met=[]), SECOND_REPLY)
    page.get_by_role("button", name="Stuck? Get a hint").click()

    say(page, "Banana window yesterday.")
    say(page, SECOND_MESSAGE)

    expect(page.locator(".sq-turn-feedback")).to_have_count(2)
    expect(page.locator("#hint-panel")).to_be_visible()
    assert console.errors == []


def test_a_mistake_made_only_in_practice_is_listed_without_a_count(in_conversation: Page, console, use_ai, game_api):
    use_ai(FIRST_REPLY)
    game_api.call("POST", "/dialogue/message", json={"message": FIRST_MESSAGE, "practice": True})
    use_ai(SECOND_REPLY)
    game_api.call("POST", "/dialogue/message", json={"message": SECOND_MESSAGE})

    in_conversation.goto("/pages/progress.html")

    expect(in_conversation.locator("#mistake-list").get_by_text("Present Simple · only in practice")).to_be_visible()
    assert console.errors == []


def test_a_corrected_sentence_sent_again_is_marked_as_practice(in_conversation: Page, console, use_ai, game_api):
    def present_simple() -> tuple[int, int]:
        skill = game_api.call("GET", "/learning/skills").json()["skills"][0]
        return skill["correct_count"], skill["error_count"]

    page = in_conversation
    use_ai(FIRST_REPLY, SECOND_REPLY, SECOND_REPLY)
    say(page, FIRST_MESSAGE)
    page.get_by_role("button", name="Write it correctly").click()
    page.get_by_label("Your reply").press("Enter")
    note = page.get_by_role("log").get_by_text("Practice · not counted in your scores")
    expect(note).to_have_count(1)
    assert present_simple() == (0, 1)

    # The button's sentence replaced by the player's own words: a normal message that counts
    page.get_by_role("button", name="Write it correctly").click()
    say(page, SECOND_MESSAGE)
    expect(page.locator(".sq-bubble-player")).to_have_count(3)
    expect(note).to_have_count(1)
    assert present_simple() == (1, 1)

    page.reload()
    expect(note).to_have_count(1)
    assert console.errors == []
