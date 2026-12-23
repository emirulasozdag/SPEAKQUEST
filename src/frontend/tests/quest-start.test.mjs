import assert from "node:assert/strict";
import { test } from "node:test";

import { openChatPartner } from "../js/components/quest-start.js";

test("the partner of the open chat is found among the people the player met", () => {
  const alex = { name: "Alex", open_chat_id: null };
  const olivia = { name: "Olivia", open_chat_id: 12 };
  assert.equal(openChatPartner({ partners: [alex, olivia] }), olivia);
  assert.equal(openChatPartner({ partners: [alex] }), null);
  assert.equal(openChatPartner({ partners: [] }), null);
  assert.equal(openChatPartner(null), null);
});
