// Listen and write (#187): the player hears a sentence, writes it and sees word by word what they
// missed. The text of a sentence is on this page for the voice: it is shown after the answer, or
// before it when the player asks for it.

import { checkDictation, getDictationRound, getSentenceSpeech, handleApiError } from "../api.js";
import { LEVEL_LABELS, SLOW_PACE, englishVoiceReady, roundText, verdictText, wordText } from "../components/dictation.js";
import { showAlert } from "../components/form.js";
import { portraitUrl } from "../components/quests.js";
import { createSpeaker } from "../components/voice.js";

const find = (name) => document.querySelector(`#dictation-${name}`);
const alertBox = find("alert");
const card = find("card");
const done = find("done");
const form = find("form");
const input = find("answer");
const answerError = find("answer-error");
const result = find("result");
const nextButton = find("next");
const status = find("voice-status");
const showButton = find("show");
const shownText = find("text");
const level = find("level");

const voice = createSpeaker();
const recordings = new Map();
// results: one per finished sentence, null for a skipped one
const state = { sentences: [], results: [], busy: false };

const current = () => state.sentences[state.results.length - (nextButton.hidden ? 0 : 1)];

// --- the voice --------------------------------------------------------------------------------------

function recording(id) {
  if (!recordings.has(id)) recordings.set(id, getSentenceSpeech(id));
  return recordings.get(id);
}

const LISTEN_BUTTONS = [
  { button: find("listen"), label: "Listen", pace: 1 },
  { button: find("slow"), label: "Listen slowly", pace: SLOW_PACE },
];

function restButtons() {
  for (const { button, label } of LISTEN_BUTTONS) {
    button.textContent = label;
    delete button.dataset.reading;
  }
}

function read(sentence, { button, pace }) {
  status.textContent = "";
  voice.speak(sentence.text, {
    pace,
    load: () => recording(sentence.id),
    onWait: () => showReading(button),
    onStart: () => showReading(button),
    onEnd: restButtons,
    onFail: () => {
      status.textContent = "The sentence could not be played. Press Listen to try again, or skip it.";
    },
  });
}

function showReading(button) {
  button.textContent = "Stop";
  button.dataset.reading = "true";
}

// --- one sentence -----------------------------------------------------------------------------------

/** The sentence in writing, for a player who cannot make it out. Every sentence starts without it. */
function showText(open) {
  shownText.textContent = open ? current().text : "";
  shownText.hidden = !open;
  showButton.textContent = open ? "Hide the text" : "Show the text";
  showButton.setAttribute("aria-expanded", String(open));
}

function showSentence({ play }) {
  nextButton.hidden = true;
  const sentence = current();
  if (!sentence) {
    showDone();
    return;
  }
  find("step").textContent = `Sentence ${state.results.length + 1} of ${state.sentences.length}`;
  find("portrait").src = portraitUrl(sentence.npc_slug);
  find("speaker").textContent = `${sentence.npc_name} says:`;
  status.textContent = "";
  showText(false);
  showButton.hidden = false;
  input.value = "";
  answerError.hidden = true;
  input.removeAttribute("aria-invalid");
  form.hidden = false;
  result.hidden = true;
  done.hidden = true;
  card.hidden = false;
  if (!play) return;
  // The player pressed a button to get here, so the browser may make a sound
  read(sentence, LISTEN_BUTTONS[0]);
  input.focus();
}

function wordItem(word) {
  const item = document.createElement("li");
  item.className = `sq-heard is-${word.status}`;
  const spoken = document.createElement("span");
  spoken.className = "visually-hidden";
  spoken.textContent = wordText(word);
  const shown = document.createElement("span");
  shown.setAttribute("aria-hidden", "true");
  if (word.written && word.status !== "right") {
    const written = document.createElement("s");
    written.textContent = word.written;
    shown.append(written);
  }
  if (word.expected) {
    const expected = document.createElement("span");
    expected.className = "sq-heard-word";
    expected.textContent = word.expected;
    shown.append(shown.childElementCount ? " " : "", expected);
  }
  item.append(spoken, shown);
  return item;
}

function showResult(answer) {
  const verdict = document.createElement("p");
  verdict.className = "fw-bold mb-2";
  verdict.textContent = verdictText(answer);
  const parts = [verdict];
  if (!answer.correct) {
    const words = document.createElement("ul");
    words.className = "list-unstyled sq-heard-words";
    words.setAttribute("aria-label", "Word by word");
    words.append(...answer.words.map(wordItem));
    const key = document.createElement("p");
    key.className = "small text-secondary mb-2";
    key.textContent = "Boxed words are the ones you missed. Crossed-out words were not said.";
    parts.push(words, key);
  }
  const sentence = document.createElement("p");
  sentence.className = "mb-0";
  sentence.append("The sentence: ", Object.assign(document.createElement("strong"), { textContent: answer.sentence }));
  result.replaceChildren(...parts, sentence);
  result.className = `sq-review-result ${answer.correct ? "is-right" : "is-wrong"}`;
  form.hidden = true;
  // The result has the sentence in it
  showText(false);
  showButton.hidden = true;
  result.hidden = false;
  nextButton.textContent = state.results.length < state.sentences.length ? "Next sentence" : "See how you did";
  nextButton.hidden = false;
  result.focus();
}

async function onCheck(event) {
  event.preventDefault();
  if (state.busy) return;
  const answer = input.value.trim();
  answerError.hidden = Boolean(answer);
  if (!answer) {
    input.setAttribute("aria-invalid", "true");
    input.focus();
    return;
  }
  input.removeAttribute("aria-invalid");
  alertBox.hidden = true;
  setBusy(true);
  try {
    const checked = await checkDictation(current().id, answer);
    voice.stop();
    state.results.push(checked);
    showResult(checked);
  } catch (error) {
    // What the player wrote stays in the box
    showAlert(alertBox, "Your answer could not be checked. Please try again.");
    input.focus();
    handleApiError(error);
  } finally {
    setBusy(false);
  }
}

// A new round must not start under an answer that is still being checked
function setBusy(busy) {
  state.busy = busy;
  input.readOnly = busy;
  for (const button of document.querySelectorAll("#dictation-content button")) button.disabled = busy;
}

function skip() {
  voice.stop();
  state.results.push(null);
  showSentence({ play: true });
}

// --- the round -------------------------------------------------------------------------------------

function showDone() {
  voice.stop();
  card.hidden = true;
  find("done-text").textContent = roundText(state.results);
  const missed = state.sentences.filter((_, index) => !state.results[index]?.correct);
  find("again-list").replaceChildren(
    ...missed.map((sentence) => {
      const item = document.createElement("li");
      item.className = "mb-1";
      const name = document.createElement("strong");
      name.textContent = `${sentence.npc_name}: `;
      item.append(name, sentence.text);
      return item;
    }),
  );
  find("again").hidden = !missed.length;
  done.hidden = false;
  find("done-title").focus();
}

async function startRound({ chosen = null, play = false } = {}) {
  setBusy(true);
  try {
    const round = await getDictationRound({ level: chosen, skip: state.sentences.map((sentence) => sentence.id) });
    voice.stop();
    alertBox.hidden = true;
    state.sentences = round.sentences;
    state.results = [];
    level.value = round.level;
  } finally {
    setBusy(false);
  }
  showSentence({ play });
}

async function onStart(event) {
  event.preventDefault();
  try {
    await startRound({ chosen: level.value, play: true });
  } catch (error) {
    showAlert(alertBox, "A new round could not be started. Please try again.");
    handleApiError(error);
  }
}

async function load() {
  level.replaceChildren(...Object.entries(LEVEL_LABELS).map(([value, label]) => new Option(label, value)));
  try {
    if (await englishVoiceReady(voice)) {
      await startRound();
    } else {
      find("start").closest("section").hidden = true;
      find("no-voice").hidden = false;
    }
    find("content").hidden = false;
  } catch (error) {
    showAlert(alertBox, "Your sentences could not be loaded. Refresh the page to try again.");
    handleApiError(error);
  } finally {
    find("loading").hidden = true;
  }
}

for (const choice of LISTEN_BUTTONS) {
  choice.button.addEventListener("click", () => {
    if (choice.button.dataset.reading) voice.stop();
    else read(current(), choice);
  });
}
showButton.addEventListener("click", () => showText(shownText.hidden));
form.addEventListener("submit", onCheck);
input.addEventListener("keydown", (event) => {
  // Enter checks: a sentence has one line. Not while a keyboard is still composing a letter.
  if (event.key !== "Enter" || event.isComposing) return;
  event.preventDefault();
  form.requestSubmit();
});
find("skip").addEventListener("click", skip);
nextButton.addEventListener("click", () => showSentence({ play: true }));
find("start").addEventListener("submit", onStart);
find("another").addEventListener("click", onStart);
// Reading never continues on another page
window.addEventListener("pagehide", () => voice.stop());

load();
