// Unit tests for the voice component (#28). Run with: node --test src/frontend/tests/
// They use small fakes for the browser APIs, so no browser or microphone is needed.

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  DEFAULT_SETTINGS,
  FALLBACK_LANG,
  MAX_RATE,
  MIN_RATE,
  SETTINGS_KEY,
  clampRate,
  createDictation,
  createSpeaker,
  DICTATION_TEXT,
  describeRecognitionError,
  englishVoices,
  heardText,
  joinTranscript,
  listen,
  listenButton,
  parseSettings,
  pickVoice,
  recognitionClass,
  stopListening,
  voiceLabel,
} from "../js/components/voice.js";

// ---------- joinTranscript ----------

test("spoken words go into an empty box as they are", () => {
  assert.equal(joinTranscript("", "  hello there "), "hello there");
});

test("spoken words are added after what is already typed, with one space", () => {
  assert.equal(joinTranscript("I worked", "in a restaurant"), "I worked in a restaurant");
  assert.equal(joinTranscript("I worked   ", "in a  restaurant"), "I worked in a restaurant");
});

test("silence changes nothing", () => {
  assert.equal(joinTranscript("Typed text ", "   "), "Typed text ");
});

test("the result never goes over the message limit", () => {
  const result = joinTranscript("a".repeat(495), "bbbbbbbbbb", 500);
  assert.equal(result.length, 500);
  assert.ok(result.startsWith("a".repeat(495) + " "));
});

// ---------- errors ----------

test("a blocked microphone gets a clear, helpful message", () => {
  const message = describeRecognitionError("not-allowed");
  assert.match(message, /Microphone access was blocked/);
  assert.match(message, /type your answer/);
});

test("an unknown error still gets a message", () => {
  assert.match(describeRecognitionError("something-new"), /type your answer/);
});

// ---------- settings ----------

test("read-aloud and listening mode are off by default", () => {
  assert.equal(DEFAULT_SETTINGS.autoRead, false);
  assert.equal(DEFAULT_SETTINGS.listening, false);
  assert.deepEqual(parseSettings(null), { ...DEFAULT_SETTINGS });
});

test("broken or strange stored settings fall back safely", () => {
  assert.deepEqual(parseSettings("{not json"), { ...DEFAULT_SETTINGS });
  assert.deepEqual(parseSettings('"text"'), { ...DEFAULT_SETTINGS });
  assert.deepEqual(parseSettings('{"autoRead":"yes","listening":1,"voiceURI":5,"rate":"fast"}'), { ...DEFAULT_SETTINGS });
});

test("valid stored settings are kept", () => {
  assert.deepEqual(parseSettings('{"autoRead":true,"listening":true,"voiceURI":"v1","rate":1.2}'), {
    autoRead: true,
    listening: true,
    characters: true,
    voiceURI: "v1",
    rate: 1.2,
  });
});

test("settings saved before listening mode existed are kept, with it off", () => {
  assert.deepEqual(parseSettings('{"autoRead":true,"voiceURI":"v1","rate":1.2}'), {
    autoRead: true,
    listening: false,
    characters: true,
    voiceURI: "v1",
    rate: 1.2,
  });
});

test("the speed stays within its limits", () => {
  assert.equal(clampRate(5), MAX_RATE);
  assert.equal(clampRate(0.1), MIN_RATE);
  assert.equal(clampRate(1.1), 1.1);
  assert.equal(clampRate(Number.NaN), DEFAULT_SETTINGS.rate);
});

// ---------- voices ----------

const voice = (name, lang, localService = true) => ({ name, lang, localService, voiceURI: `${name}-${lang}` });
const VOICES = [voice("Anna", "de-DE"), voice("Remote US", "en-US", false), voice("Kate", "en-GB"), voice("Ali", "tr-TR")];

test("only English voices are offered, British ones first", () => {
  assert.deepEqual(englishVoices(VOICES).map((item) => item.name), ["Kate", "Remote US"]);
});

test("the sound-effect voices of macOS are not offered, also with Turkish names (#107)", () => {
  const voices = [
    voice("Samantha", "en-US"),
    voice("Bahh", "en-US"),
    voice("Zarvox", "en-US"),
    voice("Whisper", "en-US"),
    voice("İyi Haber", "en-US"),
    voice("Kötü Haber", "en-US"),
    voice("Bad News", "en-US"),
    voice("Daniel (İngilizce (Birleşik Krallık))", "en-GB"),
  ];
  assert.deepEqual(
    englishVoices(voices).map((item) => item.name),
    ["Daniel (İngilizce (Birleşik Krallık))", "Samantha"],
  );
});

test("a browser with only sound-effect voices still gets one", () => {
  assert.deepEqual(englishVoices([voice("Boing", "en-US")]).map((item) => item.name), ["Boing"]);
});

test("a sound effect is never picked as the default voice", () => {
  assert.equal(pickVoice([voice("Bells", "en-US"), voice("Fred", "en-US")]).name, "Fred");
});

// What Safari really gives on macOS 15, in its order: the robots come before the recorded voice
const apple = (name, lang, group) => ({ name, lang, localService: true, voiceURI: `com.apple.${group}.${lang}.${name}` });
const SAFARI = [
  apple("Karen", "en-AU", "voice.compact"),
  apple("Rocko", "en-GB", "eloquence"),
  apple("Shelley", "en-GB", "eloquence"),
  apple("Daniel", "en-GB", "voice.compact"),
  apple("Fred", "en-US", "speech.synthesis.voice"),
  apple("Samantha", "en-US", "voice.compact"),
  apple("Daniel", "en-GB", "voice.compact"),
];

test("Safari's robot voices are neither picked nor offered, and nothing is listed twice (#138)", () => {
  assert.equal(pickVoice(SAFARI).name, "Daniel");
  assert.deepEqual(englishVoices(SAFARI).map((item) => item.name), ["Daniel", "Samantha", "Karen"]);
});

test("a robot voice saved earlier gives way to a recorded one", () => {
  assert.equal(pickVoice(SAFARI, "com.apple.eloquence.en-GB.Rocko").name, "Daniel");
});

test("a browser that gives only names is protected from the robots too", () => {
  const voices = [voice("Eddy (İngilizce (BK))", "en-GB"), voice("Grandma", "en-GB"), voice("Daniel", "en-GB")];
  assert.deepEqual(englishVoices(voices).map((item) => item.name), ["Daniel"]);
  assert.equal(pickVoice([voice("Rocko", "en-GB"), voice("Bells", "en-US")]).name, "Rocko");
});

test("a better recording comes first, an online voice last and marked as online", () => {
  const voices = [
    voice("Google UK English Female", "en-GB", false),
    voice("Daniel", "en-GB"),
    voice("Ava (Premium)", "en-US"),
    voice("Serena (Enhanced)", "en-GB"),
  ];
  assert.deepEqual(englishVoices(voices).map((item) => item.name), [
    "Serena (Enhanced)", "Ava (Premium)", "Daniel", "Google UK English Female",
  ]);
  assert.equal(voiceLabel(voices[0]), "Google UK English Female (en-GB, online)");
  assert.equal(voiceLabel(voices[1]), "Daniel (en-GB)");
});

test("the saved voice is used when it still exists", () => {
  assert.equal(pickVoice(VOICES, "Remote US-en-US").name, "Remote US");
});

test("otherwise a local British voice is preferred, then American", () => {
  assert.equal(pickVoice(VOICES, "gone").name, "Kate");
  assert.equal(pickVoice([voice("Remote US", "en-US", false), voice("Local US", "en_US")]).name, "Local US");
});

test("no English voice means no choice", () => {
  assert.equal(pickVoice([voice("Ali", "tr-TR")]), null);
});

// ---------- read-aloud with a fake browser ----------

function fakeStorage(initial = {}) {
  const data = { ...initial };
  return {
    getItem: (key) => (key in data ? data[key] : null),
    setItem: (key, value) => {
      data[key] = String(value);
    },
    data,
  };
}

function fakeSpeechScope(storage = fakeStorage()) {
  const spoken = [];
  let cancelled = 0;
  return {
    localStorage: storage,
    SpeechSynthesisUtterance: class {
      constructor(text) {
        this.text = text;
      }
    },
    speechSynthesis: {
      getVoices: () => VOICES,
      speak: (utterance) => spoken.push(utterance),
      cancel: () => {
        cancelled += 1;
      },
    },
    spoken,
    get cancelled() {
      return cancelled;
    },
  };
}

test("speaking uses an English voice and the chosen speed, and replaces the line being read", () => {
  const scope = fakeSpeechScope(fakeStorage({ [SETTINGS_KEY]: '{"rate":0.8}' }));
  const speaker = createSpeaker(scope);

  assert.equal(speaker.speak("Good morning!"), true);

  const [utterance] = scope.spoken;
  assert.equal(utterance.text, "Good morning!");
  assert.equal(utterance.voice.name, "Kate");
  assert.equal(utterance.rate, 0.8);
  assert.equal(scope.cancelled, 1);
});

test("settings changes are clamped and remembered in this browser", () => {
  const storage = fakeStorage();
  const speaker = createSpeaker(fakeSpeechScope(storage));

  speaker.update({ autoRead: true, rate: 9 });

  assert.deepEqual(JSON.parse(storage.data[SETTINGS_KEY]), {
    autoRead: true,
    listening: false,
    characters: true,
    voiceURI: null,
    rate: MAX_RATE,
  });
});

test("a line can only be heard with an English voice", () => {
  const scope = fakeSpeechScope();
  assert.equal(createSpeaker(scope).canBeHeard(), true);
  scope.speechSynthesis.getVoices = () => [voice("Ali", "tr-TR")];
  assert.equal(createSpeaker(scope).canBeHeard(), false);
  assert.equal(createSpeaker({ localStorage: fakeStorage() }).canBeHeard(), false);
});

test("a line that may have a character's voice is worth waiting for without an English voice", () => {
  const turkishOnly = (settings) => {
    const scope = characterScope({ settings });
    scope.speechSynthesis.getVoices = () => [voice("Ali", "tr-TR")];
    return createSpeaker(scope);
  };
  assert.equal(turkishOnly({ characters: true }).mayBeHeard(), true);
  assert.equal(turkishOnly({ characters: false }).mayBeHeard(), false);
  assert.equal(createSpeaker(fakeSpeechScope(fakeStorage({ [SETTINGS_KEY]: '{"characters":false}' }))).mayBeHeard(), true);
  assert.equal(createSpeaker({ localStorage: fakeStorage() }).mayBeHeard(), false);
});

test("a line that must be understood is not read by a voice of another language", async () => {
  const scope = characterScope();
  scope.speechSynthesis.getVoices = () => [voice("Ali", "tr-TR")];
  const calls = [];
  const hear = (load) =>
    createSpeaker(scope).speak("Hi!", {
      load,
      onStart: () => calls.push("start"),
      onFail: () => calls.push("fail"),
      onEnd: () => calls.push("end"),
    });

  hear(async () => null);
  await settle();
  assert.deepEqual([calls, scope.spoken], [["end", "fail"], []]);

  // The character's own voice needs no voice of the browser
  calls.length = 0;
  hear(async () => RECORDING);
  await settle();
  assert.deepEqual([calls, scope.played.length, scope.spoken], [["start"], 1, []]);
});

test("one line can be read slower without changing the player's own speed (#187)", async () => {
  const scope = fakeSpeechScope(fakeStorage({ [SETTINGS_KEY]: '{"rate":1}' }));
  const speaker = createSpeaker(scope);
  speaker.speak("Good morning!", { pace: 0.5 });
  speaker.speak("Good morning!");
  assert.deepEqual(scope.spoken.map((item) => item.rate), [0.5, 1]);
  assert.equal(speaker.settings.rate, 1);

  const recorded = characterScope({ settings: { rate: 0.9 } });
  createSpeaker(recorded).speak("Hi!", { load: async () => RECORDING, pace: 0.5 });
  await settle();
  assert.equal(recorded.played[0].rate, 0.5);
});

test("a line the browser could not say is reported, one that was stopped is not", () => {
  for (const [error, expected] of [["interrupted", 0], ["canceled", 0], ["synthesis-failed", 1]]) {
    const scope = fakeSpeechScope();
    let failures = 0;
    let ends = 0;
    createSpeaker(scope).speak("Good morning!", { onFail: () => (failures += 1), onEnd: () => (ends += 1) });
    scope.spoken[0].onerror({ error });
    // A browser may report the end as well
    scope.spoken[0].onend();
    assert.deepEqual([failures, ends], [expected, 1], error);
  }
});

test("an online voice reads sentence by sentence, a voice on the device the whole line", () => {
  const text = "Hello! How are you? I'm fine.";
  const online = fakeSpeechScope();
  online.speechSynthesis.getVoices = () => [voice("Google UK English Female", "en-GB", false)];
  let ends = 0;
  createSpeaker(online).speak(text, { onEnd: () => (ends += 1) });
  assert.deepEqual(online.spoken.map((item) => item.text), ["Hello!", "How are you?", "I'm fine."]);
  online.spoken[2].onend();
  assert.equal(ends, 1);

  const local = fakeSpeechScope();
  createSpeaker(local).speak(text);
  assert.deepEqual(local.spoken.map((item) => item.text), [text]);
});

test("a Listen button becomes Stop while its line is read", () => {
  const scope = fakeSpeechScope();
  const speaker = createSpeaker(scope);
  const [first, second] = [fakeElement(), fakeElement()];
  listenButton(first, speaker, "First line", "Alex's line");
  listenButton(second, speaker, "Second line", "Alex's line");
  const labels = () => [first.textContent, second.textContent];

  first.click();
  assert.deepEqual(labels(), ["Stop", "Listen"]);
  assert.equal(first.attributes["aria-label"], "Stop reading Alex's line");
  // Another line takes over
  second.click();
  assert.deepEqual(labels(), ["Listen", "Stop"]);
  // The same button stops it
  second.click();
  assert.deepEqual(labels(), ["Listen", "Listen"]);
  // And the end of the line brings the button back
  first.click();
  scope.spoken.at(-1).onend();
  assert.deepEqual(labels(), ["Listen", "Listen"]);
  assert.deepEqual(scope.spoken.map((item) => item.text), ["First line", "Second line", "First line"]);
});

// ---------- the characters' own voices ----------

// A browser with an <audio> element; allowed: whether it may play sound now
function characterScope({ allowed = true, settings = {} } = {}) {
  const scope = fakeSpeechScope(fakeStorage({ [SETTINGS_KEY]: JSON.stringify(settings) }));
  scope.played = [];
  scope.allowed = allowed;
  let addresses = 0;
  scope.URL = {
    createObjectURL: (blob) => {
      scope.lastBlob = blob;
      return `blob:${(addresses += 1)}`;
    },
    revokeObjectURL: () => {},
  };
  scope.Audio = class {
    constructor() {
      scope.audio = this;
    }
    async play() {
      if (!scope.allowed) throw new Error("NotAllowedError");
      // The silence that unlocks the element is not something the player hears
      if (scope.lastBlob instanceof Blob) return;
      scope.played.push({ recording: scope.lastBlob, rate: this.playbackRate });
    }
    pause() {
      this.paused = true;
    }
  };
  return scope;
}

const RECORDING = { name: "Alex's line" };
const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

test("a character's own voice is played instead of the browser's, and the button follows it", async () => {
  const scope = characterScope();
  const speaker = createSpeaker(scope);
  const button = fakeElement();
  listenButton(button, speaker, "Hi!", "Alex's line", async () => RECORDING);

  button.click();
  assert.equal(button.textContent, "Loading…");
  await settle();
  assert.equal(button.textContent, "Stop");
  // At the default speed the recording is played as it is
  assert.deepEqual(scope.played, [{ recording: RECORDING, rate: 1 }]);
  scope.audio.onended();
  assert.equal(button.textContent, "Listen");
  assert.deepEqual(scope.spoken, []);
});

test("without a recording, or when it cannot be played, the browser reads the line", async () => {
  const cases = [
    [characterScope(), async () => null],
    [characterScope(), async () => Promise.reject(new Error("offline"))],
    [characterScope({ allowed: false }), async () => RECORDING],
  ];
  for (const [scope, load] of cases) {
    const button = fakeElement();
    listenButton(button, createSpeaker(scope), "Hi!", "Alex's line", load);
    button.click();
    await settle();
    assert.deepEqual(scope.spoken.map((item) => item.text), ["Hi!"]);
    assert.equal(button.textContent, "Stop");
    scope.spoken[0].onend();
    assert.equal(button.textContent, "Listen");
  }
});

test("a line stopped while its voice is loading is never heard", async () => {
  const scope = characterScope();
  const button = fakeElement();
  listenButton(button, createSpeaker(scope), "Hi!", "Alex's line", async () => RECORDING);
  button.click();
  button.click();
  assert.equal(button.textContent, "Listen");
  await settle();
  assert.deepEqual([scope.played, scope.spoken], [[], []]);
  assert.equal(button.textContent, "Listen");
});

test("of two lines asked for quickly only the last one is heard", async () => {
  const scope = characterScope();
  const speaker = createSpeaker(scope);
  const [first, second] = [fakeElement(), fakeElement()];
  let arrive;
  listenButton(first, speaker, "One", "Alex's line", () => new Promise((resolve) => (arrive = resolve)));
  listenButton(second, speaker, "Two", "Alex's line", async () => RECORDING);
  first.click();
  second.click();
  await settle();
  arrive({ name: "late" });
  await settle();
  assert.deepEqual(scope.played.map((item) => item.recording), [RECORDING]);
  assert.deepEqual([first.textContent, second.textContent], ["Listen", "Stop"]);
});

test("with character voices off nothing is fetched", () => {
  const scope = characterScope({ settings: { characters: false } });
  createSpeaker(scope).speak("Hi!", { load: () => assert.fail("fetched") });
  assert.deepEqual(scope.spoken.map((item) => item.text), ["Hi!"]);
});

test("the speed changes a recording too", async () => {
  const scope = characterScope({ settings: { rate: 0.72 } });
  createSpeaker(scope).speak("Hi!", { load: async () => RECORDING });
  await settle();
  assert.equal(scope.played[0].rate.toFixed(2), "0.80");
});

test("sending a message prepares the sound only when the reply will be read aloud", () => {
  for (const [settings, prepared] of [[{}, false], [{ autoRead: true }, true], [{ listening: true }, true], [{ listening: true, characters: false }, false]]) {
    const scope = characterScope({ settings });
    createSpeaker(scope).unlock();
    assert.equal(scope.audio !== undefined, prepared, JSON.stringify(settings));
  }
});

test("without speech synthesis nothing is spoken and nothing breaks", () => {
  const speaker = createSpeaker({ localStorage: fakeStorage() });

  assert.equal(speaker.supported, false);
  assert.equal(speaker.speak("Hello"), false);
  assert.deepEqual(speaker.voices(), []);
  speaker.stop();
});

// ---------- dictation with a fake browser ----------

function fakeElement(extra = {}) {
  const listeners = {};
  const classes = new Set();
  return {
    hidden: true,
    textContent: "",
    value: "",
    maxLength: 500,
    attributes: {},
    classes,
    setAttribute(name, value) {
      this.attributes[name] = value;
    },
    classList: {
      toggle: (name, on) => classes[on ? "add" : "delete"](name),
    },
    addEventListener: (type, handler) => {
      listeners[type] = handler;
    },
    click: () => listeners.click?.(),
    focus() {},
    querySelector() {
      return this.label;
    },
    ...extra,
  };
}

function dictationParts(scope) {
  const button = fakeElement({ label: { textContent: "Speak" } });
  const input = fakeElement();
  const status = fakeElement();
  let changes = 0;
  const dictation = createDictation({ button, input, status, onChange: () => (changes += 1), scope });
  return { button, input, status, dictation, changes: () => changes };
}

function recognitionScope() {
  const instances = [];
  class FakeRecognition {
    constructor() {
      instances.push(this);
    }
    start() {
      this.started = true;
      this.onstart?.();
    }
    stop() {
      this.onend?.();
    }
  }
  return { webkitSpeechRecognition: FakeRecognition, instances };
}

function results(...items) {
  return {
    resultIndex: 0,
    results: items.map(([transcript, isFinal]) => Object.assign([{ transcript }], { isFinal })),
  };
}

test("the microphone button stays hidden where speech recognition is missing", () => {
  const { button, dictation } = dictationParts({});

  assert.equal(button.hidden, true);
  assert.equal(dictation.supported, false);
  assert.equal(recognitionClass({}), null);
});

test("speech goes into the box for editing and is never sent on its own", () => {
  const scope = recognitionScope();
  const { button, input, status, changes } = dictationParts(scope);
  input.value = "Hello,";

  button.click();
  const [recognition] = scope.instances;
  assert.equal(recognition.lang, "en-GB");
  assert.equal(button.attributes["aria-pressed"], "true");
  assert.equal(button.label.textContent, "Stop");

  assert.equal(status.textContent, DICTATION_TEXT.listening);
  assert.ok(input.classes.has("is-dictated"));

  // The words are in the box while the player speaks
  recognition.onresult(results(["I worked in a", false]));
  assert.equal(input.value, "Hello, I worked in a");

  recognition.onresult(results(["I worked in a restaurant", true]));
  recognition.onend();

  assert.equal(input.value, "Hello, I worked in a restaurant");
  assert.equal(changes(), 2);
  assert.equal(button.attributes["aria-pressed"], "false");
  assert.equal(input.classes.has("is-dictated"), false);
  assert.equal(status.textContent, DICTATION_TEXT.done);
});

test("a result that is sent twice, as Safari does, is written once", () => {
  const scope = recognitionScope();
  const { button, input } = dictationParts(scope);
  button.click();
  const [recognition] = scope.instances;

  recognition.onresult(results(["I live here", true]));
  recognition.onresult(results(["I live here", true]));
  recognition.onresult(results(["I live here", true], ["and I work there", true]));

  assert.equal(input.value, "I live here and I work there");
});

test("what the player types while speaking is kept", () => {
  const scope = recognitionScope();
  const { button, input } = dictationParts(scope);
  button.click();
  const [recognition] = scope.instances;

  recognition.onresult(results(["I live hear", true]));
  input.value = "I live here";
  recognition.onresult(results(["I live hear", true], ["with my sister", true]));

  assert.equal(input.value, "I live here with my sister");
});

test("silence is not announced as words in the box", () => {
  const scope = recognitionScope();
  const { button, input, status } = dictationParts(scope);
  button.click();
  scope.instances[0].onend();

  assert.equal(input.value, "");
  assert.equal(status.textContent, DICTATION_TEXT.nothing);
});

test("words that were never marked as final still count", () => {
  assert.deepEqual(heardText(results(["hi Alex", true], ["my name is", false])), { text: "hi Alex my name is", final: false });
  assert.deepEqual(heardText(results(["hi Alex", true], ["my name", true]), 1), { text: "my name", final: true });
});

test("speech arriving while a message is on its way does not change the box", () => {
  const scope = recognitionScope();
  const { button, input, changes } = dictationParts(scope);
  input.value = "Sent line";

  button.click();
  input.readOnly = true;
  scope.instances[0].onresult(results(["and more words", true]));

  assert.equal(input.value, "Sent line");
  assert.equal(changes(), 0);
});

test("a blocked microphone shows the message and keeps the typed text", () => {
  const scope = recognitionScope();
  const { button, input, status } = dictationParts(scope);
  input.value = "Typed";

  button.click();
  const [recognition] = scope.instances;
  recognition.onerror({ error: "not-allowed" });
  recognition.onend();

  assert.match(status.textContent, /Microphone access was blocked/);
  assert.equal(status.hidden, false);
  assert.equal(input.value, "Typed");
});

// ---------- listening once (#138) ----------

test("a browser without British English is asked for American English, and only once for British", () => {
  const scope = recognitionScope();
  const errors = [];
  let ends = 0;
  const events = { scope, onError: (code) => errors.push(code), onEnd: () => (ends += 1) };

  listen(events);
  scope.instances[0].onerror({ error: "language-not-supported" });
  scope.instances[0].onend();

  assert.deepEqual(scope.instances.map((item) => item.lang), ["en-GB", FALLBACK_LANG]);
  assert.deepEqual([errors, ends], [[], 0]);
  scope.instances[1].onend();
  assert.equal(ends, 1);

  listen(events);
  assert.equal(scope.instances[2].lang, FALLBACK_LANG);
  stopListening();
});

test("a browser with no English at all says so and stops", () => {
  const scope = recognitionScope();
  const errors = [];
  let ends = 0;
  listen({ scope, onError: (code) => errors.push(code), onEnd: () => (ends += 1) });
  for (const index of [0, 1]) {
    scope.instances[index].onerror({ error: "language-not-supported" });
    scope.instances[index].onend();
  }

  assert.equal(scope.instances.length, 2);
  assert.deepEqual([errors, ends], [["language-not-supported"], 1]);
});

test("starting to listen ends what was listening before, and nothing more is heard there", () => {
  const scope = recognitionScope();
  const first = [];
  listen({ scope, onResult: () => first.push("result"), onEnd: (cancelled) => first.push(cancelled) });
  listen({ scope });

  scope.instances[0].onresult(results(["late words", true]));
  scope.instances[0].onend();

  assert.deepEqual(first, [true]);
  stopListening();
});

test("a microphone that cannot start gives an error and ends", () => {
  const seen = [];
  const scope = {
    SpeechRecognition: class {
      start() {
        throw new Error("already started");
      }
    },
  };
  listen({ scope, onError: (code) => seen.push(code), onEnd: () => seen.push("end") });
  assert.deepEqual(seen, ["unknown", "end"]);
});

test("reading a line aloud closes the microphone first, and dictation silences the line", () => {
  const scope = { ...recognitionScope(), ...fakeSpeechScope() };
  const speaker = createSpeaker(scope);
  const button = fakeElement({ label: { textContent: "Speak" } });
  let silenced = 0;
  createDictation({ button, input: fakeElement(), status: fakeElement(), onListen: () => (silenced += 1), scope });

  button.click();
  assert.equal(silenced, 1);
  assert.equal(button.attributes["aria-pressed"], "true");
  speaker.speak("Good morning!");
  assert.equal(button.attributes["aria-pressed"], "false");
});
