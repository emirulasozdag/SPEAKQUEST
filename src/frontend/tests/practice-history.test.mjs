import assert from "node:assert/strict";
import { test } from "node:test";

import {
  chartShape,
  firstChartSkill,
  hasTried,
  historyUrl,
  isHistory,
  isPlayed,
  isProgress,
  leftOutText,
  mistakeSetText,
  mistakeSets,
  nearestPoint,
  outcomeText,
  percentRight,
  roundNumber,
  roundScore,
  roundTitle,
  seriesNumber,
} from "../js/components/practice-history.js";

const round = (changes = {}) => ({
  id: 7,
  category: "past_simple",
  level: "A2",
  total: 10,
  answered: 10,
  correct: 7,
  finished_at: "2026-12-22T20:00:00Z",
  ...changes,
});
const level = (name, tried, known) => ({ level: name, total: 30, tried, known });
const options = (...skills) => ({ skills: skills.map(([category, ...levels]) => ({ category, levels })) });
const progress = (...skills) => ({ rounds_shown: 20, skills: skills.map(([category, ...rounds]) => ({ category, rounds })) });

test("a round is named by its skill and level and has an address", () => {
  assert.equal(roundTitle(round()), "Past Simple · A2");
  assert.equal(historyUrl(7), "/pages/practice-history.html?round=7");
});

test("the score says how far the player came", () => {
  assert.equal(roundScore(round()), "7 of 10 right");
  assert.equal(roundScore(round({ answered: 4, correct: 3 })), "3 of 4 right · ended after 4 of 10 questions");
  assert.equal(roundScore(round({ answered: 0, correct: 0 })), "Ended before the first answer");
  assert.equal(percentRight(round({ answered: 3, correct: 2 })), 67);
});

test("questions that changed since are explained", () => {
  assert.equal(leftOutText(0), "");
  assert.match(leftOutText(1), /^One question .* it is not shown\.$/);
  assert.match(leftOutText(3), /^3 questions .* they are not shown\.$/);
});

test("each question says how it went in words", () => {
  assert.equal(outcomeText({ result: { correct: true } }), "Right");
  assert.equal(outcomeText({ result: { correct: false } }), "Not right");
  assert.equal(outcomeText({ result: null }), "Not answered");
});

test("the mistakes are where the last answer was wrong, most first", () => {
  const sets = mistakeSets(
    options(["present_simple", level("A1", 10, 10), level("A2", 0, 0)], ["past_simple", level("A1", 10, 9), level("A2", 20, 16)]),
  );
  assert.deepEqual(sets, [
    { category: "past_simple", level: "A2", count: 4 },
    { category: "past_simple", level: "A1", count: 1 },
  ]);
  assert.deepEqual(sets.map(mistakeSetText), ["Past Simple · A2: 4 questions", "Past Simple · A1: 1 question"]);
});

test("a player who answered nothing has not tried anything", () => {
  assert.equal(hasTried(options(["past_simple", level("A1", 0, 0)])), false);
  assert.equal(hasTried(options(["past_simple", level("A1", 0, 0), level("A2", 1, 1)])), true);
});

test("the chart opens with the skill practised last", () => {
  const rounds = [["present_simple", round({ id: 3 })], ["past_simple", round({ id: 2 }), round({ id: 9 })], ["prepositions"]];
  assert.equal(firstChartSkill(progress(...rounds)), "past_simple");
  assert.equal(firstChartSkill(progress(["present_simple"], ["past_simple"])), null);
});

test("a skill keeps the colour it has on the Progress page", () => {
  assert.deepEqual(["present_simple", "past_simple", "question_formation"].map(seriesNumber).sort(), [1, 2, 3]);
});

test("the points stand the same way apart and as high as their share", () => {
  const rounds = [round({ correct: 0 }), round({ correct: 5 }), round({ correct: 10 })];
  const { plot, points, lines } = chartShape(rounds, 400, 220);
  assert.equal(points[0].x, plot.left);
  assert.equal(points[2].x, plot.right);
  assert.equal(points[1].x - points[0].x, points[2].x - points[1].x);
  assert.deepEqual(points.map(({ y }) => y), [plot.bottom, (plot.top + plot.bottom) / 2, plot.top]);
  assert.deepEqual(lines.map(({ percent }) => percent), [0, 50, 100]);
});

test("one round alone stands in the middle", () => {
  const { plot, points } = chartShape([round()], 400, 220);
  assert.equal(points.length, 1);
  assert.equal(points[0].x, (plot.left + plot.right) / 2);
});

test("a level is marked where it changes, and named where there is room", () => {
  const levels = ["A1", "A1", "A2", "B1"].map((name) => round({ level: name }));
  const wide = chartShape(levels, 700, 220).levels;
  assert.deepEqual(wide.map((mark) => [mark.level, mark.named]), [["A1", true], ["A2", true], ["B1", true]]);
  const many = Array.from({ length: 20 }, (_, index) => round({ level: index % 2 ? "A1" : "B1" }));
  const narrow = chartShape(many, 300, 220).levels;
  assert.equal(narrow.length, 20);
  const named = narrow.filter((mark) => mark.named);
  assert.ok(named.length > 1 && named.length < 20);
  assert.ok(named.every((mark, index) => index === 0 || mark.x - named[index - 1].x >= 26));
});

test("the nearest round is found from either side", () => {
  const points = [{ x: 10 }, { x: 20 }, { x: 30 }];
  assert.deepEqual([-50, 14, 16, 29, 400].map((x) => nearestPoint(points, x)), [0, 0, 1, 2, 2]);
});

test("half an answer of the server is not taken for a history", () => {
  assert.ok(isHistory({ total: 0, older: 0, rounds: [] }));
  assert.ok(isHistory({ total: 1, older: 0, rounds: [round()] }));
  for (const wrong of [null, {}, [], { total: 1, older: 0 }, { total: 1, rounds: [] }, { total: "1", older: 0, rounds: [] }, { total: 1, older: 0, rounds: [round({ finished_at: null })] }, { total: 1, older: 0, rounds: [null] }]) {
    assert.equal(isHistory(wrong), false);
  }
});

test("nor for the numbers of an old round", () => {
  assert.ok(isPlayed({ played: { total: 10, answered: 1, correct: 0 } }));
  for (const wrong of [{}, { played: null }, { played: { total: 10, answered: 1 } }]) assert.equal(isPlayed(wrong), false);
});

test("no two rounds of the list have the same number, and it does not depend on the page", () => {
  assert.deepEqual([0, 1, 12].map((newer) => roundNumber({ total: 13 }, newer)), ["round 13", "round 12", "round 1"]);
});

test("nor for the points of the chart", () => {
  assert.ok(isProgress(progress(["past_simple", round()], ["prepositions"])));
  // A round without an answer has no share
  assert.equal(isProgress(progress(["past_simple", round({ answered: 0, correct: 0 })])), false);
  for (const wrong of [null, {}, { rounds_shown: 20, skills: [] }, { skills: [{ category: "past_simple", rounds: [] }] }, { rounds_shown: 20, skills: [{ category: "past_simple" }] }]) {
    assert.equal(isProgress(wrong), false);
  }
});
