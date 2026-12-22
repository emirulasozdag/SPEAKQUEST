"""The chat page (#139): talking again with Alex after Meet Your Neighbour, without goals."""

import re

import pytest
from playwright.sync_api import Page, Route, expect

from app.engines.free_chat import MAX_CHAT_MESSAGES
from tests.ai_fakes import reply_json
from tests.browser.game import all_goals_reply, log_in

pytestmark = pytest.mark.browser

CHAT_REPLY = reply_json(npc_reply="That sounds fun! What else did you do?")
GOODBYE = reply_json(npc_reply="It was lovely to chat with you. See you soon!", detected_errors=[])


@pytest.fixture
def knows_alex(page: Page, game_api, use_ai):
    use_ai(all_goals_reply("meet_your_neighbor"))
    game_api.register_with_character()
    game_api.finish("meet_your_neighbor", ("help_alex_move", "help"))
    log_in(page, "player@example.com")
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    return page


def ended_chat(game_api, use_ai) -> dict:
    """A chat that is over and still listed, because the player said something in it."""
    chat = game_api.call("POST", "/chats", json={"npc_slug": "alex"}).json()
    use_ai(CHAT_REPLY)
    game_api.call("POST", f"/chats/{chat['id']}/messages", json={"message": "Yesterday I played football."})
    return game_api.call("POST", f"/chats/{chat['id']}/finish").json()


def test_the_map_offers_a_chat_with_the_character_of_a_finished_quest(knows_alex: Page, console):
    page = knows_alex
    page.goto("/pages/map.html")
    page.get_by_role("button", name=re.compile(r"^Linden House")).click()

    page.get_by_role("link", name="Chat with Alex").click()

    expect(page).to_have_url(re.compile(r"/pages/chat\.html$"))
    expect(page.get_by_role("button", name="Start a chat with Alex")).to_be_visible()
    # Olivia's quest is not finished: she is not offered
    expect(page.get_by_role("button", name="Start a chat with Olivia")).to_have_count(0)
    assert console.errors == []


def test_a_chat_is_corrected_like_a_quest_and_ends_with_a_summary(knows_alex: Page, console, use_ai):
    page = knows_alex
    page.goto("/pages/chat.html")
    page.get_by_label("What would you like to practise?").select_option("past_simple")
    page.get_by_role("button", name="Start a chat with Alex").click()

    expect(page.get_by_role("heading", name="Chat with Alex")).to_be_visible()
    expect(page.locator("#chat-topic-line")).to_have_text("Practising: Past Simple")
    expect(page.locator("#conversation")).to_contain_text("What did you do yesterday?")
    expect(page).to_have_url(re.compile(r"/pages/chat\.html\?chat=\d+$"))

    use_ai(CHAT_REPLY)
    page.get_by_label("Your reply").fill("Last year I work in a restaurant.")
    page.get_by_role("button", name="Send").click()

    expect(page.get_by_text("That sounds fun! What else did you do?")).to_be_visible()
    expect(page.get_by_role("button", name="1 correction")).to_have_attribute("aria-expanded", "true")
    expect(page.locator(".sq-right").first).to_have_text("Last year I worked in a restaurant.")
    expect(page.locator("#chat-status")).to_have_text(f"You've sent 1 of {MAX_CHAT_MESSAGES} messages.")

    page.get_by_role("button", name="End the chat").click()
    page.get_by_role("dialog").get_by_role("button", name="End the chat").click()

    expect(page.get_by_role("heading", name="How the chat went")).to_be_focused()
    expect(page.locator("#chat-summary-numbers")).to_have_text("You sent 1 message; Alex understood 1.")
    expect(page.locator("#chat-summary-top")).to_have_text("Mistakes in this chat: 1. Most common type: Past Simple.")
    expect(page.locator("#chat-form")).to_be_hidden()
    expect(page.locator("#past-chats")).to_contain_text("Chat with Alex")
    assert console.errors == []


def test_the_last_message_brings_the_goodbye_and_the_summary(knows_alex: Page, console, game_api, use_ai):
    page = knows_alex
    chat = game_api.call("POST", "/chats", json={"npc_slug": "alex"}).json()
    use_ai(*[CHAT_REPLY] * (MAX_CHAT_MESSAGES - 1))
    for number in range(MAX_CHAT_MESSAGES - 1):
        assert game_api.call("POST", f"/chats/{chat['id']}/messages", json={"message": f"Hello {number}."}).status_code == 200

    page.goto("/pages/chat.html")
    # The open chat is opened again
    expect(page.locator("#chat-status")).to_have_text("You can send one more message. Then Alex will say goodbye.")
    use_ai(GOODBYE)
    page.get_by_label("Your reply").fill("I have to go now.")
    page.get_by_role("button", name="Send").click()

    expect(page.get_by_text("It was lovely to chat with you. See you soon!")).to_be_visible()
    expect(page.locator("#chat-status")).to_have_text("This chat has ended.")
    expect(page.get_by_role("heading", name="How the chat went")).to_be_focused()
    expect(page.locator("#chat-form")).to_be_hidden()
    assert console.errors == []


def test_the_page_says_that_alex_is_writing(knows_alex: Page, console, use_ai):
    page = knows_alex
    page.goto("/pages/chat.html")
    page.get_by_role("button", name="Start a chat with Alex").click()
    reply = page.get_by_label("Your reply")
    use_ai(CHAT_REPLY, CHAT_REPLY)
    reply.fill("Last year I work in a restaurant.")
    reply.press("Enter")
    rewrite = page.get_by_role("button", name="Write it correctly")
    expect(rewrite).to_be_enabled()

    held: list[Route] = []
    page.route("**/api/chats/*/messages", lambda route: held.append(route))
    reply.fill("It was fun.")
    reply.press("Enter")

    expect(page.locator("#pending-turn").get_by_text("Alex is writing…")).to_be_visible()
    expect(page.locator("#typing-status")).to_have_text("Alex is writing…")
    expect(page.locator("#chat-send")).to_have_text("Sending…")
    # It would write into the reply box, which is cleared when the answer arrives
    expect(rewrite).to_be_disabled()
    held[0].continue_()
    expect(page.locator("#chat-send")).to_have_text("Send")
    expect(page.locator("#pending-turn")).to_be_hidden()
    expect(page.locator("#typing-status")).to_have_text("")
    expect(rewrite.first).to_be_enabled()
    assert console.errors == []


def test_a_mistake_made_in_a_chat_leads_to_the_chats(knows_alex: Page, console, game_api, use_ai):
    page = knows_alex
    chat = game_api.call("POST", "/chats", json={"npc_slug": "alex"}).json()
    use_ai(CHAT_REPLY)
    game_api.call("POST", f"/chats/{chat['id']}/messages", json={"message": "Last year I work in a restaurant."})
    page.goto("/pages/errors.html")

    page.get_by_role("link", name="View conversation").click()

    expect(page).to_have_url(re.compile(r"/pages/chat\.html"))
    expect(page.get_by_role("heading", name="Chat with Alex")).to_be_visible()
    assert console.errors == []


def test_a_new_player_is_told_to_finish_a_quest_first(page: Page, console, game_api):
    game_api.register_with_character()
    log_in(page, "player@example.com")
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))

    page.goto("/pages/chat.html")

    expect(page.get_by_text("Finish a quest first")).to_be_visible()
    expect(page.locator("#past-chats")).to_have_text("No chats yet.")
    assert console.errors == []


def test_a_late_answer_stays_in_its_own_chat(knows_alex: Page, console, game_api, use_ai):
    """While a message is on its way the player cannot open another chat; the answer lands in its own."""
    page = knows_alex
    ended_chat(game_api, use_ai)
    chat = game_api.call("POST", "/chats", json={"npc_slug": "alex"}).json()
    page.goto("/pages/chat.html")
    expect(page).to_have_url(re.compile(rf"\?chat={chat['id']}$"))
    held = []
    page.route("**/api/chats/*/messages", lambda route: held.append(route))

    page.get_by_label("Your reply").fill("Yesterday I go to the park.")
    page.get_by_role("button", name="Send").click()
    expect(page.locator("#pending-turn")).to_be_visible()
    page.locator("#past-chats a").last.click()

    expect(page).to_have_url(re.compile(rf"\?chat={chat['id']}$"))
    use_ai(CHAT_REPLY)
    held[0].continue_()
    expect(page.get_by_text("That sounds fun! What else did you do?")).to_be_visible()
    expect(page).to_have_url(re.compile(rf"\?chat={chat['id']}$"))
    assert console.errors == []


def test_a_practice_sentence_stays_practice_after_a_409(knows_alex: Page, console, use_ai):
    page = knows_alex
    page.goto("/pages/chat.html")
    page.get_by_role("button", name="Start a chat with Alex").click()
    use_ai(CHAT_REPLY)
    page.get_by_label("Your reply").fill("Last year I work in a restaurant.")
    page.get_by_role("button", name="Send").click()
    expect(page.get_by_text("That sounds fun! What else did you do?")).to_be_visible()
    page.get_by_role("button", name="Write it correctly").click()
    sent = []

    def first_one_meets_another_tab(route):
        sent.append(route.request.post_data_json)
        if len(sent) == 1:
            route.fulfill(status=409, json={"detail": "This chat changed while your message was on its way. Nothing was saved."})
        else:
            route.continue_()

    page.route("**/api/chats/*/messages", first_one_meets_another_tab)
    page.get_by_role("button", name="Send").click()

    # The note stays after the chat is read again, and so do the sentence and its practice mark
    expect(page.locator("#chat-alert")).to_be_visible()
    expect(page.locator("#chat-alert")).to_contain_text("Nothing was saved.")
    expect(page.get_by_label("Your reply")).to_have_value("Last year I worked in a restaurant.")
    use_ai(CHAT_REPLY)
    page.get_by_role("button", name="Send").click()
    expect(page.get_by_text("Practice · not counted in your scores")).to_be_visible()
    assert [body["practice"] for body in sent] == [True, True]
    assert console.errors == []


def test_a_chat_ended_in_another_tab_shows_its_summary(knows_alex: Page, console, game_api):
    page = knows_alex
    chat = game_api.call("POST", "/chats", json={"npc_slug": "alex"}).json()
    page.goto("/pages/chat.html")
    expect(page.get_by_label("Your reply")).to_be_visible()
    game_api.call("POST", f"/chats/{chat['id']}/finish")

    page.get_by_label("Your reply").fill("Are you there?")
    page.get_by_role("button", name="Send").click()

    # The note sits next to the summary that gets the focus, so both are seen together
    expect(page.locator("#chat-summary-note")).to_be_visible()
    expect(page.locator("#chat-summary-note")).to_contain_text("This chat has ended.")
    expect(page.get_by_role("heading", name="How the chat went")).to_be_focused()
    expect(page.locator("#chat-form")).to_be_hidden()
    expect(page.locator("#chat-status")).to_have_text("This chat has ended.")
    assert console.errors == []


def test_nothing_can_be_sent_while_another_chat_is_opening(knows_alex: Page, console, game_api, use_ai):
    """Opening a chat, sending and ending happen one at a time (#139, 2nd review)."""
    page = knows_alex
    old = ended_chat(game_api, use_ai)
    chat = game_api.call("POST", "/chats", json={"npc_slug": "alex"}).json()
    page.goto("/pages/chat.html")
    expect(page).to_have_url(re.compile(rf"\?chat={chat['id']}$"))
    page.get_by_label("Your reply").fill("Hello again.")
    held, posts = [], []
    page.route(f"**/api/chats/{old['id']}", lambda route: held.append(route))
    page.route("**/api/chats/*/messages", lambda route: (posts.append(route), route.continue_()))
    page.route("**/api/chats/*/finish", lambda route: (posts.append(route), route.continue_()))

    page.locator("#past-chats a").last.click()
    expect(page.get_by_role("button", name="Send")).to_be_disabled()
    expect(page.get_by_role("button", name="End the chat")).to_be_disabled()
    page.get_by_label("Your reply").press("Enter")
    page.get_by_role("button", name="End the chat").click(force=True)
    held[0].continue_()

    expect(page).to_have_url(re.compile(rf"\?chat={old['id']}$"))
    expect(page.locator("#chat-form")).to_be_hidden()
    assert posts == []
    assert game_api.call("GET", f"/chats/{chat['id']}").json()["chat"]["status"] == "active"
    assert console.errors == []


def test_a_message_that_meets_a_reset_says_the_chat_is_gone(knows_alex: Page, console, game_api):
    page = knows_alex
    game_api.call("POST", "/chats", json={"npc_slug": "alex"})
    page.goto("/pages/chat.html")
    expect(page.get_by_label("Your reply")).to_be_visible()

    def reset_meanwhile(route):
        # The game is reset in another tab while the AI answers: the chat is gone
        assert game_api.call("POST", "/player/reset").status_code == 200
        route.fulfill(status=409, json={"detail": "This chat changed while your message was on its way. Nothing was saved."})

    page.route("**/api/chats/*/messages", reset_meanwhile)
    page.get_by_label("Your reply").fill("Are you there?")
    page.get_by_role("button", name="Send").click()

    expect(page.locator("#chat-alert")).to_be_visible()
    expect(page.locator("#chat-alert")).to_contain_text("Nothing was saved. This chat no longer exists")
    expect(page.locator("#chat-view")).to_be_hidden()
    expect(page).to_have_url(re.compile(r"/pages/chat\.html$"))
    # The left page is read again: after the reset there is no one to chat with
    expect(page.get_by_text("Finish a quest first")).to_be_visible()
    assert console.errors == []


def test_a_failed_answer_shows_a_message_sent_from_another_tab(knows_alex: Page, console, game_api, use_ai):
    page = knows_alex
    chat = game_api.call("POST", "/chats", json={"npc_slug": "alex"}).json()
    page.goto("/pages/chat.html")
    expect(page.locator("#chat-status")).to_have_text(f"You've sent 0 of {MAX_CHAT_MESSAGES} messages.")
    # Another tab sends a message the page does not know about
    use_ai(CHAT_REPLY)
    assert game_api.call("POST", f"/chats/{chat['id']}/messages", json={"message": "From the other tab."}).status_code == 200
    stored = game_api.call("GET", f"/chats/{chat['id']}").json()["chat"]
    page.route(
        "**/api/chats/*/messages",
        lambda route: route.fulfill(
            json={"status": "ai_unavailable", "ai_problem": "temporary", "chat": stored, "npc_reply": "Sorry?"}
        ),
    )

    page.get_by_label("Your reply").fill("And from this one.")
    page.get_by_role("button", name="Send").click()

    expect(page.locator("#conversation")).to_contain_text("From the other tab.")
    expect(page.locator("#chat-status")).to_have_text(f"You've sent 1 of {MAX_CHAT_MESSAGES} messages.")
    expect(page.locator("#retry-box")).to_be_visible()
    expect(page.get_by_label("Your reply")).to_have_value("And from this one.")
    assert console.errors == []


def test_a_slow_list_does_not_lock_the_reply_box(knows_alex: Page, console):
    """The left page is read again after a chat starts; the reply box does not wait for it."""
    page = knows_alex
    page.goto("/pages/chat.html")
    expect(page.get_by_role("button", name="Start a chat with Alex")).to_be_visible()
    held = []
    page.route("**/api/chats/options", lambda route: held.append(route))

    page.get_by_role("button", name="Start a chat with Alex").click()

    expect(page.get_by_role("heading", name="Chat with Alex")).to_be_visible()
    expect(page.get_by_label("Your reply")).to_be_editable()
    expect(page.get_by_role("button", name="Send")).to_be_enabled()
    expect(page.get_by_role("button", name="End the chat")).to_be_enabled()
    assert len(held) == 1  # the list is still being read
    held[0].continue_()
    expect(page.get_by_role("button", name="Continue the chat")).to_be_visible()
    assert console.errors == []


def test_an_address_of_a_chat_that_is_gone_says_so(knows_alex: Page, console):
    page = knows_alex
    page.goto("/pages/chat.html?chat=999999")

    expect(page.locator("#chat-alert")).to_be_visible()
    expect(page.locator("#chat-alert")).to_have_text("This chat could not be found.")
    expect(page).to_have_url(re.compile(r"/pages/chat\.html$"))
    expect(page.locator("#chat-view")).to_be_hidden()
    expect(page.get_by_role("button", name="Start a chat with Alex")).to_be_visible()


def test_no_retry_is_offered_when_the_chat_ended_while_it_was_read_back(knows_alex: Page, console, game_api, use_ai):
    page = knows_alex
    chat = game_api.call("POST", "/chats", json={"npc_slug": "alex"}).json()
    page.goto("/pages/chat.html")
    expect(page.locator("#chat-status")).to_have_text(f"You've sent 0 of {MAX_CHAT_MESSAGES} messages.")
    # Another tab sends a message, then ends the chat
    use_ai(CHAT_REPLY)
    assert game_api.call("POST", f"/chats/{chat['id']}/messages", json={"message": "From the other tab."}).status_code == 200
    stored = game_api.call("GET", f"/chats/{chat['id']}").json()["chat"]
    assert game_api.call("POST", f"/chats/{chat['id']}/finish").status_code == 200
    page.route(
        "**/api/chats/*/messages",
        lambda route: route.fulfill(
            json={"status": "ai_unavailable", "ai_problem": "temporary", "chat": stored, "npc_reply": "Sorry?"}
        ),
    )

    page.get_by_label("Your reply").fill("And from this one.")
    page.get_by_role("button", name="Send").click()

    expect(page.get_by_role("heading", name="How the chat went")).to_be_focused()
    expect(page.locator("#chat-form")).to_be_hidden()
    expect(page.locator("#retry-box")).to_be_hidden()
    expect(page.locator("#chat-summary-note")).to_have_text("This chat has ended, so your message was not sent.")
    assert console.errors == []


def test_ending_a_chat_after_a_reset_says_the_chat_is_gone(knows_alex: Page, console, game_api):
    page = knows_alex
    chat = game_api.call("POST", "/chats", json={"npc_slug": "alex"}).json()
    page.goto("/pages/chat.html")
    expect(page.get_by_label("Your reply")).to_be_visible()
    # The game is reset in another tab
    assert game_api.call("POST", "/player/reset").status_code == 200
    # The server already said the chat is gone: reading it again must not be needed
    held = []
    page.route(f"**/api/chats/{chat['id']}", lambda route: held.append(route))

    page.get_by_role("button", name="End the chat").click()

    expect(page.locator("#chat-alert")).to_contain_text("This chat no longer exists")
    expect(page.locator("#chat-view")).to_be_hidden()
    expect(page).to_have_url(re.compile(r"/pages/chat\.html$"))
    expect(page.get_by_text("Finish a quest first")).to_be_visible()
    assert held == []
    assert console.errors == []
