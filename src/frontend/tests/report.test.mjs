// Unit tests for the learning report helpers (#98). Run with: node --test src/frontend/tests/

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  EMPTY_TEXT,
  completedQuests,
  formatReportDate,
  hasAnyData,
  latestMistakes,
  questsSummary,
  skillRow,
} from "../js/components/report.js";

test("the report date uses the day/month/year order", () => {
  assert.equal(formatReportDate(new Date(2026, 10, 5)), "05/11/2026");
});

test("the quest summary uses the singular for one quest", () => {
  assert.equal(questsSummary(1, 1), "1 of 1 quest completed");
  assert.equal(questsSummary(0, 12), "0 of 12 quests completed");
});

test("only completed quests are listed", () => {
  const quests = [
    { title: "A", status: "completed" },
    { title: "B", status: "active" },
    { title: "C", status: "locked" },
  ];
  assert.deepEqual(completedQuests(quests).map((quest) => quest.title), ["A"]);
  assert.deepEqual(completedQuests([]), []);
});

test("a practised skill shows the engine's score and status", () => {
  const row = skillRow({ category: "past_simple", opportunities: 4, score: 62, status: "developing" });
  assert.deepEqual(row, { name: "Past Simple", score: "62 / 100", status: "Getting there" });
});

test("a skill that was never practised has no score", () => {
  const row = skillRow({ category: "prepositions", opportunities: 0, score: 0, status: "not_practised" });
  assert.equal(row.score, "–");
  assert.equal(row.status, "Not practised yet");
});

test("the latest mistakes are limited and named by category", () => {
  const errors = Array.from({ length: 8 }, (_, index) => ({
    original: `wrong ${index}`,
    corrected: `right ${index}`,
    category: "vocabulary_usage",
  }));
  const shown = latestMistakes(errors);
  assert.equal(shown.length, 5);
  assert.deepEqual(shown[0], { original: "wrong 0", corrected: "right 0", category: "Vocabulary Usage" });
  assert.equal(latestMistakes(errors, 2).length, 2);
  assert.deepEqual(latestMistakes([]), []);
});

test("a new player has no data and every section has an empty text", () => {
  assert.equal(hasAnyData([{ opportunities: 0 }, { opportunities: 0 }]), false);
  assert.equal(hasAnyData([{ opportunities: 0 }, { opportunities: 2 }]), true);
  for (const key of ["quests", "skills", "mistakes", "focus"]) assert.ok(EMPTY_TEXT[key].length > 10);
});
