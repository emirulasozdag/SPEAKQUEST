// Level test (#95): ten questions and an optional writing task. The API scores everything and
// never sends the answers; this page only shows the questions and the suggestion.

import { ApiError, getPlacementTest, getProfile, handleApiError, submitPlacementTest } from "../api.js";
import { clearErrorsOnEdit, setFieldError, showAlert } from "../components/form.js";
import { renderNavbar } from "../components/navbar.js";
import { skillLabel } from "../components/skills.js";

const form = document.querySelector("#placement-form");
const loading = document.querySelector("#placement-loading");
const alertBox = document.querySelector("#placement-alert");
const resultBox = document.querySelector("#placement-result");
const submitButton = document.querySelector("#submit-button");
const writing = document.querySelector("#writing");
const unansweredNote = document.querySelector("#unanswered-note");

// The page the player came from gets the suggested level back: character creation or the profile
const FORM_PAGES = { character: "/pages/character.html", profile: "/pages/profile.html" };
const BACK_TEXT = { character: "← Back to your character", profile: "← Back to your profile" };
const from = new URLSearchParams(window.location.search).get("from");
let returnPage = FORM_PAGES[from] ?? FORM_PAGES.character;

// The way back is there from the start, also when the test cannot be loaded (#118)
function setReturnPage(kind) {
  returnPage = FORM_PAGES[kind];
  const back = document.querySelector("#back-link");
  back.href = returnPage;
  back.textContent = BACK_TEXT[kind];
  document.querySelector("#keep-level").href = returnPage;
}
setReturnPage(FORM_PAGES[from] ? from : "character");

// Opened from the profile, the player is in the game: show the game's menu
if (from === "profile") {
  const header = document.querySelector('[data-component="navbar"]');
  header.dataset.variant = "game";
  renderNavbar(header);
}

// Opened without saying where from: a player who already has a character goes back to the profile
async function guessReturnPage() {
  if (from) return;
  try {
    await getProfile();
    setReturnPage("profile");
  } catch {
    // No character yet (404) or no answer: character creation stays the way back
  }
}

let questions = [];
let minWords = 1;

function wordCount(text) {
  return text.trim() ? text.trim().split(/\s+/).length : 0;
}

function showQuestions(test) {
  questions = test.questions;
  const list = document.querySelector("#question-list");
  list.replaceChildren();
  test.questions.forEach((question, index) => {
    const fieldset = document.createElement("fieldset");
    fieldset.className = "sq-placement-question";
    fieldset.dataset.question = question.id;
    const legend = document.createElement("legend");
    legend.className = "fs-6 fw-bold mb-2";
    legend.textContent = `${index + 1}. ${question.prompt}`;
    fieldset.append(legend);
    question.options.forEach((option, optionIndex) => {
      const wrapper = document.createElement("div");
      wrapper.className = "form-check";
      const input = document.createElement("input");
      input.className = "form-check-input";
      input.type = "radio";
      input.name = `q-${question.id}`;
      input.id = `q-${question.id}-${optionIndex}`;
      input.value = String(optionIndex);
      input.addEventListener("change", () => fieldset.classList.remove("is-unanswered"));
      const label = document.createElement("label");
      label.className = "form-check-label";
      label.htmlFor = input.id;
      label.textContent = option;
      wrapper.append(input, label);
      fieldset.append(wrapper);
    });
    list.append(fieldset);
  });

  const task = test.writing_task;
  minWords = task.min_words;
  document.querySelector("#writing-prompt").textContent = task.prompt;
  writing.maxLength = task.max_chars;
  document.querySelector("#writing-help").textContent =
    `At least ${task.min_words} words, or leave it empty. Up to ${task.max_chars} characters.`;
}

function readAnswers() {
  const answers = {};
  const missing = [];
  for (const question of questions) {
    const chosen = form.querySelector(`input[name="q-${question.id}"]:checked`);
    if (chosen) {
      answers[question.id] = Number(chosen.value);
    } else {
      missing.push(question.id);
    }
  }
  return { answers, missing };
}

function showResult(result) {
  document.querySelector("#result-title").textContent = result.suggested_level;
  document.querySelector("#result-reason").textContent = result.reason;

  const skills = document.querySelector("#result-skills");
  skills.replaceChildren();
  for (const skill of result.skills) {
    const item = document.createElement("li");
    item.className = "sq-skill-row d-flex justify-content-between gap-3";
    const name = document.createElement("span");
    name.textContent = skillLabel(skill.skill);
    const score = document.createElement("span");
    score.className = "text-secondary text-nowrap";
    score.textContent = `${skill.correct} of ${skill.total}`;
    item.append(name, score);
    skills.append(item);
  }

  // Skills already practised in conversation keep the score their own messages earned (#120)
  const started = result.starting_skills.length;
  document.querySelector("#result-scores-note").textContent =
    started === result.skills.length
      ? "Your skill scores now start from these results."
      : started
        ? `These results set your starting score in ${result.starting_skills.map(skillLabel).join(", ")}. The skills you have already practised keep their scores.`
        : "You have already practised these skills in conversation, so your scores stay as they are.";

  const writingBox = document.querySelector("#result-writing");
  writingBox.replaceChildren();
  if (result.writing) {
    const heading = document.createElement("h3");
    heading.className = "sq-panel-title";
    heading.textContent = `Your writing: ${result.writing.level}`;
    const comment = document.createElement("p");
    comment.className = "mb-2";
    comment.textContent = result.writing.comment;
    writingBox.append(heading, comment);
    for (const fix of result.writing.corrections) {
      const line = document.createElement("p");
      line.className = "small mb-1";
      const wrong = document.createElement("span");
      wrong.className = "sq-wrong";
      wrong.textContent = fix.original;
      const right = document.createElement("span");
      right.className = "sq-right";
      right.textContent = fix.corrected;
      line.append(wrong, " → ", right);
      writingBox.append(line);
    }
  } else if (result.writing_note) {
    const note = document.createElement("p");
    note.className = "small text-secondary mb-0";
    note.textContent = result.writing_note;
    writingBox.append(note);
  }

  const useLevel = document.querySelector("#use-level");
  useLevel.textContent = `Use ${result.suggested_level}`;
  useLevel.href = `${returnPage}?level=${encodeURIComponent(result.suggested_level)}`;
  form.hidden = true;
  resultBox.hidden = false;
  resultBox.focus();
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  alertBox.hidden = true;
  const { answers, missing } = readAnswers();
  form.querySelectorAll(".sq-placement-question").forEach((fieldset) => {
    fieldset.classList.toggle("is-unanswered", missing.includes(fieldset.dataset.question));
  });
  unansweredNote.hidden = missing.length === 0;
  unansweredNote.textContent = missing.length
    ? `Answer every question first (${missing.length} left). Guessing is fine.`
    : "";
  const text = writing.value.trim();
  const tooShort = text && wordCount(text) < minWords;
  setFieldError(writing, tooShort ? `Write at least ${minWords} words, or leave it empty.` : null);
  if (missing.length) {
    form.querySelector(`[data-question="${missing[0]}"] input`).focus();
    return;
  }
  if (tooShort) {
    writing.focus();
    return;
  }

  submitButton.disabled = true;
  submitButton.textContent = text ? "Checking your writing…" : "Scoring…";
  try {
    showResult(await submitPlacementTest(answers, text || null));
  } catch (error) {
    if (error instanceof ApiError && (error.status === 422 || error.status === 429)) {
      showAlert(alertBox, error.message, "warning");
    } else {
      handleApiError(error);
    }
  } finally {
    submitButton.disabled = false;
    submitButton.textContent = "See my level";
  }
});

async function loadTest() {
  try {
    showQuestions(await getPlacementTest());
    form.hidden = false;
  } catch (error) {
    showAlert(alertBox, "The test could not be loaded. Refresh the page to try again.");
    handleApiError(error);
  } finally {
    loading.hidden = true;
  }
}

clearErrorsOnEdit(form);
guessReturnPage();
loadTest();
