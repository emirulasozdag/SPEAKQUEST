// Free chat wording (#139): js/components/chat.js
import assert from "node:assert/strict";
import test from "node:test";

import {
  blockedStep,
  placeholderText,
  chatIdFrom,
  chatStatusText,
  chatUrl,
  messagesText,
  mistakesText,
  partnerText,
  pastChatTitle,
  startBlockedText,
} from "../js/components/chat.js";

const chat = { status: "active", player_messages: 3, max_messages: 8, npc_name: "Alex" };

test("the message count reads naturally", () => {
  assert.equal(messagesText(3, 8), "3 of 8 messages");
  assert.equal(messagesText(0, 1), "0 of 1 message");
});

test("the status line counts the messages and warns before the goodbye", () => {
  assert.equal(chatStatusText(chat), "You've sent 3 of 8 messages.");
  assert.equal(chatStatusText({ ...chat, player_messages: 7 }), "You can send one more message. Then Alex will say goodbye.");
  assert.equal(chatStatusText({ ...chat, status: "finished" }), "This chat has ended.");
});

test("a chat cannot start without a partner or during a quest", () => {
  assert.match(startBlockedText({ partners: [], quest_active: false }), /Finish a quest first/);
  assert.match(startBlockedText({ partners: [{}], quest_active: true }), /current quest/);
  assert.equal(startBlockedText({ partners: [{}], quest_active: false }), null);
});

test("a blocked chat page shows the way on and asks for nothing impossible", () => {
  const playing = { partners: [{}], quest_active: true };
  assert.deepEqual(blockedStep(playing), { label: "Continue quest", href: "/pages/dialogue.html" });
  assert.deepEqual(blockedStep({ partners: [], quest_active: false }), { label: "Open the city map", href: "/pages/map.html" });
  assert.equal(placeholderText(playing, []), "Your conversation will appear here.");
  assert.equal(placeholderText(playing, [{}]), "Open one of your chats to read it again.");
  assert.match(placeholderText({ partners: [{}], quest_active: false }, []), /^Choose someone/);
});

test("no mistakes is praise only when the NPC understood every message", () => {
  const summary = { messages_sent: 3, understood: 3, mistakes: 0, top_category: null };
  assert.equal(mistakesText(summary, "Alex"), "No mistakes found. Well done!");
  assert.equal(mistakesText({ ...summary, understood: 1 }, "Alex"), "No mistakes were found in the messages Alex understood.");
  assert.equal(mistakesText({ ...summary, understood: 0 }, "Alex"), "Try shorter, clearer sentences next time.");
  assert.equal(mistakesText({ ...summary, messages_sent: 0, understood: 0 }, "Alex"), "");
  assert.equal(
    mistakesText({ ...summary, mistakes: 5, top_category: "past_simple" }, "Alex"),
    "Mistakes in this chat: 5. Most common type: Past Simple.",
  );
  assert.equal(
    mistakesText({ ...summary, understood: 2, mistakes: 1, top_category: "past_simple" }, "Alex"),
    "Mistakes found in the messages Alex understood: 1. Most common type: Past Simple.",
  );
  assert.equal(mistakesText({ ...summary, mistakes: 2 }, "Alex"), "Mistakes in this chat: 2.");
});

// In English whatever language the browser is set to, like every date in the game
test("a past chat is titled with the NPC and the day", () => {
  assert.equal(pastChatTitle({ npc_name: "Alex", started_at: "2026-12-21T10:00:00Z" }), "Chat with Alex · 21 Dec");
});

test("the chat id goes in and out of the address", () => {
  assert.equal(chatUrl(12), "/pages/chat.html?chat=12");
  assert.equal(chatIdFrom("?chat=12"), 12);
  assert.equal(chatIdFrom("?chat=12abc"), null);
  assert.equal(chatIdFrom(""), null);
});

test("the place is not written twice when the role already names it", () => {
  assert.equal(
    partnerText({ role: "Your neighbour in flat 3B", location_name: "Linden House" }),
    "Your neighbour in flat 3B, Linden House",
  );
  assert.equal(
    partnerText({ role: "Hiring manager at Bright Path Travel", location_name: "Bright Path Travel" }),
    "Hiring manager at Bright Path Travel",
  );
});
