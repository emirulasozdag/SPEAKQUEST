// The quest-complete window (#119): its texts and where its main button leads.

import assert from "node:assert/strict";
import { test } from "node:test";

import { celebrationLines, nextStep } from "../js/components/celebration.js";

const done = {
  xp_gained: 60,
  xp: 110,
  level: 2,
  leveled_up: false,
  ending: null,
  unlocked_quests: [{ id: 5, slug: "the_missing_backpack", title: "The Missing Backpack" }],
  badges_earned: [],
};

test("the reward, the new total and the quests that just opened", () => {
  assert.deepEqual(celebrationLines(done), {
    xp: "+60 XP",
    level: "110 XP in total · level 2",
    unlocked: "Now open: The Missing Backpack",
    badges: [],
  });
});

test("a level up is said as one", () => {
  assert.equal(celebrationLines({ ...done, xp: 140, level: 3, leveled_up: true }).level, "Level 3! You moved up a level.");
});

test("nothing opened and no badges: those lines stay empty", () => {
  const lines = celebrationLines({ ...done, unlocked_quests: [], badges_earned: undefined });
  assert.equal(lines.unlocked, "");
  assert.deepEqual(lines.badges, []);
});

test("badges keep their icon, title and description", () => {
  const badge = { slug: "settling_in", title: "Settling In", description: "Complete your first quest.", icon: "🏠" };
  assert.deepEqual(celebrationLines({ ...done, badges_earned: [badge] }).badges, [
    { icon: "🏠", title: "Settling In", description: "Complete your first quest." },
  ]);
});

test("the main button: the ending first, then the suggested quest, else the dashboard", () => {
  const suggested = { id: 7, title: "The Job Interview" };
  assert.deepEqual(nextStep({ ...done, ending: { slug: "home_at_last" } }, suggested), {
    kind: "ending",
    label: "See how your story ended",
  });
  assert.deepEqual(nextStep(done, suggested), { kind: "quest", label: "Next quest: The Job Interview", questId: 7 });
  assert.deepEqual(nextStep(done, null), { kind: "dashboard", label: "Back to dashboard" });
});
