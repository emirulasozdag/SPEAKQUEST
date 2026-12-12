// The day the dismissed reminder is remembered for (#131).

import assert from "node:assert/strict";
import { test } from "node:test";

import { localDay } from "../js/components/reminder.js";

const day = (iso, timeZone) => localDay(new Date(iso), timeZone);

test("the day changes at midnight in the player's time zone, not in UTC", () => {
  assert.equal(day("2026-12-07T20:59:00Z", "Europe/Istanbul"), "2026-12-07");
  assert.equal(day("2026-12-07T21:00:00Z", "Europe/Istanbul"), "2026-12-08");
  assert.equal(day("2026-12-07T21:00:00Z", "UTC"), "2026-12-07");
});

test("daylight saving time moves the boundary", () => {
  assert.equal(day("2026-03-28T23:30:00Z", "Europe/London"), "2026-03-28");
  assert.equal(day("2026-03-29T23:30:00Z", "Europe/London"), "2026-03-30");
});

test("without a time zone the computer's own day is used", () => {
  const now = new Date(2026, 0, 5, 0, 30);
  assert.equal(localDay(now), "2026-01-05");
});
