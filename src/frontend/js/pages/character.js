// Character creation: the step after registering. Saves the character and opens the dashboard.
// Until then the form is kept in this browser, so the way to the level test and back loses nothing.

import { ApiError, getProfile, handleApiError } from "../api.js";
import {
  applySuggestedLevel,
  characterDraft,
  restoreCharacterDraft,
  saveCharacterForm,
} from "../components/character-form.js";
import { clearCharacterDraft, loadCharacterDraft, saveCharacterDraft } from "../components/draft.js";
import { clearErrorsOnEdit } from "../components/form.js";
import { DASHBOARD_PAGE } from "../session.js";
import { getSession } from "../state.js";

const form = document.querySelector("#character-form");
const alertBox = document.querySelector("#character-alert");
const submitButton = form.querySelector('button[type="submit"]');

// Whose draft this page reads and writes, also after the session has ended
const playerId = getSession().userId;
let created = false;

function keepDraft() {
  return !created && saveCharacterDraft(playerId, characterDraft(form));
}

function openGame(leave) {
  created = true;
  clearCharacterDraft(playerId);
  leave(DASHBOARD_PAGE);
}

// A player who already has a character goes straight to the game.
async function skipIfCharacterExists() {
  try {
    await getProfile();
    openGame((page) => window.location.replace(page));
  } catch (error) {
    if (!(error instanceof ApiError && error.status === 404)) {
      handleApiError(error);
    }
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  submitButton.disabled = true;
  submitButton.textContent = "Moving in…";

  const profile = await saveCharacterForm(form, alertBox);
  if (profile) {
    openGame((page) => window.location.assign(page));
    return;
  }
  submitButton.disabled = false;
  submitButton.textContent = "Move to London";
});

clearErrorsOnEdit(form);
form.addEventListener("input", keepDraft);
restoreCharacterDraft(form, loadCharacterDraft(playerId));
// The suggestion is part of the draft now. Without ?level= a reload cannot put it back over a level
// the player chose after it.
if (applySuggestedLevel(form) && keepDraft()) {
  window.history.replaceState(null, "", window.location.pathname);
}
skipIfCharacterExists();
