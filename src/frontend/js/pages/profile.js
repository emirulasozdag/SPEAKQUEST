// Profile page: shows the saved character and account email, saves character changes, changes
// the password, downloads the player's data, resets the game progress and deletes the account.

import {
  ApiError,
  changePassword,
  deleteAccount,
  downloadPlayerData,
  getCurrentUser,
  getProfile,
  handleApiError,
  resetProgress,
} from "../api.js";
import { leaveOnPurpose } from "../api.js";
import { ACTION } from "../components/actions.js";
import { applySuggestedLevel, fillCharacterForm, saveCharacterForm } from "../components/character-form.js";
import { clearDrafts } from "../components/draft.js";
import { clearErrorsOnEdit, focusFirstInvalid, setFieldError, showAlert } from "../components/form.js";
import { CHARACTER_PAGE } from "../session.js";
import { clearSession, getSession, setSession } from "../state.js";

const form = document.querySelector("#character-form");
const fieldset = document.querySelector("#character-fields");
const alertBox = document.querySelector("#character-alert");
// Messages about the account (password, reset) appear in the account section, not above the character
const accountAlert = document.querySelector("#account-alert");
const submitButton = form.querySelector('button[type="submit"]');
const emailText = document.querySelector("#account-email");

async function loadProfile() {
  try {
    const [profile, user] = await Promise.all([getProfile(), getCurrentUser()]);
    fillCharacterForm(form, profile);
    // After the level test, its suggestion replaces the saved level until the player saves or changes it
    applySuggestedLevel(form);
    emailText.textContent = user.email;
    fieldset.disabled = false;
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      // No character yet, so there is nothing to edit
      window.location.replace(CHARACTER_PAGE);
      return;
    }
    emailText.textContent = "Could not be loaded.";
    showAlert(alertBox, "Your profile could not be loaded. Refresh the page to try again.");
    handleApiError(error);
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  submitButton.disabled = true;
  submitButton.textContent = "Saving…";

  const profile = await saveCharacterForm(form, alertBox);
  if (profile) {
    fillCharacterForm(form, profile);
    showAlert(alertBox, "Your character was saved.", "success");
  }
  submitButton.disabled = false;
  submitButton.textContent = "Save changes";
});

const deleteForm = document.querySelector("#delete-account-form");
const deleteAlert = document.querySelector("#delete-account-alert");
const deletePassword = document.querySelector("#delete-password");
const deleteConfirm = document.querySelector("#delete-confirm");
const deleteButton = deleteForm.querySelector('button[type="submit"]');

deleteForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  deleteAlert.hidden = true;
  setFieldError(deletePassword, deletePassword.value ? null : "Enter your current password.");
  setFieldError(deleteConfirm, deleteConfirm.checked ? null : "Tick the box to confirm.");
  if (focusFirstInvalid(deleteForm)) return;

  deleteButton.disabled = true;
  deleteButton.textContent = "Deleting…";
  try {
    await deleteAccount(deletePassword.value);
    clearDrafts(getSession().userId);
    leaveOnPurpose();
    clearSession();
    window.location.assign("/");
    return;
  } catch (error) {
    if (error instanceof ApiError && (error.status === 403 || error.status === 429)) {
      setFieldError(deletePassword, error.message);
      deletePassword.focus();
    } else if (error instanceof ApiError && error.status !== 401) {
      showAlert(deleteAlert, "Your account could not be deleted. Please try again.");
    } else {
      handleApiError(error);
    }
  }
  deleteButton.disabled = false;
  deleteButton.textContent = "Delete my account";
});

// ---------- Change password ----------

const passwordForm = document.querySelector("#password-form");
const passwordAlert = document.querySelector("#password-alert");
const currentPassword = document.querySelector("#current-password");
const newPassword = document.querySelector("#new-password");
const repeatPassword = document.querySelector("#repeat-password");
const passwordButton = passwordForm.querySelector('button[type="submit"]');

function closeDialog(element) {
  window.bootstrap.Modal.getOrCreateInstance(element.closest(".modal")).hide();
}

passwordForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  passwordAlert.hidden = true;
  setFieldError(currentPassword, currentPassword.value ? null : "Enter your current password.");
  setFieldError(newPassword, newPassword.value.length >= 8 ? null : "This password is too short.");
  setFieldError(repeatPassword, repeatPassword.value === newPassword.value ? null : "The two new passwords do not match.");
  if (focusFirstInvalid(passwordForm)) return;

  passwordButton.disabled = true;
  try {
    // Every older session ends with the change; this one goes on with the token it returns
    const changed = await changePassword(currentPassword.value, newPassword.value);
    const { access_token: token, expires_in: expiresIn } = changed;
    setSession({ token, tokenExpiresAt: Date.now() + expiresIn * 1000 });
    passwordForm.reset();
    closeDialog(passwordForm);
    showAlert(accountAlert, "Your password was changed. You were logged out on every other device.", "success");
  } catch (error) {
    // 403: wrong password; 429: too many wrong passwords, the message says to wait
    if (error instanceof ApiError && (error.status === 403 || error.status === 429)) {
      setFieldError(currentPassword, error.message);
      currentPassword.focus();
    } else if (error instanceof ApiError && error.status === 422) {
      setFieldError(newPassword, error.message);
      newPassword.focus();
    } else if (error instanceof ApiError && error.status !== 401) {
      showAlert(passwordAlert, "Your password could not be changed. Please try again.");
    } else {
      handleApiError(error);
    }
  }
  passwordButton.disabled = false;
});

// ---------- Reset game progress ----------

const resetForm = document.querySelector("#reset-form");
const resetAlert = document.querySelector("#reset-alert");
const resetConfirm = document.querySelector("#reset-confirm");
const resetButton = resetForm.querySelector('button[type="submit"]');

resetForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  resetAlert.hidden = true;
  setFieldError(resetConfirm, resetConfirm.checked ? null : "Tick the box to confirm.");
  if (focusFirstInvalid(resetForm)) return;

  resetButton.disabled = true;
  try {
    await resetProgress();
    clearDrafts(getSession().userId);
    resetForm.reset();
    closeDialog(resetForm);
    showAlert(accountAlert, "Your game progress was reset. Your adventure starts again from the city map.", "success");
    // The next step, right where the message is (#118)
    const map = document.createElement("a");
    map.className = "alert-link d-block mt-1";
    map.href = "/pages/map.html";
    map.textContent = ACTION.openMap;
    accountAlert.append(map);
  } catch (error) {
    if (error instanceof ApiError && error.status !== 401) {
      showAlert(resetAlert, "Your progress could not be reset. Please try again.");
    } else {
      handleApiError(error);
    }
  }
  resetButton.disabled = false;
});

// ---------- Download my data (#135) ----------

// The same download from the account section and from the delete dialog; the message appears
// next to the button that was pressed
async function downloadMyData(button, alertElement) {
  alertElement.hidden = true;
  const label = button.textContent;
  button.disabled = true;
  button.textContent = "Preparing your file…";
  try {
    const { blob, filename } = await downloadPlayerData();
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = filename;
    document.body.append(link);
    link.click();
    link.remove();
    // The browser has the file once the click is handled
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    showAlert(alertElement, `Your data was downloaded as ${filename}.`, "success");
  } catch (error) {
    // 429: downloaded several times just now, the message says how long to wait
    if (error instanceof ApiError && error.status === 429) {
      showAlert(alertElement, error.message);
    } else if (error instanceof ApiError && error.status !== 401) {
      showAlert(alertElement, "Your data could not be downloaded. Please try again.");
    } else {
      handleApiError(error);
    }
  }
  button.disabled = false;
  button.textContent = label;
}

document.querySelector("#download-data").addEventListener("click", (event) => {
  downloadMyData(event.currentTarget, accountAlert);
});
document.querySelector("#delete-download-data").addEventListener("click", (event) => {
  downloadMyData(event.currentTarget, deleteAlert);
});

clearErrorsOnEdit(form);
clearErrorsOnEdit(deleteForm);
clearErrorsOnEdit(passwordForm);
clearErrorsOnEdit(resetForm);
loadProfile();

// "Play again from the start" on the ending screen opens the reset dialog directly (#118)
if (window.location.hash === "#reset") {
  window.addEventListener("load", () => {
    window.bootstrap.Modal.getOrCreateInstance(document.querySelector("#reset-dialog")).show();
  });
}
