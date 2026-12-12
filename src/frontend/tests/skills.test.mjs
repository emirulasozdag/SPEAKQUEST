// Unit tests for skill names, states and score bands (#120). Run with: node --test src/frontend/tests/

import assert from "node:assert/strict";
import { test } from "node:test";

import { skillRow } from "../js/components/report.js";
import { bandRange, hasScore, skillLabel, statusText } from "../js/components/skills.js";

const tested = { category: "past_simple", opportunities: 0, score: 70, status: "not_practised", from_level_test: true };

test("a skill has one name on every page", () => {
  assert.equal(skillLabel("present_simple"), "Present Simple");
});

test("a skill has a score once it was practised or tested", () => {
  assert.equal(hasScore({ opportunities: 0, from_level_test: false }), false);
  assert.equal(hasScore({ opportunities: 1, from_level_test: false }), true);
  assert.equal(hasScore(tested), true);
});

test("a tested skill says where its score comes from until it is practised", () => {
  assert.equal(statusText(tested), "Starting score from your level test");
  assert.equal(statusText({ ...tested, opportunities: 2, status: "developing" }), "Getting there");
  assert.equal(statusText({ ...tested, from_level_test: false }), "Not practised yet");
  assert.equal(skillRow(tested).score, "70 / 100");
});

test("a band is written as a range", () => {
  assert.equal(bandRange({ lowest: 50, highest: 74 }), "50–74");
});
