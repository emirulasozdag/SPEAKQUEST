// The demo players for a presentation, on every page for visitors (landing, log in, register):
// one click opens the game as one of them. Listed only while the server runs in demo mode;
// anywhere else the request answers 404 and the section stays hidden.

import { getDemoAccounts, handleApiError } from "../api.js";
import { SessionChangedError, logInAsDemo, pageAfterLogin } from "../session.js";
import { showAlert } from "./form.js";

// One login at a time: two of them would decide by chance who is logged in (#177)
export function setLoginBusy(submitButton, value) {
  for (const button of document.querySelectorAll(".sq-demo-player")) button.disabled = value;
  if (submitButton) submitButton.disabled = value;
}

/** submitButton: the page's own form, if it has one. pageToOpen: where a login leads. */
export async function showDemoPlayers({ alertBox, submitButton = null, pageToOpen = pageAfterLogin }) {
  let players;
  try {
    players = await getDemoAccounts();
  } catch {
    return;
  }
  if (!players.length) {
    return;
  }

  async function open(player) {
    // The form is already logging somebody in
    if (submitButton?.disabled) return;
    alertBox.hidden = true;
    setLoginBusy(submitButton, true);
    try {
      await logInAsDemo(player.slug);
      window.location.assign(await pageToOpen());
    } catch (error) {
      setLoginBusy(submitButton, false);
      if (error instanceof SessionChangedError) {
        showAlert(alertBox, error.message, "warning");
        return;
      }
      showAlert(alertBox, `${player.character_name} could not be opened. Seed the demo players again and retry.`);
      handleApiError(error);
    }
  }

  document.querySelector("#demo-player-list").replaceChildren(
    ...players.map((player) => {
      const item = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.className = "sq-demo-player";
      button.disabled = Boolean(submitButton?.disabled);
      const name = document.createElement("strong");
      name.textContent = `${player.character_name} · ${player.label}`;
      const description = document.createElement("span");
      description.textContent = player.description;
      button.append(name, description);
      button.addEventListener("click", () => open(player));
      item.append(button);
      return item;
    }),
  );
  document.querySelector("#demo-players").hidden = false;
}
