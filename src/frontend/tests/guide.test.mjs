// The first-conversation guide (#119): its steps and the "seen" flag per player.

import assert from "node:assert/strict";
import { test } from "node:test";

import { GUIDE_STEPS, guideKey, hasSeenGuide, markGuideSeen, stepLabel } from "../js/components/guide.js";

function memoryStorage() {
  const values = new Map();
  return { getItem: (key) => values.get(key) ?? null, setItem: (key, value) => values.set(key, String(value)) };
}

test("four steps: goals, hint, red pen and choice", () => {
  assert.deepEqual(GUIDE_STEPS.map((step) => step.title), ["Your goals", "Stuck? Get a hint", "The red pen", "Your choice"]);
  assert.equal(stepLabel(0), "Step 1 of 4");
  assert.equal(stepLabel(3), "Step 4 of 4");
});

test("the guide is seen once per player, not once per computer", () => {
  const storage = memoryStorage();
  assert.equal(hasSeenGuide(7, storage), false);
  markGuideSeen(7, storage);
  assert.equal(hasSeenGuide(7, storage), true);
  assert.equal(hasSeenGuide(8, storage), false);
  assert.notEqual(guideKey(7), guideKey(8));
});

test("storage that refuses access never breaks the page", () => {
  const refusing = { getItem: () => { throw new Error("blocked"); }, setItem: () => { throw new Error("blocked"); } };
  assert.equal(hasSeenGuide(7, refusing), false);
  assert.doesNotThrow(() => markGuideSeen(7, refusing));
});
