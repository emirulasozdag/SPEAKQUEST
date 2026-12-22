// The words, numbers and chart of the practice history (#186). Pure functions over GET
// /exercises/options, /exercises/rounds and /exercises/progress, tested in
// tests/practice-history.test.mjs. Exercise results stay here: they are never mixed with the skill
// scores of the Progress page, which come from conversations.

import { SKILLS, skillLabel } from "./skills.js";

export const HISTORY_PAGE = "/pages/practice-history.html";
// Rounds loaded at once; "Load more" fetches the next ones
export const HISTORY_PAGE_SIZE = 10;

/** The page of one finished round. */
export function historyUrl(roundId) {
  return `${HISTORY_PAGE}?round=${roundId}`;
}

const questions = (count) => (count === 1 ? "1 question" : `${count} questions`);

// ---------- A finished round ----------

/** "Past Simple · A2" */
export function roundTitle({ category, level }) {
  return `${skillLabel(category)} · ${level}`;
}

/** "7 of 10 right", and how far the player came when they ended the round early. */
export function roundScore({ total, answered, correct }) {
  if (!answered) return "Ended before the first answer";
  const score = `${correct} of ${answered} right`;
  return answered < total ? `${score} · ended after ${answered} of ${questions(total)}` : score;
}

/**
 * What a list of links needs besides the visible name: several rounds of one day can have the same
 * skill, level and score, but never the same number. `newer`: how many rounds stand above it.
 */
export function roundNumber({ total }, newer) {
  return `round ${total - newer}`;
}

/** The share of right answers, in whole percent. */
export function percentRight({ answered, correct }) {
  return Math.round((100 * correct) / answered);
}

/** Why a round shows fewer questions than it had; empty when all are there. */
export function leftOutText(count) {
  if (!count) return "";
  return count === 1
    ? "One question of this round has changed since you played it, so it is not shown."
    : `${count} questions of this round have changed since you played it, so they are not shown.`;
}

/** What stands above one question of an old round. */
export function outcomeText({ result }) {
  if (!result) return "Not answered";
  return result.correct ? "Right" : "Not right";
}

// ---------- Mistakes to practise ----------

/** Where the player's last answer was wrong, most mistakes first: [{ category, level, count }]. */
export function mistakeSets(options) {
  return options.skills
    .flatMap(({ category, levels }) => levels.map(({ level, tried, known }) => ({ category, level, count: tried - known })))
    .filter((set) => set.count > 0)
    .sort((one, other) => other.count - one.count);
}

/** "Past Simple · A2: 3 questions" */
export function mistakeSetText(set) {
  return `${roundTitle(set)}: ${questions(set.count)}`;
}

/** Whether the player has answered anything at all. */
export function hasTried(options) {
  return options.skills.some(({ levels }) => levels.some(({ tried }) => tried > 0));
}

// ---------- The chart ----------

/** The skill whose chart is shown first: the one practised last; null when there is none. */
export function firstChartSkill(progress) {
  const last = ({ rounds }) => rounds.at(-1)?.id ?? 0;
  const skill = progress.skills.reduce((best, next) => (last(next) > last(best) ? next : best), progress.skills[0]);
  return skill && last(skill) ? skill.category : null;
}

/** The number of a skill's line colour, the same as on the Progress page. */
export function seriesNumber(category) {
  return SKILLS.findIndex((skill) => skill.id === category) + 1;
}

const PAD = { top: 28, right: 20, bottom: 32, left: 48 };
// Level names closer than this would run into each other
const LEVEL_ROOM = 26;

/**
 * Where everything in the chart goes, for a drawing `width` wide: one point per round, all the same
 * way apart, and the level above the first round played at it.
 */
export function chartShape(rounds, width, height) {
  const plot = { left: PAD.left, right: width - PAD.right, top: PAD.top, bottom: height - PAD.bottom };
  const step = rounds.length > 1 ? (plot.right - plot.left) / (rounds.length - 1) : 0;
  const y = (percent) => plot.bottom - ((plot.bottom - plot.top) * percent) / 100;
  // One round alone stands in the middle
  const points = rounds.map((round, index) => ({
    round,
    x: rounds.length > 1 ? plot.left + index * step : (plot.left + plot.right) / 2,
    y: y(percentRight(round)),
  }));
  let lastLabel = -Infinity;
  const levels = points
    .filter((point, index) => index === 0 || point.round.level !== rounds[index - 1].level)
    .map(({ x, round }) => {
      const named = x - lastLabel >= LEVEL_ROOM;
      if (named) lastLabel = x;
      return { x, level: round.level, named };
    });
  return { plot, points, levels, lines: [0, 50, 100].map((percent) => ({ percent, y: y(percent) })) };
}

/** The place in `points` of the one nearest to `x`. */
export function nearestPoint(points, x) {
  return points.reduce((best, point, index) => (Math.abs(point.x - x) < Math.abs(points[best].x - x) ? index : best), 0);
}

// ---------- What the server sent ----------
// As in practice.js: an answer that is something else must not be shown as an empty history.

const isText = (...values) => values.every((value) => typeof value === "string");
const isCount = (...values) => values.every((value) => Number.isInteger(value) && value >= 0);

function isFinishedRound(round) {
  const { id, category, level, total, answered, correct, finished_at: finishedAt } = round ?? {};
  return isCount(id, total, answered, correct) && isText(category, level, finishedAt);
}

/** The numbers of an old round as it was played (RoundOut.played). */
export function isPlayed(round) {
  const { total, answered, correct } = round.played ?? {};
  return isCount(total, answered, correct);
}

export function isHistory(data) {
  return isCount(data?.total, data?.older) && Array.isArray(data.rounds) && data.rounds.every(isFinishedRound);
}

export function isProgress(data) {
  const isSkill = (skill) => isText(skill?.category) && Array.isArray(skill.rounds) && skill.rounds.every((round) => isFinishedRound(round) && round.answered > 0);
  return isCount(data?.rounds_shown) && Array.isArray(data.skills) && data.skills.length > 0 && data.skills.every(isSkill);
}
