// Starting a quest, the same from the map, the dashboard and the end of the quest before. A quest and
// a free chat never run together, so the server ends an open chat when a quest starts; here the
// player is asked first.

import { ApiError, getChatOptions, startQuest } from "../api.js";
import { getSession } from "../state.js";
import { ACTION } from "./actions.js";
import { clearEndedChatDrafts } from "./draft.js";

/** The person the player is in an open chat with, from GET /chats/options, or null. */
export function openChatPartner(options) {
  return options?.partners.find((partner) => partner.open_chat_id) ?? null;
}

// Asked at the moment of the click: a chat may have been opened after this page was loaded
async function partnerNow() {
  try {
    return openChatPartner(await getChatOptions());
  } catch (error) {
    // No character, so no chat either. Any other failure stops the start: without an answer a chat
    // could end without a word.
    if (error instanceof ApiError && error.status === 409) return null;
    throw error;
  }
}

// Resolves to true for "Start quest"; the other button and Escape keep the chat
function askToEndChat(partner) {
  const dialog = document.createElement("dialog");
  dialog.className = "sq-rule-card";
  dialog.setAttribute("aria-labelledby", "end-chat-title");
  dialog.setAttribute("aria-describedby", "end-chat-text");
  dialog.innerHTML = `
    <h2 class="sq-page-heading" id="end-chat-title"></h2>
    <p id="end-chat-text">Starting a quest ends this chat, and you cannot continue it later. A message you have written but not sent will be lost.</p>
    <form method="dialog" class="d-flex flex-wrap gap-2">
      <button class="btn btn-primary" value="keep">Keep the chat</button>
      <button class="btn btn-outline-primary" value="start">${ACTION.startQuest}</button>
    </form>`;
  dialog.querySelector("h2").textContent = `End your chat with ${partner.name}?`;
  document.body.append(dialog);
  dialog.showModal();
  return new Promise((resolve) => {
    dialog.addEventListener("close", () => {
      dialog.remove();
      resolve(dialog.returnValue === "start");
    });
  });
}

/** Starts the quest and returns it; null when the player keeps their open chat instead. */
export async function startQuestAskingFirst(questId) {
  const partner = await partnerNow();
  if (partner && !(await askToEndChat(partner))) return null;
  const quest = await startQuest(questId);
  clearEndedChatDrafts(getSession().userId);
  return quest;
}
