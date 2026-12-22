// What the conversation page shows of the story (#123).

import assert from "node:assert/strict";
import { test } from "node:test";

import { chosenOnly, decisionPanelVisible, reactionParts } from "../js/components/story-view.js";

const QUEST = { decisions: 1, chosen: 0, goalsMet: 0, finished: false };

test("the choice waits until the player has met a goal", () => {
  assert.equal(decisionPanelVisible(QUEST), false);
  assert.equal(decisionPanelVisible({ ...QUEST, goalsMet: 1 }), true);
});

test("a choice already made or a finished quest keeps the panel on the page", () => {
  assert.equal(decisionPanelVisible({ ...QUEST, chosen: 1 }), true);
  assert.equal(decisionPanelVisible({ ...QUEST, finished: true }), true);
});

test("a quest without decisions never shows the panel", () => {
  assert.equal(decisionPanelVisible({ decisions: 0, chosen: 0, goalsMet: 3, finished: true }), false);
});

test("an accepted action shows the NPC's reaction and the trust it added", () => {
  const action = { suggested: "npc_pleased", accepted: true, reaction: "Alex smiles.", trust_change: 2 };
  assert.deepEqual(reactionParts(action), { text: "Alex smiles.", trust: "+2 trust" });
  // Trust already at the quest's limit: the reaction still shows, without a number
  assert.deepEqual(reactionParts({ ...action, trust_change: 0 }), { text: "Alex smiles.", trust: "" });
});

test("a refused action shows nothing, even if a reaction came with it", () => {
  const refused = { suggested: "npc_pleased", accepted: false, reaction: "Alex smiles.", trust_change: 2 };
  assert.equal(reactionParts(refused), null);
});

test("choices that could not be loaded show the panel at once, to offer trying again", () => {
  assert.equal(decisionPanelVisible({ ...QUEST, decisions: 0, failed: true }), true);
});

test("a refused action, plain continue or no action shows nothing", () => {
  assert.equal(reactionParts({ suggested: "ending_good", accepted: false, reaction: null, trust_change: 0 }), null);
  assert.equal(reactionParts({ suggested: "continue", accepted: true, reaction: null, trust_change: 0 }), null);
  assert.equal(reactionParts(null), null);
});

test("the journal lists only the choices already made, by their text", () => {
  const options = [{ id: "help", label: "Help Alex." }, { id: "leave", label: "Walk past." }];
  const decisions = [{ id: "a", options, chosen: "help" }, { id: "b", options, chosen: null }];
  assert.deepEqual(chosenOnly("Meet Your Neighbour", decisions), [{ quest_title: "Meet Your Neighbour", choice: "Help Alex." }]);
  assert.deepEqual(chosenOnly("Meet Your Neighbour", []), []);
});

test("a choice whose text is no longer in the game still shows", () => {
  const decisions = [{ id: "a", options: [], chosen: "help" }];
  assert.deepEqual(chosenOnly("Old quest", decisions), [{ quest_title: "Old quest", choice: "help" }]);
});
