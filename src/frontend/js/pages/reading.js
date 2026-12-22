// The reading corner (#188). Without an address part the page is the shelf with every text; with
// ?text=<id> it is one text and its questions. Answers are checked and kept by the server, so a
// text goes on where the player stopped, also on another device.

import { answerReadingQuestion, getReadingShelf, getReadingText, handleApiError, sendRetelling } from "../api.js";
import { announceBadges } from "../components/badges.js";
import { explanationNote } from "../components/explanation.js";
import { showAlert } from "../components/form.js";
import {
  LEVELS,
  answerLabel,
  doneText,
  instruction,
  kindLabel,
  levelText,
  matchText,
  nextOpen,
  openLabel,
  quoted,
  retellingProblem,
  retellingUnavailableText,
  sentenceParts,
  shelfUrl,
  statusText,
  textUrl,
  verdictText,
} from "../components/reading.js";

const find = (name) => document.querySelector(`#reading-${name}`);
const alertBox = find("alert");
const form = find("form");
const result = find("result");
const nextButton = find("next");

const params = new URLSearchParams(window.location.search);
// text: the text with its questions as the server last sent it; at: the question on the page
const state = { text: null, at: -1, busy: false };

function element(tag, { className = "", text = "" } = {}) {
  const made = document.createElement(tag);
  if (className) made.className = className;
  if (text) made.textContent = text;
  return made;
}

// --- the shelf --------------------------------------------------------------------------------------

function shelfItem(text) {
  const item = element("li", { className: "sq-reading-item" });
  item.dataset.status = text.status;
  const link = element("a", { className: "sq-reading-link", text: text.title });
  link.href = textUrl(text.id);
  const about = element("p", {
    className: "small text-secondary mb-0",
    text: `${kindLabel(text.kind)} · ${text.word_count} words`,
  });
  const status = element("p", { className: "small sq-reading-state mb-0", text: statusText(text) });
  item.append(link, about, status);
  return item;
}

function showLevel(shelf, level) {
  const texts = shelf.texts.filter((text) => text.level === level);
  find("level").value = level;
  find("level-count").textContent = levelText(texts);
  find("list").replaceChildren(...texts.map(shelfItem));
}

function showSuggestion({ suggested_id: id, texts, level }) {
  const text = texts.find((one) => one.id === id);
  if (!text) {
    find("suggested-title").textContent = "You have read them all";
    find("suggested-about").textContent = `You have finished every ${level} text. Try another level, or read an old one again.`;
    return;
  }
  find("suggested-title").textContent = text.status === "started" ? "Go on reading" : "Next for you";
  find("suggested-name").textContent = text.title;
  find("suggested-about").textContent =
    text.status === "started" ? statusText(text) : `${kindLabel(text.kind)} · ${text.level} · ${text.word_count} words`;
  const link = find("suggested-link");
  link.href = textUrl(text.id);
  link.textContent = openLabel(text.status);
  link.hidden = false;
}

async function openShelf() {
  const shelf = await getReadingShelf();
  const wanted = params.get("level");
  const select = find("level");
  select.replaceChildren(...LEVELS.map((level) => new Option(level === shelf.level ? `${level} (your level)` : level, level)));
  select.addEventListener("change", () => {
    showLevel(shelf, select.value);
    // The Back button and a reload keep the level
    window.history.replaceState(null, "", shelfUrl(select.value));
  });
  showSuggestion(shelf);
  showLevel(shelf, LEVELS.includes(wanted) ? wanted : shelf.level);
  find("shelf").hidden = false;
}

// --- the text and its hard words ----------------------------------------------------------------------

function closeWord() {
  document.querySelector(".sq-gloss-note")?.remove();
  document.querySelector(".sq-gloss[aria-expanded=true]")?.setAttribute("aria-expanded", "false");
  find("word-live").textContent = "";
}

function toggleWord(button, { word, meaning, turkish }) {
  const wasOpen = button.getAttribute("aria-expanded") === "true";
  closeWord();
  if (wasOpen) return;
  const note = element("p", { className: "sq-gloss-note" });
  const inTurkish = element("span", { className: "sq-gloss-turkish", text: turkish });
  inTurkish.lang = "tr";
  note.append(element("strong", { text: word }), `: ${meaning} `, inTurkish);
  button.closest("p").after(note);
  button.setAttribute("aria-expanded", "true");
  // Read aloud by a screen reader, while the focus stays on the word
  find("word-live").replaceChildren(...[...note.childNodes].map((node) => node.cloneNode(true)));
}

function wordButton(text, word) {
  const button = element("button", { className: "sq-gloss", text });
  button.type = "button";
  button.setAttribute("aria-expanded", "false");
  button.title = "What does it mean?";
  button.addEventListener("click", () => toggleWord(button, word));
  return button;
}

function showText({ paragraphs, words }) {
  let number = 0;
  const shown = paragraphs.map((sentences) => {
    const paragraph = element("p");
    sentences.forEach((sentence, index) => {
      if (index) paragraph.append(" ");
      const piece = element("span");
      piece.dataset.sentence = String(number);
      const hard = words.filter((word) => word.sentence === number);
      piece.append(
        ...sentenceParts(sentence, hard).map((part) => (part.word ? wordButton(part.text, part.word) : part.text)),
      );
      paragraph.append(piece);
      number += 1;
    });
    return paragraph;
  });
  find("body").replaceChildren(...shown);
}

/** Marks the sentence that proves an answer, and no other; null takes the mark away. */
function markSentence(number) {
  for (const old of find("body").querySelectorAll("mark")) old.replaceWith(...old.childNodes);
  if (number === null) return null;
  const sentence = find("body").querySelector(`[data-sentence="${number}"]`);
  const mark = element("mark", { className: "sq-evidence" });
  mark.tabIndex = -1;
  mark.append(...sentence.childNodes);
  sentence.append(mark);
  return mark;
}

const sentenceText = (number) => state.text.paragraphs.flat()[number];

function showInTextButton(number) {
  const button = element("button", { className: "btn btn-sm btn-outline-primary", text: "Show it in the text" });
  button.type = "button";
  button.addEventListener("click", () => {
    const mark = markSentence(number);
    mark.focus({ preventScroll: true });
    mark.scrollIntoView({ block: "center" });
  });
  return button;
}

// --- one question ---------------------------------------------------------------------------------------

function optionField(question, option, index) {
  const row = element("div", { className: "form-check mb-2" });
  const input = element("input", { className: "form-check-input" });
  input.type = "radio";
  input.name = "reading-option";
  input.id = `reading-option-${index}`;
  input.value = option;
  const label = element("label", { className: "form-check-label", text: answerLabel(question.type, option) });
  label.htmlFor = input.id;
  row.append(input, label);
  return row;
}

function showQuestion(at, { focus = true } = {}) {
  state.at = at;
  const { questions } = state.text;
  const question = questions[at];
  markSentence(null);
  find("step").textContent = `Question ${at + 1} of ${questions.length}`;
  find("question").textContent = question.question;
  find("instruction").textContent = instruction(question.type);
  find("options").replaceChildren(...question.options.map((option, index) => optionField(question, option, index)));
  find("option-error").hidden = true;
  form.hidden = false;
  result.hidden = true;
  nextButton.hidden = true;
  find("done").hidden = true;
  find("card").hidden = false;
  if (focus) find("question").focus();
}

/** What the result of a question says, under its verdict. */
function resultParts({ type, result: checked }) {
  const parts = [];
  if (!checked.correct) {
    const right = element("p", { className: "mb-2", text: "Right answer: " });
    right.append(element("strong", { text: answerLabel(type, checked.right_answer) }));
    parts.push(right);
  }
  if (checked.note) {
    const note = element("p", { className: "mb-0" });
    note.append(explanationNote(checked.note, "", checked.note_language));
    parts.push(note);
  }
  if (checked.evidence !== null) {
    // The sentence to find is the answer itself, so it is not written twice
    if (type !== "find") {
      parts.push(element("p", { className: "mb-2", text: `In the text: ${quoted(sentenceText(checked.evidence))}` }));
    }
    parts.push(showInTextButton(checked.evidence));
  }
  return parts;
}

function showResult() {
  const question = state.text.questions[state.at];
  const { result: checked } = question;
  result.replaceChildren(element("p", { className: "fw-bold mb-2", text: verdictText(checked) }), ...resultParts(question));
  result.className = `sq-review-result ${checked.correct ? "is-right" : "is-wrong"}`;
  markSentence(checked.evidence);
  form.hidden = true;
  result.hidden = false;
  nextButton.textContent = nextOpen(state.text.questions) >= 0 ? "Next question" : "See how you did";
  nextButton.hidden = false;
  result.focus();
}

async function onCheck(event) {
  event.preventDefault();
  if (state.busy) return;
  const chosen = form.querySelector("input:checked");
  find("option-error").hidden = Boolean(chosen);
  if (!chosen) {
    form.querySelector("input").focus();
    return;
  }
  alertBox.hidden = true;
  setBusy(true);
  try {
    state.text = await answerReadingQuestion(state.text.id, state.text.questions[state.at].id, chosen.value);
    showResult();
    announceBadges(state.text.badges_earned);
  } catch (error) {
    // The choice stays, so checking again is one press
    showAlert(alertBox, "Your answer could not be checked. Please try again.");
    handleApiError(error);
  } finally {
    setBusy(false);
  }
}

function setBusy(busy) {
  state.busy = busy;
  find("check").disabled = busy;
}

// --- the end of a text ----------------------------------------------------------------------------------

function doneItem(question, index) {
  const { result: checked } = question;
  const item = element("li", { className: "sq-reading-answer" });
  const title = element("p", { className: "fw-bold mb-1", text: `${index + 1}. ${question.question}` });
  const answer = element("p", {
    className: "mb-2",
    text: `${checked.correct ? "✓ Right" : "✗ Not right"}: ${answerLabel(question.type, checked.answer)}`,
  });
  item.append(title, answer, ...resultParts(question));
  return item;
}

function showDone({ focus = true } = {}) {
  markSentence(null);
  find("card").hidden = true;
  find("done-text").textContent = doneText(state.text);
  find("answers").replaceChildren(...state.text.questions.map(doneItem));
  find("done").hidden = false;
  if (focus) find("done-title").focus();
}

// --- the text in the player's own words -------------------------------------------------------------------

const retelling = { form: find("retell-form"), text: find("retell-text"), result: find("retell-result"), busy: false };

function correctionItem({ original, corrected, explanation, explanation_language: language }) {
  const item = element("li", { className: "mb-2" });
  const line = element("p", { className: "mb-0" });
  const old = element("s", { text: original });
  line.append(old, " → ", element("strong", { text: corrected }));
  item.append(line, explanationNote(explanation, "small", language));
  return item;
}

function showReview({ match, comment, corrections }) {
  const parts = [element("p", { className: "fw-bold mb-2", text: matchText(match) }), element("p", { className: "mb-2", text: comment })];
  if (corrections.length) {
    const list = element("ul", { className: "list-unstyled mb-0" });
    list.append(...corrections.map(correctionItem));
    parts.push(element("p", { className: "fw-bold mb-1", text: "Your English" }), list);
  } else {
    parts.push(element("p", { className: "mb-0", text: "No mistakes found in your English." }));
  }
  retelling.result.replaceChildren(...parts);
  retelling.result.className = `sq-review-result mt-3 ${match === "yes" ? "is-right" : "is-wrong"}`;
  retelling.result.hidden = false;
  retelling.result.focus();
}

function showRetellingError(message) {
  const error = find("retell-error");
  error.textContent = message ?? "";
  error.hidden = !message;
  retelling.text.classList.toggle("is-invalid", Boolean(message));
}

async function onRetell(event) {
  event.preventDefault();
  if (retelling.busy) return;
  const problem = retellingProblem(retelling.text.value);
  showRetellingError(problem);
  if (problem) {
    retelling.text.focus();
    return;
  }
  retelling.busy = true;
  find("retell-send").disabled = true;
  retelling.result.hidden = true;
  find("retell-status").textContent = "The AI teacher is reading…";
  try {
    const review = await sendRetelling(state.text.id, retelling.text.value);
    find("retell-status").textContent = "";
    if (review.status === "ok") showReview(review);
    else showRetellingError(retellingUnavailableText(review.ai_problem));
  } catch (error) {
    find("retell-status").textContent = "";
    // Too fast, or no connection: the words stay in the box
    showRetellingError(error.status === 429 ? error.message : "Your words could not be sent. Please try again.");
    if (error.status !== 429) handleApiError(error);
  } finally {
    retelling.busy = false;
    find("retell-send").disabled = false;
  }
}

function showNext() {
  const at = nextOpen(state.text.questions, state.at);
  if (at >= 0) showQuestion(at);
  else showDone();
}

async function openText(id) {
  state.text = await getReadingText(id);
  const { title, kind, level, word_count: count, questions } = state.text;
  document.title = `${title} – SpeakQuest`;
  find("title").textContent = title;
  find("about").textContent = `${kindLabel(kind)} · ${level} · ${count} words`;
  for (const link of document.querySelectorAll("[data-reading-back]")) link.href = shelfUrl(level);
  showText(state.text);
  find("book").hidden = false;
  // Where the player stopped: the first question without an answer
  const at = nextOpen(questions);
  if (at >= 0) showQuestion(at, { focus: false });
  else showDone({ focus: false });
}

async function load() {
  const id = params.get("text");
  try {
    await (id ? openText(id) : openShelf());
  } catch (error) {
    if (error.status === 404) {
      showAlert(alertBox, "This text does not exist. Choose another one in the reading corner.");
      find("missing").hidden = false;
    } else {
      showAlert(alertBox, "The reading corner could not be loaded. Refresh the page to try again.");
      handleApiError(error);
    }
  } finally {
    find("loading").hidden = true;
  }
}

form.addEventListener("submit", onCheck);
form.addEventListener("change", () => {
  find("option-error").hidden = true;
});
nextButton.addEventListener("click", showNext);
retelling.form.addEventListener("submit", onRetell);
retelling.text.addEventListener("input", () => showRetellingError(null));
find("body").addEventListener("keydown", (event) => {
  if (event.key === "Escape") closeWord();
});

load();
