// Practice page (#177): the exercise workshop. The player chooses a skill and a level, answers a
// round of questions one at a time and sees the round's mistakes at the end. The server keeps the
// round, so a reload goes on where the player was; the answer they have not sent yet is kept in
// this browser. Every question works with the keyboard and by touch alone: nothing is dragged.

import {
  ApiError,
  answerExercise,
  finishExerciseRound,
  getExerciseOptions,
  getExerciseRound,
  handleApiError,
  startExerciseRound,
} from "../api.js";
import { clearDraft, draftNames, loadDraft, saveDraft } from "../components/draft.js";
import { explanationNote } from "../components/explanation.js";
import { showAlert } from "../components/form.js";
import {
  DRAFT_GROUP,
  PRACTICE_PAGE,
  draftName,
  firstChoice,
  instruction,
  isOptions,
  isRound,
  levelText,
  matchAnswer,
  matchedFrom,
  matchedText,
  missingText,
  mistakesOf,
  nextExercise,
  nextFreeWord,
  nextOpenLine,
  oldRoundDrafts,
  orderAnswer,
  placesFrom,
  resultNews,
  roundDrafts,
  roundIdFrom,
  sentenceNotes,
  skillChoices,
  soFarText,
  stepText,
  summaryTexts,
  usedUpDrafts,
} from "../components/practice.js";
import { historyUrl } from "../components/practice-history.js";
import { correction, pairList, sentenceNodes, textElement } from "../components/practice-view.js";
import { ruleButton } from "../components/rule-card.js";
import { skillLabel } from "../components/skills.js";
import { getSession } from "../state.js";

const CHARACTER_PAGE = "/pages/character.html";
// As ANSWER_MAX_CHARS in engines/exercises.py
const ANSWER_MAX_CHARS = 200;

const byId = (id) => document.getElementById(id);
const alertBox = byId("practice-alert");
const content = byId("practice-content");
const sections = [byId("practice-setup"), byId("practice-card"), byId("practice-summary")];
const form = byId("answer-form");
const fields = byId("answer-fields");
const answerError = byId("answer-error");
const checkButton = byId("answer-check");
const startButton = byId("setup-start");
const nextButton = byId("answer-next");
const endButton = byId("round-end");
const result = byId("answer-result");

// Whose unsent answers this page keeps, also after the session has ended
const playerId = getSession().userId;

// `placed`: the words of an ordering question the player has put in their sentence
// `matched`: the partner each line of a matching question has; `line`: the line that gets the next one
const state = { options: null, round: null, exercise: null, placed: [], matched: [], line: null, chosen: null, busy: false, focus: null };

// ---------- One thing at a time ----------

/**
 * Runs what a button does. Until it is done nothing else on the page can be used, so two answers
 * of the server never fight over the screen. The keyboard then goes where the new screen wants it
 * (`state.focus`), or back to where it was.
 */
async function act(task) {
  if (state.busy) return;
  const before = document.activeElement;
  setBusy(true);
  state.focus = null;
  tell("");
  // What it said was about the last button; the task may say something new
  alertBox.hidden = true;
  try {
    await task();
  } catch (error) {
    // The server may have done it all the same; trying again is safe for every button here
    if (isLost(error)) showAlert(alertBox, "We did not get an answer from the server. Please try again.", "warning");
    else handleApiError(error);
  } finally {
    setBusy(false);
    const now = document.activeElement;
    // Not when the player has gone to the menu in the meantime
    if (!now || now === document.body || now === before || content.contains(now)) (state.focus?.() ?? before)?.focus();
  }
}

/** No answer, half an answer, or an error page: nobody can tell what the server did. */
function isLost(error) {
  return error instanceof ApiError && (error.status === 0 || error.status >= 500);
}

/** `data` when it is what was asked for. */
function checked(data, isRight) {
  if (!isRight) throw new ApiError(0, "The answer of the server cannot be used.");
  return data;
}

const theRound = async (request, id = null) => {
  const data = await request;
  return checked(data, isRound(data, id));
};

const theOptions = async () => {
  const data = await getExerciseOptions();
  return checked(data, isOptions(data));
};

function setBusy(busy) {
  state.busy = busy;
  content.inert = busy;
  // Also tells page-return.js that a form is being sent
  for (const button of [checkButton, startButton]) button.disabled = busy;
}

function tell(news) {
  byId("practice-news").textContent = news;
}

/** Keeps the round as the server has it. Answers it already has need no copy in this browser. */
function takeRound(round) {
  state.round = round;
  forget(usedUpDrafts(draftNames(playerId, roundDrafts(round.id)), round));
}

function forget(names) {
  for (const name of names) clearDraft(playerId, name);
}

/** The server has something else than this page: say why, and start again from what it has. */
async function startAgain(message, query = "") {
  showAlert(alertBox, message, "warning");
  setAddress(query);
  await load();
}

function showSection(section) {
  for (const other of sections) other.hidden = other !== section;
  // A field that is not shown holds nothing to send, and would still count as unsent (page-return.js)
  if (section !== byId("practice-card")) fields.replaceChildren();
  if (section !== byId("practice-setup")) {
    for (const choices of ["skill-choices", "level-choices"]) byId(choices).replaceChildren();
  }
  const choosing = section === byId("practice-setup");
  byId("round-panel").hidden = choosing;
  // On a phone the introduction would push the question off the screen
  content.classList.toggle("is-in-round", !choosing);
}

// The address says which finished round is shown, so a reload shows it again
function setAddress(query = "") {
  window.history.replaceState(null, "", `${PRACTICE_PAGE}${query}`);
}

// ---------- Choosing a skill and a level ----------

function choice(name, value, title, note, { checked = false, disabled = false, badge = "" } = {}) {
  const label = document.createElement("label");
  label.className = "sq-pick";
  const input = document.createElement("input");
  Object.assign(input, { type: "radio", name, value, checked, disabled, defaultChecked: checked });
  input.className = "form-check-input";
  const text = document.createElement("span");
  const heading = textElement("span", title, "fw-bold");
  text.append(heading);
  if (badge) text.append(" ", textElement("span", badge, "sq-pick-badge"));
  if (note) text.append(textElement("span", note, "small text-secondary d-block"));
  label.append(input, text);
  return label;
}

function showLevels() {
  const { category, level } = state.chosen;
  const levels = skillChoices(state.options).find((skill) => skill.id === category).levels;
  byId("level-choices").replaceChildren(
    ...levels.map((item) =>
      choice("level", item.level, item.level, levelText(item), {
        checked: item.level === level,
        badge: item.level === state.options.suggested_level ? "Your level" : "",
      }),
    ),
  );
}

function showSetup({ category, level, missing = null }) {
  state.round = null;
  state.exercise = null;
  state.chosen = { category, level };
  const note = byId("setup-note");
  note.textContent = missing
    ? `The ${skillLabel(missing)} exercises are not ready yet. Until then you can practise ${skillLabel(category)}.`
    : "";
  note.hidden = !missing;
  byId("skill-choices").replaceChildren(
    ...skillChoices(state.options).map((skill) =>
      choice("skill", skill.id, skill.label, skill.levels ? "" : "Exercises are coming later", {
        checked: skill.id === category,
        disabled: !skill.levels,
        badge: skill.id === state.options.suggested_category ? "Suggested" : "",
      }),
    ),
  );
  showLevels();
  setAddress();
  showSection(byId("practice-setup"));
  state.focus = () => byId("setup-title");
}

async function startRound({ category, level }) {
  try {
    openRound(await theRound(startExerciseRound(category, level)));
  } catch (error) {
    // A round was opened in another tab: go on with that one
    if (error instanceof ApiError && error.status === 409) await startAgain(error.message);
    else throw error;
  }
}

// ---------- A question ----------

function showRoundPanel() {
  const { round, exercise } = state;
  const active = round.status === "active";
  byId("round-title").textContent = `${skillLabel(round.category)} · ${round.level}`;
  const soFar = byId("round-so-far");
  soFar.textContent = active ? soFarText(round) : "";
  soFar.hidden = !soFar.textContent;
  byId("round-steps").replaceChildren(
    ...round.exercises.map((item, index) => {
      const now = active && item.id === exercise?.id;
      const step = document.createElement("li");
      const outcome = item.result ? (item.result.correct ? "right" : "wrong") : "not answered";
      step.className = item.result ? `is-${outcome}` : "";
      if (now) step.setAttribute("aria-current", "step");
      const mark = textElement("span", item.result ? (item.result.correct ? "✓" : "✗") : String(index + 1));
      mark.setAttribute("aria-hidden", "true");
      step.append(mark, textElement("span", `Question ${index + 1}: ${outcome}`, "visually-hidden"));
      return step;
    }),
  );
  // Under an answered question the rule is part of the result
  byId("round-rule").replaceChildren(...(active && exercise?.result ? [] : [ruleButton(round.category)]));
  endButton.hidden = !active;
}

function showSentence(exercise) {
  const line = byId("card-sentence");
  line.hidden = exercise.type === "order" || exercise.type === "match";
  if (line.hidden) {
    line.replaceChildren();
    return;
  }
  line.replaceChildren(...sentenceNodes(exercise));
}

function keepDraft(text) {
  hideError();
  saveDraft(playerId, draftName(state.round.id, state.exercise.id), { text });
}

function choiceFields(exercise, draft) {
  const group = document.createElement("fieldset");
  group.setAttribute("aria-describedby", "card-sentence answer-error");
  const legend = textElement("legend", "Your answer", "visually-hidden");
  const picks = document.createElement("div");
  picks.className = "sq-picks";
  picks.append(...exercise.options.map((option) => choice("answer", option, option, "")));
  for (const input of picks.querySelectorAll("input")) {
    input.checked = input.value === draft;
    input.addEventListener("change", () => keepDraft(input.value));
  }
  group.append(legend, picks);
  return group;
}

function textFields(exercise, draft) {
  // The marked words are part of the label: a screen reader may not say what is marked
  const label = textElement("label", exercise.mistake ? `Write “${exercise.mistake}” correctly` : "Your answer", "form-label");
  label.htmlFor = "answer-text";
  const input = document.createElement("input");
  Object.assign(input, { id: "answer-text", type: "text", maxLength: ANSWER_MAX_CHARS, autocomplete: "off", spellcheck: false });
  input.className = "form-control";
  input.setAttribute("autocapitalize", "off");
  // Without it a phone's keyboard may correct the very mistake the question is about
  input.setAttribute("autocorrect", "off");
  input.setAttribute("aria-describedby", "card-instruction card-sentence answer-error");
  input.value = draft;
  input.addEventListener("input", () => keepDraft(input.value));
  const box = document.createDocumentFragment();
  box.append(label, input);
  return box;
}

// Two rows of buttons: the sentence so far, and the words still to use. A click or Enter moves a
// word from one to the other.
function orderFields(exercise, draft) {
  state.placed = placesFrom(draft, exercise.words.length);
  const box = document.createDocumentFragment();
  const sentence = document.createElement("ol");
  sentence.id = "order-sentence";
  sentence.className = "sq-word-line list-unstyled";
  sentence.setAttribute("aria-label", "Your sentence");
  const words = document.createElement("div");
  words.id = "order-words";
  words.className = "sq-word-bank";
  words.setAttribute("role", "group");
  words.setAttribute("aria-label", "Words to use");
  words.setAttribute("aria-describedby", "answer-error");
  // Never seen: it tells page-return.js that there is something not sent yet
  const places = Object.assign(document.createElement("input"), { id: "order-places", type: "text", hidden: true });
  box.append(sentence, words, places);
  return box;
}

function drawOrder() {
  const { exercise, placed } = state;
  byId("order-places").value = placed.join(" ");
  byId("order-sentence").replaceChildren(
    ...placed.map((place, index) => {
      const item = document.createElement("li");
      const button = textElement("button", exercise.words[place], "sq-word");
      button.type = "button";
      button.dataset.place = String(place);
      button.setAttribute("aria-label", `${exercise.words[place]}, word ${index + 1}. Take it out`);
      button.addEventListener("click", () => takeOut(place));
      item.append(button);
      return item;
    }),
  );
  if (!placed.length) {
    byId("order-sentence").append(textElement("li", "Choose the words in the right order.", "sq-word-line-empty"));
  } else if (exercise.end_mark) {
    byId("order-sentence").append(textElement("li", exercise.end_mark, "sq-word-end"));
  }
  byId("order-words").replaceChildren(
    ...exercise.words.map((word, place) => {
      const button = textElement("button", word, "sq-word");
      button.type = "button";
      button.dataset.place = String(place);
      // A used word leaves its place empty, so the others do not jump under the finger
      button.disabled = placed.includes(place);
      button.addEventListener("click", () => putIn(place));
      return button;
    }),
  );
}

const wordButton = (list, place) => byId(list).querySelector(`button[data-place="${place}"]`);

function putIn(place) {
  const { exercise } = state;
  state.placed = [...state.placed, place];
  keepDraft(state.placed.join(" "));
  drawOrder();
  tell(`${exercise.words[place]} is word ${state.placed.length}.`);
  const next = nextFreeWord(exercise.words, state.placed, place);
  (next === null ? checkButton : wordButton("order-words", next)).focus();
}

function takeOut(place) {
  state.placed = state.placed.filter((other) => other !== place);
  keepDraft(state.placed.join(" "));
  drawOrder();
  tell(`${state.exercise.words[place]} is taken out.`);
  wordButton("order-words", place).focus();
}

// The lines with a place for the partner of each, and under them the partners still to use. A
// partner goes to the marked line; a click on a line marks it, and gives back the partner it has.
function matchFields(exercise, draft) {
  state.matched = matchedFrom(draft, exercise.items.length);
  state.line = nextOpenLine(state.matched);
  const box = document.createDocumentFragment();
  const lines = document.createElement("ol");
  lines.id = "match-lines";
  lines.className = "sq-match-lines list-unstyled";
  lines.setAttribute("aria-label", "Your pairs");
  const partners = document.createElement("div");
  partners.id = "match-partners";
  partners.className = "sq-word-bank";
  partners.setAttribute("role", "group");
  partners.setAttribute("aria-describedby", "answer-error");
  // As in orderFields
  const places = Object.assign(document.createElement("input"), { id: "match-places", type: "text", hidden: true });
  box.append(lines, partners, places);
  return box;
}

function drawMatch() {
  const { exercise, matched } = state;
  byId("match-places").value = matchedText(matched);
  byId("match-lines").replaceChildren(
    ...exercise.items.map((item, line) => {
      const row = document.createElement("li");
      const partner = exercise.partners[matched[line]];
      const now = line === state.line;
      const button = textElement("button", partner ?? (now ? "Choose below" : "Choose"), "sq-word");
      button.type = "button";
      button.dataset.line = String(line);
      button.classList.toggle("is-empty", !partner);
      button.setAttribute("aria-label", partner ? `${item} – ${partner}. Take it out` : `${item} – no partner yet. Choose one`);
      if (now) button.setAttribute("aria-current", "true");
      button.addEventListener("click", () => chooseLine(line));
      row.append(textElement("span", item, "sq-match-item"), button);
      return row;
    }),
  );
  // Read out when the keyboard comes in: whose partner is chosen here
  const now = state.line === null ? "Partners to use" : `Choose the partner of: ${exercise.items[state.line]}`;
  byId("match-partners").setAttribute("aria-label", now);
  byId("match-partners").replaceChildren(
    ...exercise.partners.map((partner, place) => {
      const button = textElement("button", partner, "sq-word");
      button.type = "button";
      button.dataset.place = String(place);
      button.disabled = matched.includes(place);
      button.addEventListener("click", () => matchWith(place));
      return button;
    }),
  );
}

function setMatch(line, place) {
  state.matched = state.matched.map((other, at) => (at === line ? place : other));
  keepDraft(matchedText(state.matched));
}

function matchWith(place) {
  const { exercise, line } = state;
  setMatch(line, place);
  state.line = nextOpenLine(state.matched, line);
  drawMatch();
  const pair = `${exercise.items[line]} – ${exercise.partners[place]}.`;
  if (state.line === null) {
    tell(`${pair} Every line has a partner.`);
    checkButton.focus();
    return;
  }
  tell(`${pair} Next: ${exercise.items[state.line]}`);
  wordButton("match-partners", nextFreeWord(exercise.partners, state.matched, place)).focus();
}

function chooseLine(line) {
  const { exercise, matched } = state;
  const given = matched[line];
  if (given !== null) setMatch(line, null);
  state.line = line;
  drawMatch();
  tell(`Choose the partner of: ${exercise.items[line]}`);
  wordButton("match-partners", given ?? nextFreeWord(exercise.partners, state.matched, -1)).focus();
}

function showQuestion(exercise) {
  const { round } = state;
  state.exercise = exercise;
  byId("card-title").textContent = stepText(round, exercise.id);
  byId("card-instruction").textContent = instruction(exercise);
  showSentence(exercise);
  const draft = loadDraft(playerId, draftName(round.id, exercise.id))?.text ?? "";
  const build = { choice: choiceFields, order: orderFields, match: matchFields }[exercise.type] ?? textFields;
  fields.replaceChildren(build(exercise, draft));
  if (exercise.type === "order") drawOrder();
  if (exercise.type === "match") drawMatch();
  hideError();
  form.hidden = false;
  result.hidden = true;
  nextButton.hidden = true;
  showRoundPanel();
  setAddress();
  showSection(byId("practice-card"));
  state.focus = answerControl;
}

/** Where the keyboard goes to answer the question. */
function answerControl() {
  // Every word or line is used: the next thing is to send them, and Enter must not take one out
  if (["order", "match"].includes(state.exercise.type) && !missingText(state.exercise, readAnswer())) return checkButton;
  const places = [
    "input:checked",
    "input:not([hidden])",
    ":is(#order-words, #match-partners) button:not(:disabled)",
    ":is(#order-sentence, #match-lines) button",
  ];
  return places.map((place) => fields.querySelector(place)).find(Boolean);
}

// ---------- Checking an answer ----------

function hideError() {
  answerError.hidden = true;
  answerError.textContent = "";
  fields.querySelector("#answer-text")?.removeAttribute("aria-invalid");
}

function showError(message) {
  answerError.textContent = message;
  answerError.hidden = false;
  tell(message);
  fields.querySelector("#answer-text")?.setAttribute("aria-invalid", "true");
  state.focus = answerControl;
}

function readAnswer() {
  if (state.exercise.type === "order") return state.placed;
  if (state.exercise.type === "match") return state.matched;
  if (state.exercise.type === "choice") return fields.querySelector("input:checked")?.value ?? "";
  return fields.querySelector("#answer-text").value.trim();
}

function showResult(exercise, sent) {
  const answer = exercise.result;
  result.className = `sq-review-result ${answer.correct ? "is-right" : "is-wrong"}`;
  const verdict = textElement("p", answer.correct ? "✓ Right!" : "✗ Not quite.", "fw-bold mb-1");
  verdict.id = "result-verdict";
  const lines = [verdict];
  if (answer.answer !== sent) {
    // The pairs of the first answer are listed below
    const first = exercise.type === "match" ? "" : `: “${answer.answer}”`;
    lines.push(textElement("p", `You had already answered this question${first}. The first answer counts.`, "small mb-1"));
  }
  if (!answer.correct) {
    lines.push(correction(answer));
  } else if (exercise.type === "match") {
    lines.push(pairList(answer));
  }
  lines.push(...sentenceNotes(exercise).map((note) => textElement("p", note, "mb-1")));
  lines.push(
    explanationNote(answer.explanation, "small d-block mb-1", answer.explanation_language),
    ruleButton(state.round.category),
  );
  result.replaceChildren(...lines);
  result.hidden = false;
}

async function checkAnswer() {
  const { round, exercise } = state;
  const given = readAnswer();
  const missing = missingText(exercise, given);
  if (missing) {
    showError(missing);
    return;
  }
  const text =
    { order: () => orderAnswer(exercise.words, given), match: () => matchAnswer(exercise.partners, given) }[exercise.type]?.() ?? given;
  hideError();
  let after;
  try {
    after = await theRound(answerExercise(round.id, exercise.id, text), round.id);
    checked(after, after.exercises.find((item) => item.id === exercise.id)?.result);
  } catch (error) {
    // After a 401 the page is being left; the answer waits in this browser
    if (!(error instanceof ApiError) || error.status === 401) throw error;
    // Ended in another tab: its result is shown. Gone: the game was reset, or the question changed
    if (error.status === 409) await startAgain(error.message, `?round=${round.id}`);
    else if (error.status === 404) await startAgain(error.message);
    else if (error.status === 422) showError(error.message);
    else showError("We could not find out whether your answer arrived. It is still here: press Check to send it again.");
    return;
  }
  takeRound(after);
  state.exercise = after.exercises.find((item) => item.id === exercise.id);
  form.hidden = true;
  // Nothing is left to send
  fields.replaceChildren();
  showResult(state.exercise, text.replace(/\s+/g, " "));
  showRoundPanel();
  const over = after.status !== "active";
  // From here on a reload shows the result of the round
  if (over) setAddress(`?round=${after.id}`);
  nextButton.textContent = over ? "See the result" : "Next question";
  nextButton.hidden = false;
  tell(resultNews(state.exercise.result));
  state.focus = () => result;
}

function goOn() {
  openRound(state.round, state.exercise.id);
}

async function endRound() {
  try {
    const ended = await theRound(finishExerciseRound(state.round.id), state.round.id);
    takeRound(checked(ended, ended.status === "finished"));
    showSummary();
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) await startAgain(error.message);
    else throw error;
  }
}

// ---------- The end of a round ----------

function mistakeItem(exercise) {
  const item = document.createElement("li");
  item.className = "sq-skill-row";
  const { right_sentence: sentence, explanation, explanation_language: language } = exercise.result;
  item.append(correction(exercise.result));
  if (exercise.type !== "order" && exercise.type !== "match") item.append(textElement("p", sentence, "mb-1"));
  item.append(explanationNote(explanation, "small d-block text-secondary", language));
  return item;
}

function showSummary() {
  const { round } = state;
  const { score, text } = summaryTexts(round);
  byId("summary-score").textContent = score;
  byId("summary-text").textContent = text;
  const mistakes = byId("summary-mistakes");
  mistakes.replaceChildren(...mistakesOf(round).map(mistakeItem));
  mistakes.hidden = !mistakes.children.length;
  // The right answers and the unanswered questions as well (#186)
  byId("summary-all").href = historyUrl(round.id);
  showRoundPanel();
  setAddress(`?round=${round.id}`);
  showSection(byId("practice-summary"));
  state.focus = () => byId("summary-title");
}

async function chooseAnother() {
  // The counts of the levels have changed with this round
  state.options = await theOptions();
  const open = state.options.open_round_id;
  if (open) openRound(await theRound(getExerciseRound(open), open));
  else showSetup(firstChoice(state.options));
}

// ---------- Opening the page ----------

/** Shows the next question of the round after `shownId`, or its result when there is none. */
function openRound(round, shownId = null) {
  takeRound(round);
  const next = round.status === "active" ? nextExercise(round, shownId) : null;
  if (next) showQuestion(next);
  else showSummary();
}

/** The finished round in the address, or null when the player has none with that number. */
async function askedRound() {
  const roundId = roundIdFrom(window.location.search);
  if (!roundId) return null;
  try {
    return await theRound(getExerciseRound(roundId), roundId);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
}

async function load() {
  // Asked first: a round that another tab opens meanwhile is not in this list
  const kept = draftNames(playerId, DRAFT_GROUP);
  try {
    const [options, asked] = await Promise.all([theOptions(), askedRound()]);
    state.options = options;
    const open = options.open_round_id;
    // Answers to rounds that are over, or were ended somewhere else, will never be sent
    forget(oldRoundDrafts(kept, open));
    const round = asked ?? (open ? await theRound(getExerciseRound(open), open) : null);
    content.hidden = false;
    if (round) openRound(round);
    else showSetup(firstChoice(options, window.location.search));
  } catch (error) {
    if (error instanceof ApiError && error.status === 409) {
      // No character yet: creating one is the first step of the game
      window.location.replace(CHARACTER_PAGE);
      return;
    }
    // What is on the page is no longer true, so it cannot be used either
    content.hidden = true;
    showAlert(alertBox, "Your exercises could not be loaded. Refresh the page to try again.");
    if (!isLost(error)) throw error;
  } finally {
    byId("practice-loading").hidden = true;
  }
}

byId("setup-form").addEventListener("change", (event) => {
  if (event.target.name === "skill") {
    state.chosen.category = event.target.value;
    showLevels();
  } else {
    state.chosen.level = event.target.value;
  }
});
byId("setup-form").addEventListener("submit", (event) => {
  event.preventDefault();
  act(() => startRound(state.chosen));
});
form.addEventListener("submit", (event) => {
  event.preventDefault();
  act(checkAnswer);
});
nextButton.addEventListener("click", () => act(goOn));
endButton.addEventListener("click", () => act(endRound));
byId("summary-again").addEventListener("click", () => act(() => startRound(state.round)));
byId("summary-choose").addEventListener("click", () => act(chooseAnother));
act(async () => {
  await load();
  // Opening the page leaves the keyboard at its start, as on every page
  state.focus = null;
});
