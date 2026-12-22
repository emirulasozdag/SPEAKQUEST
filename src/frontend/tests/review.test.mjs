// The words of the review deck (#121): counts, when a card comes back and what an empty deck says.

import assert from "node:assert/strict";
import { test } from "node:test";

import { cardsTodayText, comesBackText, deckTotalsText, doneText, localDay } from "../js/components/review.js";

const EMPTY = { cards: [], answered_today: 0, cards_per_day: 10, later: 0, over_limit: 0, learned: 0, next_due_on: null };

test("the count of today's cards", () => {
  assert.equal(cardsTodayText(0), "No cards today");
  assert.equal(cardsTodayText(1), "1 card today");
  assert.equal(cardsTodayText(4), "4 cards today");
});

test("when a card comes back, said from the player's own day", () => {
  assert.equal(comesBackText("2026-12-22", "2026-12-21"), "It comes back tomorrow.");
  assert.match(comesBackText("2026-12-22", "2026-12-21", true), /Get it right again/);
  assert.equal(comesBackText("2026-12-24", "2026-12-21"), "It comes back in 3 days.");
  // Across the end of a month and a year
  assert.equal(comesBackText("2027-01-04", "2026-12-21"), "It comes back in 14 days.");
  assert.equal(comesBackText(null, "2026-12-21"), "You have learned this one: it leaves your deck.");
});

test("the player's day is the browser's local date", () => {
  assert.equal(localDay(new Date(2026, 0, 5, 23, 30)), "2026-01-05");
  assert.equal(localDay(new Date(2026, 11, 31, 0, 1)), "2026-12-31");
});

test("an empty deck says why it is empty", () => {
  assert.match(doneText(EMPTY), /^No cards yet/);
  assert.match(doneText({ ...EMPTY, later: 2 }), /^Nothing to review today/);
  // Every card learned and none waiting: nothing comes back (GPT review, round 1)
  assert.match(doneText({ ...EMPTY, learned: 5 }), /^You have learned every card/);
  assert.match(doneText({ ...EMPTY, learned: 5, later: 1 }), /^Nothing to review today/);
  assert.match(doneText({ ...EMPTY, answered_today: 3 }), /every card for today/);
  assert.match(doneText({ ...EMPTY, answered_today: 10, over_limit: 4 }), /^That's 10 cards for today, the daily limit/);
});

test("the totals under the deck", () => {
  assert.equal(deckTotalsText(EMPTY), "");
  assert.equal(deckTotalsText({ ...EMPTY, learned: 1, later: 2, over_limit: 3 }), "1 learned · 5 waiting for a later day");
});
