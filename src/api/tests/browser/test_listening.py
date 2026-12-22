"""Listening mode, "Listen", "Say it" and dictation (#138) with a fake voice and a fake microphone.

The browser of the tests has no English voice and no microphone, so the page gets small stand-ins:
`window.spoken` collects what would be read aloud, `window.hear(text)` is the player speaking.
"""

import io
import re
import wave

import pytest
from playwright.sync_api import Page, Route, expect

from app.engines.free_chat import MAX_CHAT_MESSAGES
from app.main import app
from app.services.ai.client import AiError
from app.services.ai.speech import Speech, get_speech_client
from app.services.speech import speech_memory
from tests.ai_fakes import reply_json
from tests.browser.game import FIRST_MESSAGE, FIRST_REPLY, SECOND_MESSAGE, SECOND_REPLY, all_goals_reply, log_in

pytestmark = pytest.mark.browser

FIRST_LINE = "Nice to meet you, Deniz! Izmir is lovely. What do you usually do on weekdays?"
SECOND_LINE = "That sounds healthy! I take the bus, it is always full."
CORRECT = "Hi Alex, my name is Deniz. I am from Izmir."

FAKE_VOICE = """
window.spoken = [];
window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
Object.defineProperty(window, "speechSynthesis", { value: {
  getVoices: () => VOICES,
  speak: (utterance) => { window.spoken.push(utterance.text); window.lastUtterance = utterance; },
  cancel: () => { window.stopped = (window.stopped ?? 0) + 1; },
  addEventListener: () => {},
} });
"""
BRITISH = '[{ name: "Kate", lang: "en-GB", localService: true, voiceURI: "kate" }]'
TURKISH_ONLY = '[{ name: "Ali", lang: "tr-TR", localService: true, voiceURI: "ali" }]'

FAKE_MICROPHONE = """
window.SpeechRecognition = class {
  start() { window.microphone = this; this.onstart(); }
  stop() { window.microphone = null; this.onend(); }
};
// Each call adds a result to the list, as a browser does; isFinal false is a guess, replaced by the next
window.hear = (text, isFinal = true) => {
  const heard = (window.microphone.heard ??= []);
  if (heard.length && !heard.at(-1).isFinal) heard.pop();
  heard.push(Object.assign([{ transcript: text }], { isFinal }));
  window.microphone.onresult({ resultIndex: heard.length - 1, results: heard });
};
"""
NO_SPEECH_SUPPORT = """
for (const name of ["speechSynthesis", "SpeechSynthesisUtterance", "SpeechRecognition", "webkitSpeechRecognition"]) {
  Object.defineProperty(window, name, { value: undefined });
}
"""


def open_conversation(page: Page, game_api, script: str) -> None:
    page.add_init_script(script)
    game_api.register_with_character()
    game_api.start("meet_your_neighbor")
    log_in(page, "player@example.com")
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    page.get_by_role("link", name="Continue quest").click()
    expect(page.get_by_role("heading", name="Meet Your Neighbour")).to_be_visible()


@pytest.fixture
def with_speech(page: Page, game_api) -> Page:
    open_conversation(page, game_api, FAKE_VOICE.replace("VOICES", BRITISH) + FAKE_MICROPHONE)
    return page


def expect_spoken(page: Page, lines: list[str]) -> None:
    """The browser's voice starts only after the server said it has no recording of the line."""
    page.wait_for_function("lines => JSON.stringify(window.spoken) === JSON.stringify(lines)", arg=lines)


def say(page: Page, message: str) -> None:
    reply = page.get_by_label("Your reply")
    reply.fill(message)
    reply.press("Enter")
    expect(reply).to_have_value("")


def test_listening_mode_is_off_until_the_player_turns_it_on(with_speech: Page, console, use_ai):
    page = with_speech
    use_ai(FIRST_REPLY)
    expect(page.get_by_role("switch", name="Listening mode")).not_to_be_checked()

    say(page, FIRST_MESSAGE)

    expect(page.get_by_text(FIRST_LINE)).to_be_visible()
    expect(page.get_by_role("button", name="Show text")).to_have_count(0)
    assert page.evaluate("window.spoken") == []
    assert console.errors == []


def test_a_new_line_is_heard_first_and_read_with_show_text(with_speech: Page, console, use_ai):
    page = with_speech
    use_ai(FIRST_REPLY, SECOND_REPLY)
    page.get_by_role("switch", name="Listening mode").check()
    # What is already on the page stays readable
    expect(page.get_by_role("button", name="Show text")).to_have_count(0)

    say(page, FIRST_MESSAGE)

    show = page.get_by_role("button", name="Show text of Alex's line")
    expect(show).to_be_visible()
    expect(page.get_by_text("Listen first: what did Alex say?")).to_be_visible()
    expect(page.get_by_text(FIRST_LINE)).to_be_hidden()
    expect_spoken(page, [FIRST_LINE])
    # It can be stopped while it is read, and heard again as often as the player likes
    page.get_by_role("button", name="Stop reading Alex's line").click()
    page.get_by_role("button", name="Listen to Alex's line").last.click()
    expect_spoken(page, [FIRST_LINE, FIRST_LINE])
    expect(page.get_by_text(FIRST_LINE)).to_be_hidden()

    # One key press on the button is enough, and the focus goes to the line
    show.press("Enter")
    expect(page.get_by_text(FIRST_LINE)).to_be_visible()
    expect(page.get_by_text(FIRST_LINE)).to_be_focused()
    expect(show).to_have_count(0)

    # Turning the mode off shows what is still only heard
    say(page, SECOND_MESSAGE)
    expect(page.get_by_text(SECOND_LINE)).to_be_hidden()
    page.get_by_role("switch", name="Listening mode").uncheck()
    expect(page.get_by_text(SECOND_LINE)).to_be_visible()
    expect(show).to_have_count(0)
    assert console.errors == []


def test_the_setting_is_kept_and_the_history_is_readable(with_speech: Page, console, use_ai):
    page = with_speech
    use_ai(FIRST_REPLY)
    page.get_by_role("switch", name="Listening mode").check()
    say(page, FIRST_MESSAGE)
    expect(page.get_by_text(FIRST_LINE)).to_be_hidden()

    page.reload()

    expect(page.get_by_text(FIRST_LINE)).to_be_visible()
    expect(page.get_by_role("switch", name="Listening mode")).to_be_checked()
    assert page.evaluate("window.spoken") == []
    assert console.errors == []


def test_the_text_appears_by_itself_when_the_browser_cannot_say_the_line(with_speech: Page, console, use_ai):
    page = with_speech
    use_ai(FIRST_REPLY)
    page.get_by_role("switch", name="Listening mode").check()
    say(page, FIRST_MESSAGE)
    expect(page.get_by_text(FIRST_LINE)).to_be_hidden()
    expect_spoken(page, [FIRST_LINE])

    page.evaluate("window.lastUtterance.onerror({ error: 'synthesis-failed' })")

    expect(page.get_by_text(FIRST_LINE)).to_be_visible()
    expect(page.get_by_role("button", name="Show text")).to_have_count(0)
    assert console.errors == []


def test_without_an_english_voice_the_text_is_always_there(page: Page, game_api, console, use_ai):
    open_conversation(page, game_api, FAKE_VOICE.replace("VOICES", TURKISH_ONLY))
    use_ai(FIRST_REPLY)
    expect(page.get_by_text("Your browser has no English voice")).to_be_visible()
    page.get_by_role("switch", name="Listening mode").check()

    say(page, FIRST_MESSAGE)

    expect(page.get_by_text(FIRST_LINE)).to_be_visible()
    expect(page.get_by_role("button", name="Show text")).to_have_count(0)
    assert console.errors == []


class FakeSpeech:
    """The AI voice: says every line with a silent sound, or fails."""

    def __init__(self, fails: bool = False) -> None:
        self.fails = fails
        self.spoken: list[str] = []

    def speak(self, text, voice) -> Speech:
        self.spoken.append(text)
        if self.fails:
            raise AiError("rate_limited")
        return Speech(silent_wav(), "audio/wav")


def silent_wav(seconds: int = 20) -> bytes:
    sound = io.BytesIO()
    with wave.open(sound, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(1)
        file.setframerate(8000)
        file.writeframes(b"\x80" * 8000 * seconds)
    return sound.getvalue()


@pytest.fixture
def ai_voice():
    def install(fails: bool = False) -> FakeSpeech:
        fake = FakeSpeech(fails)
        app.dependency_overrides[get_speech_client] = lambda: fake
        return fake

    speech_memory.clear()
    yield install
    speech_memory.clear()


def test_a_character_voice_is_enough_for_listening_mode(page: Page, game_api, console, use_ai, ai_voice):
    open_conversation(page, game_api, FAKE_VOICE.replace("VOICES", TURKISH_ONLY))
    fake = ai_voice()
    use_ai(FIRST_REPLY)
    expect(page.get_by_text("When a character's voice is not available, the text of the reply is shown at once.")).to_be_visible()
    page.get_by_role("switch", name="Listening mode").check()

    say(page, FIRST_MESSAGE)

    expect(page.get_by_role("button", name="Stop reading Alex's line")).to_be_visible()
    expect(page.get_by_text(FIRST_LINE)).to_be_hidden()
    assert fake.spoken == [FIRST_LINE]
    # The Turkish voice says nothing
    assert page.evaluate("window.spoken") == []
    page.get_by_role("button", name="Show text of Alex's line").click()
    expect(page.get_by_text(FIRST_LINE)).to_be_visible()
    assert console.errors == []


def test_the_text_appears_when_neither_voice_can_say_the_line(page: Page, game_api, console, use_ai, ai_voice):
    open_conversation(page, game_api, FAKE_VOICE.replace("VOICES", TURKISH_ONLY))
    fake = ai_voice(fails=True)
    use_ai(FIRST_REPLY)
    page.get_by_role("switch", name="Listening mode").check()

    say(page, FIRST_MESSAGE)

    expect(page.get_by_text(FIRST_LINE)).to_be_visible()
    expect(page.get_by_role("button", name="Show text")).to_have_count(0)
    assert fake.spoken == [FIRST_LINE]
    assert page.evaluate("window.spoken") == []
    assert console.errors == []


def test_with_character_voices_off_the_text_is_there_and_nothing_is_fetched(page: Page, game_api, console, use_ai, ai_voice):
    open_conversation(page, game_api, FAKE_VOICE.replace("VOICES", TURKISH_ONLY))
    fake = ai_voice()
    use_ai(FIRST_REPLY)
    page.get_by_role("switch", name="Listening mode").check()
    page.get_by_role("switch", name="Character voices").uncheck()
    expect(page.get_by_text("so the text of every reply stays visible.")).to_be_visible()

    say(page, FIRST_MESSAGE)

    expect(page.get_by_text(FIRST_LINE)).to_be_visible()
    assert fake.spoken == []
    assert console.errors == []


def test_the_player_hears_the_correct_sentence_and_says_it(with_speech: Page, console, use_ai):
    page = with_speech
    fake = use_ai(FIRST_REPLY)
    say(page, FIRST_MESSAGE)
    note = page.locator(".sq-margin-note")
    expect(note.locator(".sq-say-sentence")).to_have_text(CORRECT)

    # Before speaking, the player knows where the words go
    expect(note.get_by_text("Just practice: SpeakQuest does not record your voice, and your words are not sent as a reply or saved.")).to_be_visible()
    note.get_by_role("button", name="Listen to the correct sentence").click()
    expect_spoken(page, [CORRECT])
    page.evaluate("window.lastUtterance.onend()")
    expect(note.get_by_role("button", name="Listen to the correct sentence")).to_have_text("Listen")

    say_it = note.get_by_role("button", name="Say it", exact=True)
    say_it.click()
    stop = note.get_by_role("button", name="Stop")
    expect(stop).to_have_attribute("aria-pressed", "true")
    assert page.evaluate("[window.microphone.lang, window.microphone.continuous]") == ["en-GB", True]
    # What is heard appears at once, before the browser is sure of it
    page.evaluate("window.hear('hi Alex my name', false)")
    expect(note.get_by_text("hi Alex my name", exact=True)).to_be_visible()
    page.evaluate("window.hear('hi Alex my name are Deniz', false)")
    stop.click()

    result = note.get_by_role("status")
    # "is" was said as "are", and the second sentence was not said
    expect(result).to_contain_text("5 of 10 words were heard.")
    expect(result.locator(".sq-say-missed").first).to_have_text("is (not heard)")
    expect(result).to_contain_text("You said: hi Alex my name are Deniz")
    expect(result).to_contain_text("It is not a pronunciation score")

    # Saying all of it ends by itself, over two breaths
    say_it.click()
    page.evaluate("window.hear('hi Alex my name is Deniz')")
    page.evaluate("window.hear(\"I'm from Izmir\")")
    expect(result).to_contain_text("Every word was heard. Well done!")
    expect(result.locator(".sq-say-missed")).to_have_count(0)
    expect(say_it).to_have_attribute("aria-pressed", "false")

    # Nothing was sent, written into the reply box or counted
    expect(page.get_by_label("Your reply")).to_have_value("")
    expect(page.locator("#objective-text")).to_have_text("2 of 3 goals done")
    assert len(fake.calls) == 1
    assert console.errors == []


def test_spoken_words_appear_in_the_reply_box_and_wait_for_send(with_speech: Page, console, use_ai):
    page = with_speech
    fake = use_ai(FIRST_REPLY)
    reply = page.get_by_label("Your reply")
    status = page.locator("#voice-status")

    page.locator("#voice-button").click()
    expect(status).to_contain_text("Your words appear in the box above.")
    expect(reply).to_have_class(re.compile(r"\bis-dictated\b"))
    page.evaluate("window.hear('Hi Alex my name are', false)")
    expect(reply).to_have_value("Hi Alex my name are")
    page.evaluate("window.hear('Hi Alex my name are Deniz')")
    page.locator("#voice-button").click()

    expect(reply).to_have_value("Hi Alex my name are Deniz")
    expect(reply).to_be_focused()
    expect(status).to_contain_text("Nothing is sent yet: check them, then press Send.")
    assert fake.calls == []

    page.get_by_role("button", name="Send").click()
    expect(page.get_by_text(FIRST_LINE)).to_be_visible()
    expect(reply).to_have_value("")
    # The note about the box went away with the words
    expect(status).to_be_hidden()
    assert console.errors == []


def test_the_voice_section_offers_no_robot_voices(page: Page, game_api, console):
    # Safari's order on macOS: the old synthetic voice comes before the recorded one
    voices = """[
      { name: "Rocko", lang: "en-GB", localService: true, voiceURI: "com.apple.eloquence.en-GB.Rocko" },
      { name: "Daniel", lang: "en-GB", localService: true, voiceURI: "com.apple.voice.compact.en-GB.Daniel" },
    ]"""
    open_conversation(page, game_api, FAKE_VOICE.replace("VOICES", voices))

    expect(page.locator("#voice-select")).to_have_text("Daniel (en-GB)")
    page.get_by_role("button", name="Test the browser voice").click()

    assert page.evaluate("[window.lastUtterance.voice.name, window.lastUtterance.rate]") == ["Daniel", 0.9]
    assert console.errors == []


def test_say_it_and_the_reply_box_share_one_microphone(with_speech: Page, console, use_ai):
    page = with_speech
    use_ai(FIRST_REPLY)
    say(page, FIRST_MESSAGE)
    dictate = page.locator("#voice-button")
    dictate.click()
    expect(dictate).to_have_attribute("aria-pressed", "true")

    page.locator(".sq-margin-note").get_by_role("button", name="Say it", exact=True).click()

    expect(dictate).to_have_attribute("aria-pressed", "false")
    page.evaluate("window.hear('hi Alex')")
    expect(page.get_by_label("Your reply")).to_have_value("")
    page.locator(".sq-margin-note").get_by_role("button", name="Stop").click()
    expect(page.locator(".sq-say-result")).to_contain_text("2 of 10 words were heard.")
    assert console.errors == []


def test_a_blocked_microphone_is_explained_at_the_button(with_speech: Page, console, use_ai):
    page = with_speech
    use_ai(FIRST_REPLY)
    say(page, FIRST_MESSAGE)
    note = page.locator(".sq-margin-note")

    note.get_by_role("button", name="Say it", exact=True).click()
    page.evaluate("window.microphone.onerror({ error: 'not-allowed' }); window.microphone.onend()")

    expect(note.get_by_role("status")).to_contain_text("Microphone access was blocked.")
    expect(note.get_by_role("button", name="Say it", exact=True)).to_be_visible()
    assert console.errors == []


def test_without_speech_support_there_are_no_buttons_and_the_text_is_there(page: Page, game_api, console, use_ai):
    # Listening mode was turned on earlier, in a browser that could speak
    script = "localStorage.setItem('speakquest.voice', JSON.stringify({ listening: true, autoRead: true }));"
    open_conversation(page, game_api, NO_SPEECH_SUPPORT + script)
    use_ai(FIRST_REPLY)

    say(page, FIRST_MESSAGE)

    expect(page.get_by_text(FIRST_LINE)).to_be_visible()
    expect(page.get_by_role("button", name=re.compile(r"^(Listen|Say it$|Show text)"))).to_have_count(0)
    expect(page.locator("#voice-panel")).to_be_hidden()
    expect(page.locator("#voice-button")).to_be_hidden()
    expect(page.get_by_role("button", name="Write it correctly")).to_be_visible()
    assert console.errors == []


def open_new_chat(page: Page, game_api, use_ai, settings: str, script: str = "") -> dict:
    """A chat with Alex on the page, with the voice settings the player chose in a quest."""
    # Only once: what the page itself saves later must stay after a reload
    page.add_init_script(
        FAKE_VOICE.replace("VOICES", BRITISH)
        + script
        + f"if (!localStorage.getItem('speakquest.voice')) localStorage.setItem('speakquest.voice', JSON.stringify({settings}));"
    )
    use_ai(all_goals_reply("meet_your_neighbor"))
    game_api.register_with_character()
    game_api.finish("meet_your_neighbor", ("help_alex_move", "help"))
    chat = game_api.call("POST", "/chats", json={"npc_slug": "alex"}).json()
    log_in(page, "player@example.com")
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    page.goto("/pages/chat.html")
    expect(page.get_by_role("heading", name="Chat with Alex")).to_be_visible()
    return chat


def test_reading_aloud_can_be_turned_off_in_the_chat(page: Page, game_api, console, use_ai):
    open_new_chat(page, game_api, use_ai, "{ listening: true, autoRead: true }")
    first, second = "That sounds fun!", "Tell me more."
    use_ai(reply_json(npc_reply=first, detected_errors=[]), reply_json(npc_reply=second, detected_errors=[]))
    say(page, "I played football.")
    expect_spoken(page, [first])
    expect(page.get_by_text(first)).to_be_hidden()
    expect(page.get_by_text("Listening mode is on")).to_be_visible()

    page.get_by_role("button", name="Turn off").click()

    expect(page.get_by_text(first)).to_be_visible()
    expect(page.get_by_role("button", name="Turn off")).to_have_count(0)
    expect(page.get_by_label("Your reply")).to_be_focused()
    say(page, "We won the game.")
    expect(page.get_by_text(second)).to_be_visible()
    assert page.evaluate("window.spoken") == [first]
    page.reload()
    expect(page.get_by_role("heading", name="Chat with Alex")).to_be_visible()
    expect(page.locator("#chat-voice")).to_be_hidden()
    assert console.errors == []


def test_the_goodbye_of_a_chat_is_heard_like_every_line(page: Page, game_api, console, use_ai):
    chat = open_new_chat(page, game_api, use_ai, "{ listening: true }")
    use_ai(*[reply_json(npc_reply="And then?")] * (MAX_CHAT_MESSAGES - 1))
    for number in range(MAX_CHAT_MESSAGES - 1):
        game_api.call("POST", f"/chats/{chat['id']}/messages", json={"message": f"Hello {number}."})
    page.reload()
    goodbye = "It was lovely to chat with you."
    use_ai(reply_json(npc_reply=goodbye, detected_errors=[]))

    say(page, "I have to go now.")

    expect(page.get_by_role("heading", name="How the chat went")).to_be_focused()
    expect_spoken(page, [goodbye])
    expect(page.get_by_text(goodbye)).to_be_hidden()
    expect(page.get_by_role("button", name="Stop reading Alex's line")).to_be_visible()
    # An ended chat cannot be written on again
    expect(page.get_by_role("button", name="Write it correctly")).to_have_count(0)
    page.evaluate("window.lastUtterance.onend()")
    page.get_by_role("button", name="Show text of Alex's line").click()
    expect(page.get_by_text(goodbye)).to_be_visible()
    assert console.errors == []


def test_opening_another_chat_stops_the_line_being_read(page: Page, game_api, console, use_ai):
    first = open_new_chat(page, game_api, use_ai, "{ autoRead: true }")
    use_ai(reply_json(npc_reply="Good to hear!", detected_errors=[]))
    game_api.call("POST", f"/chats/{first['id']}/messages", json={"message": "I am fine."})
    game_api.call("POST", f"/chats/{first['id']}/finish")
    game_api.call("POST", "/chats", json={"npc_slug": "alex"})
    page.goto("/pages/chat.html")
    use_ai(reply_json(npc_reply="That sounds fun!"))
    say(page, "I played football.")
    expect_spoken(page, ["That sounds fun!"])
    before = page.evaluate("window.stopped ?? 0")

    page.locator("#past-chats a").last.click()

    expect(page.get_by_text("You sent 1 message; Alex understood 1.")).to_be_visible()
    assert page.evaluate("window.stopped") > before
    assert console.errors == []


def test_the_free_chat_has_the_same_tools(page: Page, game_api, console, use_ai):
    page.add_init_script(
        FAKE_VOICE.replace("VOICES", BRITISH)
        + FAKE_MICROPHONE
        + "localStorage.setItem('speakquest.voice', JSON.stringify({ listening: true }));"
    )
    use_ai(all_goals_reply("meet_your_neighbor"))
    game_api.register_with_character()
    game_api.finish("meet_your_neighbor", ("help_alex_move", "help"))
    log_in(page, "player@example.com")
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))
    page.goto("/pages/chat.html")
    page.get_by_role("button", name="Start a chat with Alex").click()
    expect(page.get_by_role("heading", name="Chat with Alex")).to_be_visible()

    line = "That sounds fun! What else did you do?"
    use_ai(reply_json(npc_reply=line))
    page.get_by_label("Your reply").fill("Last year I work in a restaurant.")
    page.get_by_role("button", name="Send").click()

    expect(page.get_by_role("button", name="Show text of Alex's line")).to_be_visible()
    expect(page.get_by_text(line)).to_be_hidden()
    expect_spoken(page, [line])
    # The correction above already shows the whole sentence, so it is not written twice
    expect(page.locator(".sq-say-sentence")).to_have_count(0)
    page.get_by_role("button", name="Say it", exact=True).click()
    page.evaluate("window.hear('last year I worked in a restaurant')")
    expect(page.locator(".sq-say-result")).to_contain_text("Every word was heard. Well done!")
    page.get_by_role("button", name="Show text of Alex's line").click()
    expect(page.get_by_text(line)).to_be_visible()
    assert console.errors == []


# --- the characters' own voices -------------------------------------------------------------------

# Chromium of the tests has no sound device and no AAC, so the page gets a stand-in for <audio>
FAKE_AUDIO = """
window.played = [];
window.blobs = new Map();
const createUrl = URL.createObjectURL.bind(URL);
URL.createObjectURL = (blob) => { const url = createUrl(blob); window.blobs.set(url, blob); return url; };
window.Audio = class {
  async play() {
    const sound = window.blobs.get(this.src);
    if (sound.size < 1000) { window.unlocks = (window.unlocks ?? 0) + 1; return; } // the silence that unlocks the element
    window.played.push(sound.type);
    window.lastAudio = this;
  }
  pause() {}
};
"""


@pytest.fixture
def with_character_voices(page: Page, game_api) -> Page:
    open_conversation(page, game_api, FAKE_VOICE.replace("VOICES", BRITISH) + FAKE_AUDIO)
    return page


def test_the_opening_line_is_heard_in_alexs_own_voice(with_character_voices: Page, console):
    page = with_character_voices
    page.get_by_role("button", name="Listen to Alex's line").click()

    stop = page.get_by_role("button", name="Stop reading Alex's line")
    expect(stop).to_be_visible()
    assert page.evaluate("window.played") == ["audio/mp4"]
    assert page.evaluate("window.spoken") == []
    page.evaluate("window.lastAudio.onended()")
    expect(stop).to_have_count(0)
    assert console.errors == []


def test_character_voices_can_be_turned_off(with_character_voices: Page, console):
    page = with_character_voices
    switch = page.get_by_role("switch", name="Character voices")
    expect(switch).to_be_checked()
    switch.uncheck()

    page.get_by_role("button", name="Listen to Alex's line").click()

    expect(page.get_by_role("button", name="Stop reading Alex's line")).to_be_visible()
    assert page.evaluate("window.played") == []
    assert len(page.evaluate("window.spoken")) == 1
    page.reload()
    expect(page.get_by_role("switch", name="Character voices")).not_to_be_checked()
    assert console.errors == []


def test_a_new_line_without_a_recording_is_read_by_the_browser(with_character_voices: Page, console, use_ai):
    page = with_character_voices
    use_ai(FIRST_REPLY)
    page.get_by_role("switch", name="Listening mode").check()

    say(page, FIRST_MESSAGE)

    expect_spoken(page, [FIRST_LINE])
    expect(page.get_by_text(FIRST_LINE)).to_be_hidden()
    assert page.evaluate("window.played") == []
    assert console.errors == []


@pytest.mark.parametrize("send", ["enter", "button", "try-again"])
def test_sending_lets_the_reply_be_heard(with_character_voices: Page, console, send):
    """Browsers allow sound only from the click or key itself, not when the reply arrives later (#138)."""
    page = with_character_voices
    page.get_by_role("switch", name="Read replies aloud").check()
    held: list[Route] = []
    page.route("**/api/dialogue/message", lambda route: held.append(route))
    reply = page.get_by_label("Your reply")
    reply.fill(FIRST_MESSAGE)
    if send == "try-again":
        # The first try was made while reading aloud was still off
        page.get_by_role("switch", name="Read replies aloud").uncheck()
        reply.press("Enter")
        expect(page.locator("#pending-turn")).to_be_visible()
        held[0].fulfill(json={"status": "ai_unavailable", "ai_problem": "temporary"})
        page.get_by_role("switch", name="Read replies aloud").check()
        assert page.evaluate("window.unlocks ?? 0") == 0
        page.get_by_role("button", name="Try again").click()
    elif send == "enter":
        reply.press("Enter")
    else:
        page.get_by_role("button", name="Send").click()

    expect(page.locator("#pending-turn")).to_be_visible()
    assert page.evaluate("window.unlocks") == 1
    assert console.errors == []


def test_enter_in_the_chat_lets_the_reply_be_heard(page: Page, game_api, console, use_ai):
    open_new_chat(page, game_api, use_ai, "{ autoRead: true }", FAKE_AUDIO)
    page.route("**/api/chats/*/messages", lambda route: None)
    page.get_by_label("Your reply").fill("I played football.")

    page.get_by_label("Your reply").press("Enter")

    expect(page.locator("#pending-turn")).to_be_visible()
    assert page.evaluate("window.unlocks") == 1
    assert console.errors == []


def test_the_page_may_play_audio_from_memory(with_speech: Page, console):
    """The real <audio> element: the security policy lets a sound made on the page be played."""
    outcome = with_speech.evaluate("""async () => {
      const { silentWav } = await import("/js/components/character-voice.js");
      const audio = new Audio(URL.createObjectURL(silentWav()));
      return new Promise((resolve) => {
        audio.onloadedmetadata = () => resolve("loaded");
        audio.onerror = () => resolve(audio.error.message);
      });
    }""")
    assert outcome == "loaded"
    assert console.errors == []
