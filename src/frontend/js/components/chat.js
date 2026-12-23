// Free chat wording (#139). Pure functions, so they are tested without a browser
// (tests/chat.test.mjs).

import { ACTION } from "./actions.js";
import { skillLabel } from "./skills.js";

export const CHAT_PAGE = "/pages/chat.html";

/** Who someone is and where: the place is left out when the role already names it (#184). */
export function partnerText({ role, location_name: place }) {
  return role.includes(place) ? role : `${role}, ${place}`;
}

// "3 of 8 messages"
export function messagesText(sent, max) {
  return `${sent} of ${max} ${max === 1 ? "message" : "messages"}`;
}

// The line under the conversation header
export function chatStatusText(chat) {
  if (chat.status === "finished") return "This chat has ended.";
  const left = chat.max_messages - chat.player_messages;
  if (left === 1) return `You can send one more message. Then ${chat.npc_name} will say goodbye.`;
  return `You've sent ${messagesText(chat.player_messages, chat.max_messages)}.`;
}

// Why no chat can start, or null when one can
export function startBlockedText(options) {
  if (!options.partners.length) {
    return "Finish a quest first. Then you can chat with the person you met.";
  }
  if (options.quest_active) {
    return "Finish your current quest before starting a chat.";
  }
  return null;
}

// Where the player goes when no chat can start: back to the open quest, or to the map for one (#184)
export function blockedStep(options) {
  return options.quest_active
    ? { label: ACTION.continueQuest, href: "/pages/dialogue.html" }
    : { label: ACTION.openMap, href: "/pages/map.html" };
}

// The empty right page never asks for something the player cannot do now
export function placeholderText(options, chats) {
  if (!startBlockedText(options)) return "Choose someone to start a chat, or open one of your chats to read it again.";
  return chats.length ? "Open one of your chats to read it again." : "Your conversation will appear here.";
}

// The summary's line about mistakes. Mistakes are only counted in messages the NPC understood, so
// "no mistakes" is not praise when the NPC did not understand the player.
export function mistakesText(summary, npcName) {
  if (summary.mistakes) {
    const where = summary.understood < summary.messages_sent
      ? `Mistakes found in the messages ${npcName} understood`
      : "Mistakes in this chat";
    // No type is named when two are equally common
    const top = summary.top_category ? ` Most common type: ${skillLabel(summary.top_category)}.` : "";
    return `${where}: ${summary.mistakes}.${top}`;
  }
  if (!summary.messages_sent) return "";
  if (!summary.understood) return "Try shorter, clearer sentences next time.";
  if (summary.understood < summary.messages_sent) return `No mistakes were found in the messages ${npcName} understood.`;
  return "No mistakes found. Well done!";
}

// "Chat with Alex · 21 Dec" for the list of past chats
export function pastChatTitle(chat, locale = "en-GB") {
  const day = new Date(chat.started_at).toLocaleDateString(locale, { day: "numeric", month: "short" });
  return `Chat with ${chat.npc_name} · ${day}`;
}

export function chatUrl(chatId) {
  return `${CHAT_PAGE}?chat=${encodeURIComponent(chatId)}`;
}

// The ?chat= id of the page's address, or null
export function chatIdFrom(search) {
  const value = new URLSearchParams(search).get("chat");
  return value && /^\d+$/.test(value) ? Number(value) : null;
}
