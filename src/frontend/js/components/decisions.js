// Story decisions of a started quest, shown next to the conversation. The options come from the
// API without their effects; the backend applies flags and trust when one is chosen.

import { ApiError, getDecisions, handleApiError, makeDecision } from "../api.js";
import { showAlert } from "./form.js";
import { trustText } from "./relationships.js";

function chosenNote(decision) {
  const option = decision.options.find((item) => item.id === decision.chosen);
  const note = document.createElement("p");
  note.className = "small text-secondary mb-0";
  note.textContent = `You chose: ${option?.label ?? decision.chosen}`;
  if (!decision.reaction) return note;
  const reaction = document.createElement("span");
  reaction.className = "d-block fst-italic mt-1";
  reaction.textContent = decision.reaction;
  note.append(reaction);
  return note;
}

function resultNote(result) {
  return result.npcs.map((npc) => `${npc.name} trusts you more (${trustText(npc)}).`).join(" ");
}

function decisionItem(decision, questId, panel) {
  const item = document.createElement("fieldset");
  item.className = "mb-3";
  const legend = document.createElement("legend");
  legend.className = "fs-6 mb-2";
  legend.textContent = decision.prompt;
  item.append(legend);

  if (decision.chosen) {
    item.append(chosenNote(decision));
    return item;
  }

  const buttons = document.createElement("div");
  buttons.className = "d-grid gap-2";
  for (const option of decision.options) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn btn-outline-primary text-start";
    button.textContent = option.label;
    button.addEventListener("click", async () => {
      buttons.querySelectorAll("button").forEach((other) => { other.disabled = true; });
      try {
        const result = await makeDecision(questId, decision.id, option.id);
        buttons.replaceWith(chosenNote({ ...decision, chosen: option.id, reaction: result.reaction }));
        // The dialogue page shows "Complete quest" once no decision is left open
        panel.dispatchEvent(new CustomEvent("decision-made"));
        const message = resultNote(result);
        if (message) showAlert(panel.querySelector("[data-decision-alert]"), message, "success");
      } catch (error) {
        buttons.querySelectorAll("button").forEach((other) => { other.disabled = false; });
        if (error instanceof ApiError && (error.status === 400 || error.status === 409)) {
          showAlert(panel.querySelector("[data-decision-alert]"), error.message, "warning");
        } else {
          handleApiError(error);
        }
      }
    });
    buttons.append(button);
  }
  item.append(buttons);
  return item;
}

// Where the keyboard goes after "Try again": the new "Try again" or the first choice; the panel's
// heading when every choice was already made; the reply box when the panel is hidden again.
function retryFocusTarget(panel, body) {
  if (panel.hidden) {
    const reply = document.querySelector("#player-message");
    return reply && !reply.disabled ? reply : null;
  }
  const button = body.querySelector("button");
  if (button) return button;
  const heading = panel.querySelector("h2");
  heading?.setAttribute("tabindex", "-1");
  return heading;
}

// Fills the panel with the quest's decisions. The page decides when the panel is shown
// (story-view.js). Resolves to how many decisions the quest has and how many are still open
// (a quest cannot be completed while one is), or { failed: true } when they could not be loaded:
// the panel then says so and offers to try again, and onRetry gets the new counts.
export async function showDecisions(panel, questId, onRetry = () => {}) {
  const body = panel.querySelector("[data-decision-list]");
  try {
    const decisions = await getDecisions(questId);
    if (!decisions.length) {
      body.replaceChildren();
      return { failed: false, total: 0, open: 0 };
    }
    body.replaceChildren(...decisions.map((decision) => decisionItem(decision, questId, panel)));
    return { failed: false, total: decisions.length, open: decisions.filter((decision) => !decision.chosen).length };
  } catch (error) {
    // The conversation still works without this panel; the server still refuses to complete
    if (error instanceof ApiError && error.status === 409) return { failed: false, total: 0, open: 0 };
    if (!(error instanceof ApiError) || error.status === 401) handleApiError(error);
    const note = document.createElement("p");
    note.className = "small mb-2";
    note.textContent = "Your choices for this quest could not be loaded.";
    const retry = document.createElement("button");
    retry.type = "button";
    retry.className = "btn btn-outline-primary btn-sm";
    retry.textContent = "Try again";
    retry.addEventListener("click", async () => {
      retry.disabled = true;
      const result = await showDecisions(panel, questId, onRetry);
      onRetry(result);
      // Only when the keyboard was left nowhere (its button is gone) is it moved; a player who went
      // on to type meanwhile keeps their place, so Enter never picks a choice by surprise
      if (document.activeElement === retry || !document.activeElement || document.activeElement === document.body) {
        retryFocusTarget(panel, body)?.focus();
      }
    });
    body.replaceChildren(note, retry);
    return { failed: true, total: 0, open: 0 };
  }
}
