// Starting a quest, the same from the map, the journal, the dashboard and the end of the quest before. A quest and
// a free chat never run together, so the server ends an open chat when a quest starts; here the
// player is asked first.

import { ApiError, getChatOptions, handleApiError, startQuest } from "../api.js";
import { getSession } from "../state.js";
import { ACTION } from "./actions.js";
import { askFirst } from "./confirm.js";
import { clearEndedChatDrafts } from "./draft.js";
import { showAlert } from "./form.js";
import { dialogueUrl } from "./quests.js";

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

function askToEndChat(partner) {
  return askFirst({
    title: `End your chat with ${partner.name}?`,
    text: "Starting a quest ends this chat, and you cannot continue it later. A message you have written but not sent will be lost.",
    yes: ACTION.startQuest,
    no: "Keep the chat",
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

/**
 * A "Start quest" button was pressed: starts the quest and opens its conversation. When the server
 * refuses, `problem` (an empty role="alert" next to the button) says why.
 */
export async function startFromButton(button, questId, problem) {
  button.disabled = true;
  button.textContent = "Starting…";
  problem.hidden = true;
  try {
    const quest = await startQuestAskingFirst(questId);
    if (quest) {
      window.location.assign(dialogueUrl(quest.id));
      return;
    }
  } catch (error) {
    // For example, another quest became active in another tab: the API explains why
    if (error instanceof ApiError && error.status === 409) showAlert(problem, error.message, "warning");
    else handleApiError(error);
  }
  button.disabled = false;
  button.textContent = ACTION.startQuest;
  button.focus({ preventScroll: true });
}

/** An available quest while another one is active: what to do first, and the way there. */
export function finishFirstNote(active) {
  const note = document.createElement("p");
  note.className = "small mb-0 mt-2";
  const link = document.createElement("a");
  link.href = dialogueUrl(active.id);
  link.textContent = active.title;
  note.append("You can play one quest at a time. Finish ", link, " first, then start this one.");
  return note;
}

/** "Start quest" with the place for its problem, for an available quest. */
export function startQuestControl(questId, className) {
  const box = document.createElement("div");
  const button = document.createElement("button");
  button.type = "button";
  button.className = className;
  button.textContent = ACTION.startQuest;
  const problem = document.createElement("div");
  problem.setAttribute("role", "alert");
  problem.hidden = true;
  button.addEventListener("click", () => startFromButton(button, questId, problem));
  box.append(button, problem);
  return box;
}
