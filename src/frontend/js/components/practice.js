// The words and small rules of the Practice page (#177). Pure functions over GET /exercises/options
// and the rounds, tested without a browser (tests/practice.test.mjs). The server chooses the
// exercises and checks the answers (engines/exercises.py); nothing here decides what is right.

import { SKILLS } from "./skills.js";

export const PRACTICE_PAGE = "/pages/practice.html";

// Where the missing words go in a sentence; the same mark as GAP in engines/exercises.py
const GAP = "___";
// Between the answers to a matching question; the same as PAIR_MARK in engines/exercises.py
const PAIR_MARK = " / ";
// How many a matching question has; the same as in content/exercise_bank.py
const [MIN_PAIRS, MAX_PAIRS] = [4, 5];
// What to do with a matching question, by what its pairs are (#185)
const MATCH_INSTRUCTIONS = {
  meaning: "Match each word or phrase with its meaning.",
  reply: "Match each line with the right reply.",
  halves: "Match the two halves of each sentence.",
};

/** The practice page with one skill chosen. */
export function practiceUrl(category) {
  return `${PRACTICE_PAGE}?${new URLSearchParams({ category })}`;
}

/** The finished round to show again, from "?round=12"; null without a usable number. */
export function roundIdFrom(search) {
  const value = new URLSearchParams(search).get("round") ?? "";
  return /^[1-9]\d{0,8}$/.test(value) ? Number(value) : null;
}

// ---------- Choosing a skill and a level ----------

/** Every skill of the game in its usual order, with the levels it can be practised at, or null. */
export function skillChoices(options) {
  const levels = new Map(options.skills.map((skill) => [skill.category, skill.levels]));
  return SKILLS.map((skill) => ({ ...skill, levels: levels.get(skill.id) ?? null }));
}

/**
 * The skill chosen when the page opens: the one asked for in the address when it has exercises, or
 * the suggested one. `missing` is the skill that was asked for and has none yet.
 */
export function firstChoice(options, search = "") {
  const asked = skillChoices(options).find((skill) => skill.id === new URLSearchParams(search).get("category"));
  const category = asked?.levels ? asked.id : options.suggested_category;
  return { category, level: options.suggested_level, missing: asked && !asked.levels ? asked.id : null };
}

/** How far the player is with a level: "12 of 30 tried · 9 right last time". */
export function levelText({ total, tried, known }) {
  return tried ? `${tried} of ${total} tried · ${known} right last time` : `${total} questions, all new`;
}

// ---------- A round ----------

/** The next exercise without an answer after the one shown, then from the start; null when none is left. */
export function nextExercise(round, shownId = null) {
  const start = round.exercises.findIndex((exercise) => exercise.id === shownId) + 1;
  const inOrder = [...round.exercises.slice(start), ...round.exercises.slice(0, start)];
  return inOrder.find((exercise) => !exercise.result) ?? null;
}

/** "Question 3 of 10" */
export function stepText(round, exerciseId) {
  return `Question ${round.exercises.findIndex((exercise) => exercise.id === exerciseId) + 1} of ${round.total}`;
}

/** "2 of 3 right so far"; empty before the first answer. */
export function soFarText(round) {
  return round.answered ? `${round.correct} of ${round.answered} right so far` : "";
}

/** What to do, by the kind of exercise. */
export function instruction(exercise) {
  if (exercise.type === "choice") return "Choose the words that fit the gap.";
  if (exercise.type === "gap") return "Write the words that fit the gap.";
  if (exercise.type === "order") return "Put the words in order.";
  if (exercise.type === "match") return MATCH_INSTRUCTIONS[exercise.kind];
  // "She studys" would be put right by "learns" as well, but the question is about "studies"
  return "Write the marked words correctly. Change only what is wrong.";
}

/**
 * The sentence in pieces: plain text, the "gap", or the "mistake". The server says where the
 * mistake is, by the same rule it checks the answer with.
 */
export function sentenceParts(exercise) {
  const { sentence, mark_start: start, mark_end: end } = exercise;
  let parts;
  if (exercise.type === "fix") {
    parts = [
      { kind: "text", text: sentence.slice(0, start) },
      { kind: "mistake", text: sentence.slice(start, end) },
      { kind: "text", text: sentence.slice(end) },
    ];
  } else {
    const at = sentence.indexOf(GAP);
    parts = [
      { kind: "text", text: sentence.slice(0, at) },
      { kind: "gap", text: "" },
      { kind: "text", text: sentence.slice(at + GAP.length) },
    ];
  }
  return parts.filter((part) => part.kind === "gap" || part.text);
}

/** What the page says when the answer is still empty or not complete; null when it can be sent. */
export function missingText(exercise, answer) {
  if (exercise.type === "order") {
    const left = exercise.words.length - answer.length;
    if (!left) return null;
    return left === 1 ? "Use every word: 1 is left." : `Use every word: ${left} are left.`;
  }
  if (exercise.type === "match") {
    const left = answer.filter((place) => place === null).length;
    if (!left) return null;
    return left === 1 ? "Match every line: 1 is left." : `Match every line: ${left} are left.`;
  }
  if (answer) return null;
  return exercise.type === "choice" ? "Choose an answer first." : "Write your answer first.";
}

// ---------- Putting words in order ----------
// The player's sentence is a list of places in `exercise.words`: a word can be there twice.

/** The answer as the server gets it. */
export function orderAnswer(words, placed) {
  return placed.map((place) => words[place]).join(" ");
}

/** The word to go to after one was used: the next one still free, then the first one; null when all are used. */
export function nextFreeWord(words, placed, used) {
  const free = words.map((_, place) => place).filter((place) => !placed.includes(place));
  return free.find((place) => place > used) ?? free[0] ?? null;
}

/** The places kept in a draft ("3 0 1"); an empty list when they do not fit the words. */
export function placesFrom(text, count) {
  const places = /^\d+( \d+)*$/.test(text) ? text.split(" ").map(Number) : [];
  const fit = places.every((place) => place < count);
  return fit && new Set(places).size === places.length ? places : [];
}

// ---------- Matching (#185) ----------
// The player's pairs are a list with one entry per line: the place of its partner in
// `exercise.partners`, or null while it has none.

/** The answer as the server gets it: the partners in the order of the lines. */
export function matchAnswer(partners, matched) {
  return matched.map((place) => partners[place]).join(PAIR_MARK);
}

/** The line to fill after this one: the next one without a partner, then the first one; null when none is left. */
export function nextOpenLine(matched, after = -1) {
  const open = matched.map((_, line) => line).filter((line) => matched[line] === null);
  return open.find((line) => line > after) ?? open[0] ?? null;
}

/** The pairs as a draft keeps them ("3 - 0 1"); empty while there is none. */
export function matchedText(matched) {
  return matched.every((place) => place === null) ? "" : matched.map((place) => place ?? "-").join(" ");
}

/** The pairs kept in a draft; no pairs when they do not fit the question. */
export function matchedFrom(text, count) {
  const matched = /^(-|\d+)( (-|\d+))*$/.test(text) ? text.split(" ").map((place) => (place === "-" ? null : Number(place))) : [];
  const places = matched.filter((place) => place !== null);
  const fit = matched.length === count && places.every((place) => place < count);
  return fit && new Set(places).size === places.length ? matched : Array(count).fill(null);
}

// ---------- Results ----------

/** "3 of 5 pairs are right." */
export function pairsText({ pairs }) {
  return `${pairs.filter((pair) => pair.correct).length} of ${pairs.length} pairs are right.`;
}

/**
 * The lines under the verdict: the whole sentence. A second right order is called that, so it never
 * looks like a correction; a wrong order already stands next to the right one.
 */
export function sentenceNotes(exercise) {
  // `player_sentence`: the words as the player ordered them, with the commas the exercise gives that order
  const { correct, player_sentence: own, right_sentence: sentence } = exercise.result;
  // The pairs stand there already, each with its right partner
  if (exercise.type === "match") return [];
  if (exercise.type !== "order") return [`The whole sentence: ${sentence}`];
  if (!correct) return [];
  return own === sentence ? [`Your sentence: ${sentence}`] : [`Your sentence: ${own}`, `This order is right too: ${sentence}`];
}

/** What a screen reader says when the result is there. */
export function resultNews(result) {
  if (result.correct) return "Right!";
  return `Not quite. ${result.pairs?.length ? pairsText(result) : `The right answer is: ${result.right_answer}`}`;
}

/** The exercises of a round the player got wrong. */
export function mistakesOf(round) {
  return round.exercises.filter((exercise) => exercise.result && !exercise.result.correct);
}

/** The heading and the sentence of a finished round. */
export function summaryTexts(round) {
  const left = round.total - round.answered;
  if (!round.total) {
    return { score: "Nothing to show", text: "The questions of this round have changed since you played it. Start another round to go on." };
  }
  if (!round.answered) {
    return { score: "No answers yet", text: "You ended this round before the first answer. Its questions come back in your next rounds." };
  }
  const wrong = round.answered - round.correct;
  const parts = [];
  if (left) parts.push(`You ended this round after ${round.answered} of ${round.total} questions.`);
  if (!wrong) parts.push(left ? "Every answer was right." : "Every answer was right. Well done!");
  else parts.push("Read the corrections below. You will see these questions again; new ones are chosen first.");
  return { score: `${round.correct} of ${round.answered} right`, text: parts.join(" ") };
}

// ---------- What the server sent ----------
// A proxy can answer "200" with half an answer or something else. Nothing on the page changes and no
// unsent answer is forgotten before these have looked at it.

const isText = (...values) => values.every((value) => typeof value === "string");
const isTexts = (value) => Array.isArray(value) && value.length > 0 && isText(...value);
const isCount = (...values) => values.every((value) => Number.isInteger(value) && value >= 0);
const isId = (value) => Number.isInteger(value) && value > 0;

function isResult({ result, type, items }) {
  const { correct, answer, right_answer: right, right_sentence: sentence, player_sentence: own } = result;
  return (
    typeof correct === "boolean" &&
    isText(answer, right, sentence, result.explanation, result.explanation_language) &&
    (type !== "order" || !correct || isText(own)) &&
    (type !== "match" || arePairsOf(items, result.pairs))
  );
}

// One pair for every line of the question, in the same order
function arePairsOf(items, pairs) {
  return Array.isArray(pairs) && pairs.length === items.length && pairs.every((pair, line) => isPair(pair) && pair.item === items[line]);
}

function isPair(pair) {
  // `chosen` is null when the answer gave the line none of the partners
  return isText(pair?.item, pair?.partner) && typeof pair.correct === "boolean" && (pair.chosen === null || isText(pair.chosen));
}

// What each kind of question cannot be shown without
const HAS_QUESTION = {
  choice: ({ sentence, options }) => isText(sentence) && isTexts(options),
  gap: ({ sentence }) => isText(sentence),
  order: ({ words }) => isTexts(words),
  fix: ({ sentence, mistake, mark_start: start, mark_end: end }) => isText(sentence, mistake) && isCount(start, end),
  match: ({ kind, items, partners }) =>
    Object.hasOwn(MATCH_INSTRUCTIONS, kind) &&
    isTexts(items) &&
    isTexts(partners) &&
    items.length === partners.length &&
    items.length >= MIN_PAIRS &&
    items.length <= MAX_PAIRS,
};

function isExercise(data) {
  const { id, type, result } = data ?? {};
  return isText(id) && Boolean(HAS_QUESTION[type]?.(data)) && (result === null || (typeof result === "object" && isResult(data)));
}

/** Whether this is a round, and the one that was asked for. */
export function isRound(data, id = null) {
  if (!isId(data?.id) || (id !== null && data.id !== id)) return false;
  if (!isText(data.category, data.level) || !isCount(data.total, data.answered, data.correct)) return false;
  if (!Array.isArray(data.exercises) || !data.exercises.every(isExercise)) return false;
  // A finished round can be empty: its questions were changed later, and are not shown any more
  if (data.status === "finished") return true;
  return data.status === "active" && data.exercises.some((exercise) => !exercise.result);
}

export function isOptions(data) {
  const { skills, open_round_id: open, suggested_category: category, suggested_level: level } = data ?? {};
  const isLevel = (item) => isText(item?.level) && isCount(item.total, item.tried, item.known);
  const isSkill = (skill) => isText(skill?.category) && Array.isArray(skill.levels) && skill.levels.length > 0 && skill.levels.every(isLevel);
  return Array.isArray(skills) && skills.length > 0 && skills.every(isSkill) && isText(category, level) && (open === null || isId(open));
}

// ---------- Unsent answers ----------

// The names the unsent answers are kept under in this browser (components/draft.js)
export const DRAFT_GROUP = "exercise.";

/** The drafts of one round. */
export function roundDrafts(roundId) {
  return `${DRAFT_GROUP}${roundId}.`;
}

export function draftName(roundId, exerciseId) {
  return `${roundDrafts(roundId)}${exerciseId}`;
}

/** Of these drafts, the ones a round will never need: its question is answered, gone, or the round is over. */
export function usedUpDrafts(names, round) {
  const open = round.status === "active" ? round.exercises.filter((exercise) => !exercise.result) : [];
  const needed = new Set(open.map((exercise) => draftName(round.id, exercise.id)));
  return names.filter((name) => name.startsWith(roundDrafts(round.id)) && !needed.has(name));
}

/** Of the drafts there were before the server was asked, those of rounds that are not open any more. */
export function oldRoundDrafts(names, openRoundId) {
  return names.filter((name) => openRoundId === null || !name.startsWith(roundDrafts(openRoundId)));
}
