// Voice input and read-aloud for the conversations (#28, #138), built on the browser's Web Speech API.
//
// - Dictation turns speech into text in the message box. It is never sent on its own: the player
//   reads and edits it first. SpeakQuest's server never receives or stores audio; the browser's
//   speech service turns it into text (see the privacy page).
// - Read-aloud speaks NPC lines with speechSynthesis. It is off by default; each line also has
//   its own "Listen" button. In listening mode (#138) a new line is heard before it can be read.
// - The characters' own AI voices come from the server as audio (js/components/character-voice.js).
//   Without one, for whatever reason, the browser's voice reads the line.
// Everything that touches the browser is created on demand, so the pure helpers below can be
// tested in Node (src/frontend/tests/voice.test.mjs).

import { createAudioPlayer } from "./character-voice.js";

export const SETTINGS_KEY = "speakquest.voice";
// A little slower than normal: the players are learners. The Voice section changes it.
export const DEFAULT_SETTINGS = Object.freeze({
  autoRead: false,
  listening: false,
  characters: true,
  voiceURI: null,
  rate: 0.9,
});
export const MIN_RATE = 0.7;
export const MAX_RATE = 1.3;
// The game is set in London, so the microphone expects British English; a browser that does not
// have it is asked for American English instead (#138)
export const RECOGNITION_LANG = "en-GB";
export const FALLBACK_LANG = "en-US";

// What the player sees for each SpeechRecognition error code
const ERROR_MESSAGES = {
  "not-allowed": "Microphone access was blocked. Allow the microphone for this site in your browser settings, or type your answer instead.",
  "service-not-allowed": "Speech recognition is turned off in this browser. You can still type your answer.",
  "no-speech": "No speech was heard. Press the microphone and try again.",
  "audio-capture": "No microphone was found. Check that one is connected, or type your answer.",
  network: "Speech recognition needs an internet connection. You can still type your answer.",
  aborted: "Listening stopped.",
  "language-not-supported": "This browser cannot recognise English speech. You can still type your answer.",
};

// ---------- Pure helpers ----------

/** The message box text after adding spoken words: one space between, never over maxLength. */
export function joinTranscript(existing, spoken, maxLength = 500) {
  const before = existing.replace(/\s+$/, "");
  const words = spoken.trim().replace(/\s+/g, " ");
  if (!words) return existing;
  const joined = before ? `${before} ${words}` : words;
  return joined.length > maxLength ? joined.slice(0, maxLength) : joined;
}

/** A player-facing sentence for a recognition error code. */
export function describeRecognitionError(code) {
  return ERROR_MESSAGES[code] ?? "Speech recognition did not work this time. You can still type your answer.";
}

export function clampRate(rate) {
  const value = Number(rate);
  if (!Number.isFinite(value)) return DEFAULT_SETTINGS.rate;
  return Math.min(MAX_RATE, Math.max(MIN_RATE, value));
}

// macOS ships sound-effect voices (singing, whispering, robots) that report en-US like real ones.
// The browser gives nothing else to tell them apart, so they are known by name; macOS translates
// some names into the system language, so the Turkish names of Good News and Bad News are here too.
const NOVELTY_VOICES = new Set([
  "albert", "bad news", "bahh", "bells", "boing", "bubbles", "cellos", "good news", "jester",
  "organ", "org", "superstar", "trinoids", "whisper", "wobble", "zarvox", "iyi haber", "kotu haber",
]);

// Lower case without accents, so "İyi Haber" and "Kötü Haber" match "iyi haber" and "kotu haber"
function plainName(voice) {
  return voice.name.toLowerCase().normalize("NFKD").replace(/\p{Diacritic}/gu, "");
}

function isNovelty(voice) {
  return NOVELTY_VOICES.has(plainName(voice));
}

// The old synthetic voices of macOS and iOS. Safari lists them before the recorded ones, so the
// characters spoke as "Rocko", hard to understand for a learner (#138). Apple's address of the voice
// says what it is; a browser that shows only names adds the region, "Eddy (English (UK))".
const ROBOT_NAMES = /^(eddy|flo|fred|grandma|grandpa|junior|kathy|ralph|reed|rocko|sandy|shelley)( \(|$)/;

function isRobot(voice) {
  return /com\.apple\.(eloquence|speech\.synthesis)\./.test(voice.voiceURI ?? "") || ROBOT_NAMES.test(plainName(voice));
}

// Better recordings that the player has downloaded, by the names their makers give them
const isNatural = (voice) => /premium|enhanced|natural|neural/i.test(`${voice.name} ${voice.voiceURI}`);

const langOf = (voice) => voice.lang.replace("_", "-").toLowerCase();

// Lower comes first. A voice on the device goes before an online one, which sends the text to the
// browser's maker; then the better recording; then British, as the game is set in London.
function voiceOrder(voice) {
  const accent = { "en-gb": 0, "en-us": 1 }[langOf(voice)] ?? 2;
  return (voice.localService ? 0 : 100) + (isNatural(voice) ? 0 : 10) + accent;
}

/**
 * The English voices to offer, the best one first: no sound effects (#107) and no robots, unless the
 * browser has nothing else.
 */
export function englishVoices(voices) {
  // Safari lists some voices twice
  const seen = new Set();
  const english = voices.filter((voice) => {
    if (!/^en([-_]|$)/i.test(voice.lang) || seen.has(voice.voiceURI)) return false;
    seen.add(voice.voiceURI);
    return true;
  });
  const real = english.filter((voice) => !isNovelty(voice));
  const human = real.filter((voice) => !isRobot(voice));
  const offered = [human, real, english].find((list) => list.length) ?? [];
  return [...offered].sort((a, b) => voiceOrder(a) - voiceOrder(b));
}

/** The voice to use: the saved one if it is still offered, otherwise the best one; null without any. */
export function pickVoice(voices, savedURI = null) {
  const english = englishVoices(voices);
  return english.find((voice) => voice.voiceURI === savedURI) ?? english[0] ?? null;
}

/** The voice's name in the Voice section; an online voice is marked, as it is not on the device. */
export function voiceLabel(voice) {
  return `${voice.name} (${voice.lang}${voice.localService ? "" : ", online"})`;
}

/** Settings read from storage, with every value checked; a broken entry gives the defaults. */
export function parseSettings(raw) {
  try {
    const value = JSON.parse(raw ?? "null");
    if (!value || typeof value !== "object") return { ...DEFAULT_SETTINGS };
    return {
      autoRead: value.autoRead === true,
      listening: value.listening === true,
      characters: value.characters !== false,
      voiceURI: typeof value.voiceURI === "string" ? value.voiceURI : null,
      rate: clampRate(value.rate ?? DEFAULT_SETTINGS.rate),
    };
  } catch {
    return { ...DEFAULT_SETTINGS };
  }
}

// ---------- Browser support ----------

export function recognitionClass(scope = globalThis) {
  return scope.SpeechRecognition ?? scope.webkitSpeechRecognition ?? null;
}

export function synthesisAvailable(scope = globalThis) {
  return Boolean(scope.speechSynthesis && scope.SpeechSynthesisUtterance);
}

// ---------- Settings ----------

export function loadSettings(storage = globalThis.localStorage) {
  try {
    return parseSettings(storage?.getItem(SETTINGS_KEY));
  } catch {
    return { ...DEFAULT_SETTINGS };
  }
}

export function saveSettings(settings, storage = globalThis.localStorage) {
  try {
    storage?.setItem(SETTINGS_KEY, JSON.stringify(settings));
  } catch {
    // Private mode or full storage: the setting simply lasts for this page only
  }
}

// ---------- Read-aloud ----------

// Chrome stops an online voice after about 15 seconds, so those get one sentence at a time
function speechParts(text, voice) {
  if (!voice || voice.localService) return [text];
  return text.match(/[^.!?…]+(?:[.!?…]+["'”’]?\s*|$)/g)?.map((part) => part.trim()).filter(Boolean) ?? [text];
}

/** Speaks text with the player's chosen voice and speed. Does nothing where unsupported. */
export function createSpeaker(scope = globalThis) {
  const supported = synthesisAvailable(scope);
  let settings = loadSettings(scope.localStorage);
  // The line being read now. It also keeps the utterances alive: Chrome forgets the end of one that
  // nothing refers to.
  let playing = null;
  const audio = createAudioPlayer(scope);

  function voices() {
    return supported ? scope.speechSynthesis.getVoices() : [];
  }

  function canBeHeard() {
    return pickVoice(voices(), settings.voiceURI) !== null;
  }

  // Ends a line once, whatever ended it: its last word, another line, stop() or an error
  function finish(line) {
    if (line.ended) return;
    line.ended = true;
    if (playing === line) playing = null;
    line.onEnd?.();
  }

  function silence() {
    if (playing) finish(playing);
    audio.stop();
    if (supported) scope.speechSynthesis.cancel();
  }

  function readWithBrowser(line, text, pace, onFail) {
    const voice = pickVoice(voices(), settings.voiceURI);
    line.utterances = speechParts(text, voice).map((part) => {
      const utterance = new scope.SpeechSynthesisUtterance(part);
      if (voice) utterance.voice = voice;
      utterance.lang = voice?.lang ?? "en-GB";
      utterance.rate = settings.rate * pace;
      utterance.onerror = (event) => {
        if (line.ended) return;
        const stopped = event.error === "canceled" || event.error === "interrupted";
        finish(line);
        if (stopped) return;
        // The sentences still waiting would fail the same way
        scope.speechSynthesis.cancel();
        onFail?.();
      };
      return utterance;
    });
    line.utterances.at(-1).onend = () => finish(line);
    line.utterances.forEach((utterance) => scope.speechSynthesis.speak(utterance));
  }

  async function readAsCharacter(line, load, pace) {
    const recording = await load().catch(() => null);
    if (line.ended || !recording) return false;
    // The recordings are already a little slow: the default speed plays them as they are
    const started = await audio.play(recording, (settings.rate * pace) / DEFAULT_SETTINGS.rate, {
      onEnd: () => finish(line),
    });
    return started;
  }

  return {
    supported,
    get settings() {
      return settings;
    },
    update(changes) {
      settings = { ...settings, ...changes, rate: clampRate(changes.rate ?? settings.rate) };
      saveSettings(settings, scope.localStorage);
      return settings;
    },
    voices: () => englishVoices(voices()),
    /** Whether the browser can say a line: only with an English voice (#138). */
    canBeHeard,
    /** Whether a line that the server may have in the character's own voice is worth waiting for. */
    mayBeHeard: () => supported && (settings.characters || canBeHeard()),
    /**
     * load() fetches the line in the character's own voice (a Blob, or null without one); while it is
     * on its way onWait runs, and onStart once something is heard. onEnd runs once when the line is
     * over for any reason; onFail only when the browser could not say it. Being replaced or stopped
     * is no failure. With onFail the line has to be understood, so a browser without an English voice
     * does not try: it has failed. pace: below 1 this line is read slower than the player's own speed (#187).
     */
    speak(text, { load, onWait, onStart, onFail, onEnd, pace = 1 } = {}) {
      if (!supported || !text) return false;
      // The microphone would hear the line being read; what was said until now still counts
      current?.stop();
      // A new line replaces the one still being read
      silence();
      const line = { ended: false, onEnd };
      playing = line;
      if (!load || !settings.characters) {
        onStart?.();
        readWithBrowser(line, text, pace, onFail);
        return true;
      }
      onWait?.();
      audio.unlock();
      readAsCharacter(line, load, pace).then((started) => {
        if (line.ended) return;
        if (!started && onFail && !canBeHeard()) {
          finish(line);
          onFail();
          return;
        }
        onStart?.();
        if (!started) readWithBrowser(line, text, pace, onFail);
      });
      return true;
    },
    /** Lets a reply that arrives later be heard: browsers play sound only after a click or a key. */
    unlock() {
      if (settings.characters && (settings.autoRead || settings.listening)) audio.unlock();
    },
    stop: silence,
  };
}

/**
 * Makes a button read a line aloud, and stop it while it is being read. The button says which of the
 * two it does. load() fetches the line in the character's own voice, if it has one. Returns
 * play(onFail), to start the line without a click.
 */
export function listenButton(button, voice, text, name, load) {
  let reading = false;
  function show(label, spokenLabel) {
    button.textContent = label;
    button.setAttribute("aria-label", spokenLabel);
  }
  function rest() {
    reading = false;
    show("Listen", `Listen to ${name}`);
  }
  function play(onFail) {
    voice.speak(text, {
      load,
      onFail,
      onEnd: rest,
      onWait() {
        reading = true;
        show("Loading…", `Loading… ${name}. Press to cancel`);
      },
      onStart() {
        reading = true;
        show("Stop", `Stop reading ${name}`);
      },
    });
  }
  rest();
  button.addEventListener("click", () => (reading ? voice.stop() : play()));
  return play;
}

// ---------- Listening to the player ----------

// The browser hears one thing at a time, so starting to listen ends what was listening before
let current = null;

/** Ends whatever is listening now, for example when the page is left. */
export function stopListening() {
  current?.cancel();
}

// Browsers that turned British English down, so the next press does not ask for it again
const withoutBritish = new WeakSet();

/**
 * Listens once and returns { stop, cancel }: stop() still hands over what was heard last, cancel()
 * ends at once. onEnd(cancelled) always runs last, also after an error. Throws nothing.
 */
export function listen({ scope = globalThis, continuous = false, onStart, onResult, onError, onEnd }) {
  const Recognition = recognitionClass(scope);
  let recognition = null;
  let ended = false;
  let stopped = false;

  function end(cancelled = false) {
    if (ended) return;
    ended = true;
    if (current === session) current = null;
    onEnd?.(cancelled);
  }

  function run(lang) {
    let tryFallback = false;
    recognition = new Recognition();
    recognition.lang = lang;
    recognition.interimResults = true;
    recognition.continuous = continuous;
    recognition.maxAlternatives = 1;
    recognition.onstart = () => onStart?.();
    recognition.onresult = (event) => {
      if (!ended) onResult?.(event);
    };
    recognition.onerror = (event) => {
      if (ended) return;
      if (event.error === "language-not-supported" && lang !== FALLBACK_LANG) {
        withoutBritish.add(scope);
        tryFallback = true;
        return;
      }
      onError?.(event.error);
    };
    recognition.onend = () => {
      if (tryFallback && !stopped) run(FALLBACK_LANG);
      else end();
    };
    try {
      recognition.start();
    } catch {
      onError?.("unknown");
      end();
    }
  }

  const session = {
    stop() {
      stopped = true;
      if (!ended) recognition.stop();
    },
    cancel() {
      stopped = true;
      if (ended) return;
      end(true);
      if (recognition.abort) recognition.abort();
      else recognition.stop();
    },
  };

  stopListening();
  current = session;
  run(withoutBritish.has(scope) ? FALLBACK_LANG : RECOGNITION_LANG);
  return session;
}

/**
 * Everything heard since listening began, from result number `from` on: { text, final }. Read from the
 * whole list each time, never added up: Safari sends results it has already sent, and a last word
 * may never be marked as final when the player presses Stop. final: nothing is still being guessed.
 */
export function heardText(event, from = 0) {
  const results = Array.from(event.results).slice(from);
  return {
    text: results.map((result) => result[0].transcript.trim()).filter(Boolean).join(" "),
    final: results.every((result) => result.isFinal),
  };
}

// ---------- Dictation ----------

export const DICTATION_TEXT = {
  listening: "Listening… speak in English. Your words appear in the box above. Press Stop when you are done.",
  done: "Your words are in the box above. Nothing is sent yet: check them, then press Send.",
  nothing: "No speech was heard. Press Speak and try again.",
};

/**
 * Wires a microphone button to the message box. The button is hidden where the browser has no
 * speech recognition. The words appear in the box while the player speaks, and stay there to be
 * checked: nothing is sent. onListen runs first, to silence a line being read.
 */
export function createDictation({ button, input, status, onChange, onListen, scope = globalThis }) {
  if (!recognitionClass(scope)) {
    button.hidden = true;
    return { supported: false, stop() {} };
  }

  let session = null;

  function setListening(value) {
    button.setAttribute("aria-pressed", String(value));
    button.classList.toggle("is-listening", value);
    input.classList.toggle("is-dictated", value);
    button.querySelector("[data-voice-label]").textContent = value ? "Stop" : "Speak";
  }

  function showStatus(text) {
    status.textContent = text;
    status.hidden = !text;
  }

  function start() {
    onListen?.();
    let finished = false;
    let problem = null;
    let heard = false;
    // The box is what it held before, plus what was heard from result number `from` on
    let before = input.value;
    let shown = input.value;
    let from = 0;
    let count = 0;
    const started = listen({
      scope,
      onStart() {
        setListening(true);
        showStatus(DICTATION_TEXT.listening);
      },
      onResult(event) {
        // The box is read-only while a message is on its way; speech arriving then would be lost
        if (input.readOnly) return;
        if (input.value !== shown) {
          // The player typed meanwhile: keep their text and only add what is heard after it
          before = input.value;
          from = count;
        }
        count = event.results.length;
        const { text } = heardText(event, from);
        if (!text) return;
        heard = true;
        input.value = joinTranscript(before, text, input.maxLength > 0 ? input.maxLength : 500);
        shown = input.value;
        onChange?.();
      },
      onError(code) {
        problem = code;
      },
      onEnd(cancelled) {
        finished = true;
        session = null;
        setListening(false);
        if (problem && problem !== "no-speech" && problem !== "aborted") showStatus(describeRecognitionError(problem));
        // On its way already: "press Send" would be wrong
        else if (input.readOnly) showStatus("");
        else showStatus(heard ? DICTATION_TEXT.done : DICTATION_TEXT.nothing);
        // "Say it" took the microphone over: the player is there now, not in the reply box
        if (cancelled) return;
        // While a message is on its way the page shows it; focusing must not scroll away from it
        input.focus({ preventScroll: input.readOnly });
      },
    });
    if (!finished) session = started;
  }

  function stop() {
    session?.stop();
  }

  button.hidden = false;
  button.addEventListener("click", () => (session ? stop() : start()));
  return {
    supported: true,
    stop,
    /** After a message was sent the note about the box no longer fits. */
    clearStatus: () => showStatus(""),
  };
}
