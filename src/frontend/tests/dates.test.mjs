// The one way dates are written for the player (journal and mistake list).

import assert from "node:assert/strict";
import { test } from "node:test";

import { formatDate } from "../js/components/dates.js";

test("a date is written as day, short month and year", () => {
  // Noon UTC: the same calendar day in every time zone
  assert.equal(formatDate("2026-12-21T12:00:00Z"), "21 Dec 2026");
  assert.equal(formatDate("2026-01-05T12:00:00+00:00"), "5 Jan 2026");
});
