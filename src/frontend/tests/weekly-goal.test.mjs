// The words of the weekly goal on the dashboard (#141). The API counts the days.

import assert from "node:assert/strict";
import { test } from "node:test";

import { dayLabels, weekText } from "../js/components/badges.js";

function week(goal, practised, { reachable = true } = {}) {
  const toGo = Math.max(0, goal - practised);
  return { goal, practised_days: practised, days_to_go: toGo, reached: toGo === 0, reachable };
}

test("a week without practice yet invites the player", () => {
  assert.equal(weekText(week(3, 0)), "A new week. Any day is a good day to start: your goal is 3 days.");
});

test("a week under way says how many days are left to the goal", () => {
  assert.equal(weekText(week(3, 1)), "1 of 3 days this week. 2 days to go.");
  assert.equal(weekText(week(3, 2)), "2 of 3 days this week. 1 day to go.");
});

test("a reached goal is celebrated, and more days are counted too", () => {
  assert.equal(weekText(week(3, 3)), "You reached your weekly goal: 3 of 3 days!");
  assert.equal(weekText(week(2, 4)), "You reached your weekly goal of 2 days, and practised on 4!");
});

test("a goal that no longer fits in the week is never blamed on the player", () => {
  const some = weekText(week(3, 1, { reachable: false }));
  const none = weekText(week(5, 0, { reachable: false }));

  assert.equal(some, "1 of 3 days this week. Every day counts, and a new week starts on Monday.");
  assert.equal(none, "Your goal is 5 days a week. Any day still counts, and a new week starts on Monday.");
  for (const text of [some, none]) assert.doesNotMatch(text, /miss|fail|lost|too late|sorry|only/i);
});

test("every day has its state in words", () => {
  const days = Array.from({ length: 7 }, (_, index) => ({ practised: index === 0, is_today: index === 2 }));

  assert.deepEqual(dayLabels(days), [
    "Monday: practised",
    "Tuesday: no practice",
    "Wednesday, today: not yet",
    "Thursday: still to come",
    "Friday: still to come",
    "Saturday: still to come",
    "Sunday: still to come",
  ]);
  days[2].practised = true;
  assert.equal(dayLabels(days)[2], "Wednesday, today: practised");
});
