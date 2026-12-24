// Login page: checks the form, exchanges email and password for an access token and opens
// the dashboard, or character creation for players who have no character yet.

import { ApiError, handleApiError } from "../api.js";
import { setLoginBusy, showDemoPlayers } from "../components/demo-players.js";
import { applyFieldErrors, clearErrorsOnEdit, setFieldError, showAlert } from "../components/form.js";
import { DASHBOARD_PAGE, safeNextPage } from "../components/navigation.js";
import { logIn, pageAfterLogin } from "../session.js";
import { SessionChangedError } from "../session.js";

const form = document.querySelector("#login-form");
const alertBox = document.querySelector("#login-alert");
const submitButton = form.querySelector('button[type="submit"]');
const fields = {
  email: form.querySelector("#login-email"),
  password: form.querySelector("#login-password"),
};

clearErrorsOnEdit(form);

// Sent here from a game page (#118): come back to it after logging in, and say why when the
// session ended rather than leaving the player wondering
const params = new URLSearchParams(window.location.search);
const nextPage = safeNextPage(params.get("next"));
if (params.get("expired") === "1") {
  showAlert(alertBox, "Your session ended. Log in to continue where you left off.", "info");
}

// A player without a character creates one first, wherever they were going
async function pageToOpen() {
  const page = await pageAfterLogin();
  return page === DASHBOARD_PAGE && nextPage ? nextPage : page;
}

function validate() {
  const errors = {};
  if (!fields.email.value.trim() || !fields.email.validity.valid) {
    errors.email = "Enter a valid email address.";
  }
  if (!fields.password.value) {
    errors.password = "Enter your password.";
  }
  return errors;
}

showDemoPlayers({ alertBox, submitButton, pageToOpen });

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  alertBox.hidden = true;

  const errors = validate();
  Object.entries(fields).forEach(([name, input]) => setFieldError(input, errors[name]));
  const firstInvalid = Object.keys(fields).find((name) => errors[name]);
  if (firstInvalid) {
    fields[firstInvalid].focus();
    return;
  }

  setLoginBusy(submitButton, true);
  submitButton.textContent = "Logging in…";
  try {
    await logIn(fields.email.value.trim(), fields.password.value);
    window.location.assign(await pageToOpen());
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      showAlert(alertBox, "Incorrect email or password.");
      fields.password.value = "";
      fields.password.focus();
    } else if (error instanceof SessionChangedError) {
      showAlert(alertBox, error.message, "warning");
    } else {
      handleApiError(error, { onFieldErrors: (fieldErrors) => applyFieldErrors(fields, fieldErrors) });
    }
    setLoginBusy(submitButton, false);
    submitButton.textContent = "Log in";
  }
});
