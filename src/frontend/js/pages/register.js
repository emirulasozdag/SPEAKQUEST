// Register page: validates the form, creates the account through the API, logs the new player
// in and moves on to character creation.

import { ApiError, LOGIN_PAGE, handleApiError, registerUser } from "../api.js";
import { showDemoPlayers } from "../components/demo-players.js";
import { applyFieldErrors, clearErrorsOnEdit, setFieldError } from "../components/form.js";
import { showAlert } from "../components/form.js";
import { CHARACTER_PAGE, logIn } from "../session.js";
import { SessionChangedError, sessionNow } from "../session.js";
import { hasValidSession } from "../state.js";

const form = document.querySelector("#register-form");
const alertBox = document.querySelector("#register-alert");
const submitButton = form.querySelector('button[type="submit"]');
const fields = {
  email: form.querySelector("#register-email"),
  password: form.querySelector("#register-password"),
  confirm: form.querySelector("#register-password-confirm"),
};

clearErrorsOnEdit(form);
showDemoPlayers({ alertBox, submitButton });

function validate() {
  const errors = {};
  if (!fields.email.value.trim() || !fields.email.validity.valid) {
    errors.email = "Enter a valid email address.";
  }
  if (fields.password.value.length < 8) {
    errors.password = "This password is too short.";
  }
  if (fields.confirm.value !== fields.password.value) {
    errors.confirm = "The passwords do not match.";
  }
  return errors;
}

// Set when the account was made, but somebody logged in or out in another tab meanwhile. The login
// page would lead on to their game, so the player stays here and logs in with this form (#177).
let readyEmail = null;

// The password is asked for again: whoever sits here later must not get in with one click
function askToLogIn(email) {
  readyEmail = email;
  showAlert(
    alertBox,
    "Your account is ready, but you are not logged in yet: somebody has logged in or out in another tab. Type your password to log in.",
    "warning",
  );
  fields.email.readOnly = true;
  fields.password.value = "";
  fields.password.autocomplete = "current-password";
  fields.confirm.value = "";
  fields.confirm.parentElement.hidden = true;
  document.querySelector("#register-password-help").hidden = true;
  submitButton.disabled = false;
  submitButton.textContent = "Log in to my new account";
  fields.password.focus();
}

async function logInToReady() {
  submitButton.disabled = true;
  try {
    await logIn(readyEmail, fields.password.value);
    window.location.assign(CHARACTER_PAGE);
    return;
  } catch (error) {
    fields.password.value = "";
    if (error instanceof ApiError && error.status === 401) {
      setFieldError(fields.password, "Incorrect password.");
    } else if (error instanceof SessionChangedError) {
      showAlert(alertBox, error.message, "warning");
    } else {
      handleApiError(error);
    }
  }
  submitButton.disabled = false;
  fields.password.focus();
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  alertBox.hidden = true;
  if (readyEmail) {
    await logInToReady();
    return;
  }

  const errors = validate();
  Object.entries(fields).forEach(([name, input]) => setFieldError(input, errors[name]));
  const firstInvalid = Object.keys(fields).find((name) => errors[name]);
  if (firstInvalid) {
    fields[firstInvalid].focus();
    return;
  }

  const email = fields.email.value.trim();
  const password = fields.password.value;
  submitButton.disabled = true;
  submitButton.textContent = "Creating account…";
  const before = sessionNow();
  try {
    await registerUser(email, password);
  } catch (error) {
    if (error instanceof ApiError && error.status === 409) {
      setFieldError(fields.email, "An account with this email already exists.");
      fields.email.focus();
    } else {
      handleApiError(error, { onFieldErrors: (fieldErrors) => applyFieldErrors(fields, fieldErrors) });
    }
    submitButton.disabled = false;
    submitButton.textContent = "Create account";
    return;
  }

  try {
    await logIn(email, password, before);
    window.location.assign(CHARACTER_PAGE);
  } catch (error) {
    if (error instanceof SessionChangedError || hasValidSession()) {
      askToLogIn(email);
      return;
    }
    // The account exists even if the automatic login failed, so the player can log in by hand
    window.location.assign(LOGIN_PAGE);
  }
});
