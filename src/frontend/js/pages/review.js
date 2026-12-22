// Review page (#121): today's cards from the player's own mistakes. The player writes the marked
// words correctly; the server checks the answer and decides when the card comes back.

import { ApiError, answerReviewCard, getReviewDeck, handleApiError } from "../api.js";
import { explanationNote } from "../components/explanation.js";
import { showAlert } from "../components/form.js";
import { cardsTodayText, comesBackText, deckTotalsText, doneText, localDay } from "../components/review.js";
import { ruleButton } from "../components/rule-card.js";
import { skillLabel } from "../components/skills.js";

const loading = document.querySelector("#review-loading");
const content = document.querySelector("#review-content");
const alertBox = document.querySelector("#review-alert");
const cardBox = document.querySelector("#review-card");
const form = document.querySelector("#review-form");
const input = document.querySelector("#review-answer");
const checkButton = document.querySelector("#review-check");
const answerError = document.querySelector("#review-answer-error");
const result = document.querySelector("#review-result");
const nextButton = document.querySelector("#review-next");

const state = { deck: null, index: 0, answered: 0 };

// Cards still to answer today: the one on screen counts until its answer is in
function left() {
  return state.deck.cards.length - state.index - (nextButton.hidden ? 0 : 1);
}

function showCount() {
  document.querySelector("#review-count").textContent = cardsTodayText(Math.max(0, left()));
  document.querySelector("#review-totals").textContent = deckTotalsText(state.deck);
}

// The player's sentence with the mistake underlined in red pencil, as in the conversation. The
// server says where the mistake is, by the same rule it checks the answer with.
function sentenceWithMistake(card) {
  const line = document.querySelector("#review-card-sentence");
  const { sentence, mark_start: start, mark_end: end } = card;
  if (start == null || end == null) {
    line.replaceChildren(sentence);
    return;
  }
  const mark = document.createElement("mark");
  mark.className = "sq-pencil";
  mark.textContent = sentence.slice(start, end);
  line.replaceChildren(sentence.slice(0, start), mark, sentence.slice(end));
}

function showCard() {
  const card = state.deck.cards[state.index];
  if (!card) {
    showDone();
    return;
  }
  document.querySelector("#review-card-step").textContent =
    `Card ${state.index + 1} of ${state.deck.cards.length}${card.is_new ? " · new" : ""}`;
  document.querySelector("#review-card-title").textContent = skillLabel(card.category);
  document.querySelector("#review-card-quest").textContent = `You wrote this in ${card.quest_title}:`;
  document.querySelector("#review-card-wrong").textContent = `“${card.original}”`;
  sentenceWithMistake(card);
  form.hidden = false;
  input.value = "";
  input.disabled = false;
  checkButton.disabled = false;
  answerError.hidden = true;
  input.removeAttribute("aria-invalid");
  result.hidden = true;
  nextButton.hidden = true;
  cardBox.hidden = false;
  document.querySelector("#review-done").hidden = true;
  showCount();
}

function showDone() {
  cardBox.hidden = true;
  const done = document.querySelector("#review-done");
  const answered = state.deck.answered_today + state.answered;
  // The deck as it is now: today's answers count, the cards shown are no longer waiting
  document.querySelector("#review-done-text").textContent = doneText({ ...state.deck, answered_today: answered });
  done.hidden = false;
  showCount();
}

function showResult(card, answer) {
  result.replaceChildren();
  result.className = `sq-review-result ${answer.correct ? "is-right" : "is-wrong"}`;
  const verdict = document.createElement("p");
  verdict.className = "fw-bold mb-1";
  verdict.textContent = answer.correct ? "✓ Right!" : "✗ Not quite. Here is the correction:";
  const change = document.createElement("p");
  change.className = "mb-1";
  const wrong = document.createElement("span");
  wrong.className = "sq-wrong";
  wrong.textContent = answer.original;
  const right = document.createElement("span");
  right.className = "sq-right";
  right.textContent = answer.corrected;
  change.append(wrong, " → ", right);
  result.append(verdict, change);
  if (answer.corrected_sentence) {
    const whole = document.createElement("p");
    whole.className = "small mb-1";
    whole.textContent = `The whole sentence: ${answer.corrected_sentence}`;
    result.append(whole);
  }
  const explanation = explanationNote(answer.explanation, "small d-block mb-1", answer.explanation_language);
  const when = document.createElement("p");
  when.className = "small text-secondary mb-1";
  when.textContent = comesBackText(answer.due_on, localDay(), answer.correct);
  result.append(explanation, when, ruleButton(card.category));
  result.hidden = false;
}

async function onCheck(event) {
  event.preventDefault();
  const card = state.deck.cards[state.index];
  const text = input.value.trim();
  if (!text) {
    answerError.hidden = false;
    input.setAttribute("aria-invalid", "true");
    input.focus();
    return;
  }
  answerError.hidden = true;
  input.removeAttribute("aria-invalid");
  checkButton.disabled = true;
  input.disabled = true;
  try {
    const answer = await answerReviewCard(card.error_id, text);
    state.answered += 1;
    // The card leaves today's deck: it is learned, or waits for the day the server gave it
    if (answer.learned) state.deck.learned += 1;
    else state.deck.later += 1;
    showResult(card, answer);
    form.hidden = true;
    nextButton.textContent = state.index + 1 < state.deck.cards.length ? "Next card" : "Finish";
    nextButton.hidden = false;
    showCount();
    result.focus();
  } catch (error) {
    if (error instanceof ApiError && (error.status === 409 || error.status === 404)) {
      // Answered in another tab, or the game was reset: the page starts again from the server's deck
      showAlert(alertBox, error.message, "warning");
      await loadDeck();
      return;
    }
    handleApiError(error);
    checkButton.disabled = false;
    input.disabled = false;
  }
}

function onNext() {
  state.index += 1;
  showCard();
  if (!cardBox.hidden) input.focus();
}

async function loadDeck() {
  try {
    state.deck = await getReviewDeck();
    state.index = 0;
    state.answered = 0;
    content.hidden = false;
    showCard();
  } catch (error) {
    showAlert(alertBox, "Your review cards could not be loaded. Refresh the page to try again.");
    handleApiError(error);
  } finally {
    loading.hidden = true;
  }
}

form.addEventListener("submit", onCheck);
nextButton.addEventListener("click", onNext);
loadDeck();
