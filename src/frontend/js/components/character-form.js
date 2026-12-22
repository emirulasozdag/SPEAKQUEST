// The character form shared by character creation and the profile page.
// Both pages use the same field ids, so this module reads, fills, checks and saves them. Only the
// profile has the weekly goal (#141); without its field the request leaves the goal out.

import { handleApiError, saveProfile } from "../api.js";
import { applyFieldErrors, setFieldError, showAlert } from "./form.js";

const NAME_MAX_LENGTH = 30;

function characterFields(form) {
  const fields = {
    character_name: form.querySelector("#character-name"),
    avatar: form.querySelector("#avatar"),
    english_level: form.querySelector("#english-level"),
    learning_goal: form.querySelector("#learning-goal"),
    explanation_language: form.querySelector("#explanation-language"),
  };
  const weeklyGoal = form.querySelector("#weekly-goal");
  return weeklyGoal ? { ...fields, weekly_goal: weeklyGoal } : fields;
}

function readCharacter(form) {
  const data = new FormData(form);
  const character = {
    character_name: data.get("character_name").trim(),
    avatar: Number(data.get("avatar")),
    english_level: data.get("english_level"),
    learning_goal: data.get("learning_goal"),
    explanation_language: data.get("explanation_language"),
  };
  // "No goal" is sent as null, which removes a saved goal
  if (data.has("weekly_goal")) character.weekly_goal = Number(data.get("weekly_goal")) || null;
  return character;
}

function validateCharacter(character) {
  const errors = {};
  if (!character.character_name) {
    errors.character_name = "Give your character a name.";
  } else if (character.character_name.length > NAME_MAX_LENGTH) {
    errors.character_name = `Use at most ${NAME_MAX_LENGTH} characters.`;
  }
  return errors;
}

export function fillCharacterForm(form, profile) {
  form.querySelector("#character-name").value = profile.character_name;
  form.querySelector(`#avatar-${profile.avatar}`).checked = true;
  form.querySelector("#english-level").value = profile.english_level;
  form.querySelector("#learning-goal").value = profile.learning_goal;
  form.querySelector("#explanation-language").value = profile.explanation_language;
  const weeklyGoal = form.querySelector("#weekly-goal");
  if (weeklyGoal) weeklyGoal.value = profile.weekly_goal ?? "";
}

// The fields as they stand, checked or not, for the draft of character creation
export function characterDraft(form) {
  return Object.fromEntries(new FormData(form));
}

// Puts a kept draft back. It comes from the browser's storage, so a choice the form does not have
// (an older version of the page, an edited entry) is left out.
export function restoreCharacterDraft(form, draft) {
  if (typeof draft?.character_name === "string") {
    form.querySelector("#character-name").value = draft.character_name.slice(0, NAME_MAX_LENGTH);
  }
  const avatar = [...form.querySelectorAll('input[name="avatar"]')].find((input) => input.value === draft?.avatar);
  if (avatar) avatar.checked = true;
  for (const name of ["english_level", "learning_goal", "explanation_language"]) {
    const select = form.querySelector(`select[name="${name}"]`);
    if ([...select.options].some((option) => option.value === draft?.[name])) select.value = draft[name];
  }
}

// Preselects the level the level test suggested (?level=A1 to B2, #95, #113) and says where it came from.
// The player can still change it before saving. Returns whether there was a suggestion.
export function applySuggestedLevel(form) {
  const level = new URLSearchParams(window.location.search).get("level");
  const select = form.querySelector("#english-level");
  if (![...select.options].some((option) => option.value === level)) return false;
  select.value = level;
  const note = form.querySelector("#level-test-note");
  note.textContent = `${level} was suggested by your level test. You can still change it.`;
  return true;
}

// Checks and saves the form. Returns the saved profile, or null when the player has to fix
// something first; the problems are already shown next to the fields or in alertBox.
export async function saveCharacterForm(form, alertBox) {
  const fields = characterFields(form);
  const character = readCharacter(form);
  alertBox.hidden = true;

  const errors = validateCharacter(character);
  Object.entries(fields).forEach(([name, field]) => setFieldError(field, errors[name]));
  if (errors.character_name) {
    fields.character_name.focus();
    return null;
  }

  try {
    return await saveProfile(character);
  } catch (error) {
    handleApiError(error, {
      onFieldErrors: (fieldErrors) => {
        if (!applyFieldErrors(fields, fieldErrors)) {
          showAlert(alertBox, "Some details could not be saved. Check the form and try again.");
        }
      },
    });
    return null;
  }
}
