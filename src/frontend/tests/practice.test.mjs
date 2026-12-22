// The Practice page (#177): choosing what to practise, moving through a round and the words of
// its results. Run: node --test src/frontend/tests/*.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";

import { safeNextPage } from "../js/components/navigation.js";
import {
  DRAFT_GROUP,
  draftName,
  firstChoice,
  instruction,
  isOptions,
  isRound,
  levelText,
  matchAnswer,
  matchedFrom,
  matchedText,
  missingText,
  mistakesOf,
  nextExercise,
  nextFreeWord,
  nextOpenLine,
  oldRoundDrafts,
  orderAnswer,
  pairsText,
  placesFrom,
  practiceUrl,
  resultNews,
  roundDrafts,
  roundIdFrom,
  sentenceNotes,
  sentenceParts,
  skillChoices,
  soFarText,
  stepText,
  summaryTexts,
  usedUpDrafts,
} from "../js/components/practice.js";

const LEVELS = ["A1", "A2", "B1", "B2"].map((level) => ({ level, total: 30, tried: 0, known: 0 }));
const OPTIONS = {
  skills: [
    { category: "prepositions", levels: LEVELS },
    { category: "present_simple", levels: LEVELS },
  ],
  suggested_category: "present_simple",
  suggested_level: "A2",
  open_round_id: null,
};

const right = {
  correct: true,
  answer: "is",
  right_answer: "is",
  right_sentence: "Mia is here.",
  player_sentence: null,
  explanation: "Mia is one person.",
  explanation_language: "en",
};
const wrong = { ...right, correct: false, answer: "are" };

function roundOf(...results) {
  const exercises = results.map((result, index) => ({
    id: `q${index + 1}`,
    type: "choice",
    sentence: "Mia ___ here.",
    options: ["is", "are"],
    result,
  }));
  const answered = results.filter(Boolean);
  return {
    id: 7,
    category: "present_simple",
    level: "A2",
    exercises,
    total: results.length,
    answered: answered.length,
    correct: answered.filter((result) => result.correct).length,
  };
}

// ---------- Addresses ----------

test("the page's address carries the skill, and the login page accepts it as the page to come back to", () => {
  assert.equal(practiceUrl("past_simple"), "/pages/practice.html?category=past_simple");
  assert.equal(safeNextPage(practiceUrl("past_simple")), "/pages/practice.html?category=past_simple");
  assert.equal(safeNextPage("/pages/practice.html?round=12"), "/pages/practice.html?round=12");
});

test("only a whole positive number is a round to open", () => {
  assert.equal(roundIdFrom("?round=12"), 12);
  for (const search of ["", "?round=", "?round=0", "?round=-3", "?round=1.5", "?round=abc", "?round=12345678901", "?category=x"]) {
    assert.equal(roundIdFrom(search), null, search);
  }
});

// ---------- Choosing ----------

test("every skill is listed in the game's order, and those without exercises have no levels", () => {
  const skills = skillChoices(OPTIONS);
  assert.deepEqual(
    skills.map((skill) => skill.id),
    ["present_simple", "past_simple", "question_formation", "prepositions", "vocabulary_usage"],
  );
  assert.deepEqual(
    skills.filter((skill) => skill.levels).map((skill) => skill.label),
    ["Present Simple", "Prepositions"],
  );
});

test("the suggested skill is chosen unless the address asks for one that has exercises", () => {
  const suggested = { category: "present_simple", level: "A2", missing: null };
  assert.deepEqual(firstChoice(OPTIONS), suggested);
  assert.deepEqual(firstChoice(OPTIONS, "?category=prepositions"), { ...suggested, category: "prepositions" });
  // Asked for, but not written yet: the page says so
  assert.deepEqual(firstChoice(OPTIONS, "?category=past_simple"), { ...suggested, missing: "past_simple" });
  assert.deepEqual(firstChoice(OPTIONS, "?category=nonsense"), suggested);
});

test("a level says how far the player is", () => {
  assert.equal(levelText({ total: 30, tried: 0, known: 0 }), "30 questions, all new");
  assert.equal(levelText({ total: 30, tried: 12, known: 9 }), "12 of 30 tried · 9 right last time");
});

// ---------- A round ----------

test("the next question is the next one without an answer, then the ones left out before it", () => {
  const round = roundOf(null, right, null, wrong);
  assert.equal(nextExercise(round).id, "q1");
  assert.equal(nextExercise(round, "q1").id, "q3");
  assert.equal(nextExercise(round, "q3").id, "q1");
  assert.equal(nextExercise(roundOf(right, wrong), "q2"), null);
});

test("the step and the score so far", () => {
  const round = roundOf(right, wrong, null);
  assert.equal(stepText(round, "q3"), "Question 3 of 3");
  assert.equal(soFarText(round), "1 of 2 right so far");
  assert.equal(soFarText(roundOf(null, null)), "");
});

test("each kind of question says what to do", () => {
  assert.match(instruction({ type: "choice" }), /Choose/);
  assert.match(instruction({ type: "gap" }), /Write the words that fit/);
  assert.match(instruction({ type: "order" }), /in order/);
  // "Keep the same verb" would be wrong for "Are you like tea?", which needs "Do"
  assert.equal(instruction({ type: "fix" }), "Write the marked words correctly. Change only what is wrong.");
});

test("the sentence is cut at the gap", () => {
  assert.deepEqual(sentenceParts({ type: "gap", sentence: "Mia ___ here." }), [
    { kind: "text", text: "Mia " },
    { kind: "gap", text: "" },
    { kind: "text", text: " here." },
  ]);
  // At the start there is no empty piece before it
  assert.equal(sentenceParts({ type: "choice", sentence: "___ she here?" })[0].kind, "gap");
});

test("the mistake is marked where the server says, not at the first letters that look like it", () => {
  const exercise = { type: "fix", sentence: "This is are right.", mark_start: 5, mark_end: 11 };
  assert.deepEqual(sentenceParts(exercise), [
    { kind: "text", text: "This " },
    { kind: "mistake", text: "is are" },
    { kind: "text", text: " right." },
  ]);
});

test("an answer that is not there yet is not sent", () => {
  assert.equal(missingText({ type: "choice" }, ""), "Choose an answer first.");
  assert.equal(missingText({ type: "gap" }, ""), "Write your answer first.");
  assert.equal(missingText({ type: "fix" }, "is"), null);
  const order = { type: "order", words: ["I", "live", "here"] };
  assert.equal(missingText(order, []), "Use every word: 3 are left.");
  assert.equal(missingText(order, [0, 2]), "Use every word: 1 is left.");
  assert.equal(missingText(order, [0, 1, 2]), null);
});

// ---------- Matching (#185) ----------

const MATCH = {
  type: "match",
  kind: "meaning",
  sentence: null,
  items: ["near", "under", "behind", "on"],
  partners: ["below", "touching the top of", "not far", "at the back of"],
};
const MATCHED = {
  ...wrong,
  pairs: [
    { item: "near", partner: "not far", chosen: "not far", correct: true },
    { item: "under", partner: "below", chosen: null, correct: false },
    { item: "behind", partner: "at the back of", chosen: "at the back of", correct: true },
    { item: "on", partner: "touching the top of", chosen: "touching the top of", correct: true },
  ],
};

test("a matching question says what its pairs are", () => {
  const texts = ["meaning", "reply", "halves"].map((kind) => instruction({ ...MATCH, kind }));
  assert.match(texts[0], /with its meaning/);
  assert.match(texts[1], /right reply/);
  assert.match(texts[2], /two halves/);
});

test("the answer has the partners in the order of the lines", () => {
  assert.equal(matchAnswer(MATCH.partners, [2, 0, 3, 1]), "not far / below / at the back of / touching the top of");
});

test("the next line is the next one without a partner, then the first one", () => {
  assert.equal(nextOpenLine([null, null, null]), 0);
  assert.equal(nextOpenLine([null, 2, null], 1), 2);
  assert.equal(nextOpenLine([null, 2, 0], 1), 0);
  assert.equal(nextOpenLine([1, 2, 0], 1), null);
});

test("a matching question is sent when every line has a partner", () => {
  assert.equal(missingText(MATCH, [null, null]), "Match every line: 2 are left.");
  assert.equal(missingText(MATCH, [0, null]), "Match every line: 1 is left.");
  // 0 is a partner, too
  assert.equal(missingText(MATCH, [1, 0]), null);
});

test("the pairs in a draft come back only when they fit the question", () => {
  for (const matched of [[null, 0, 3, null], [2, 0, 3, 1], [null, null, null, 0]]) {
    assert.deepEqual(matchedFrom(matchedText(matched), 4), matched);
  }
  // Nothing chosen is nothing to keep
  assert.equal(matchedText([null, null]), "");
  for (const text of ["", "0 1", "0 0 1 2", "4 - - -", "0 1 2 3 -", "a - - -", "0  1 2", "-1 - - -", "0 1 2 3.5"]) {
    assert.deepEqual(matchedFrom(text, 4), [null, null, null, null], text);
  }
});

test("a wrong match says how many pairs are right", () => {
  assert.equal(pairsText(MATCHED), "3 of 4 pairs are right.");
  assert.equal(resultNews(MATCHED), "Not quite. 3 of 4 pairs are right.");
  assert.deepEqual(sentenceNotes({ ...MATCH, result: MATCHED }), []);
});

// ---------- Words in order ----------

test("a word that is there twice is used twice", () => {
  const words = ["he", "the", "less", "the"];
  assert.equal(orderAnswer(words, [1, 2, 3, 0]), "the less the he");
});

test("after a word is used the keyboard goes to the next free one, then back to the first", () => {
  const words = ["a", "b", "c", "d"];
  assert.equal(nextFreeWord(words, [1], 1), 2);
  assert.equal(nextFreeWord(words, [1, 2], 1), 3);
  assert.equal(nextFreeWord(words, [3], 3), 0);
  // The first word is number 0, which is still a word
  assert.equal(nextFreeWord(words, [1, 2, 3], 3), 0);
  assert.equal(nextFreeWord(words, [0, 1, 2, 3], 3), null);
});

test("a draft of words in order comes back only when it fits the words", () => {
  assert.deepEqual(placesFrom("3 0 1", 4), [3, 0, 1]);
  assert.deepEqual(placesFrom("", 4), []);
  for (const bad of ["4", "-1", "0 0", "1.5", "a", "3  1", " 2", "2 "]) assert.deepEqual(placesFrom(bad, 4), [], bad);
});

test("each unsent answer has its own name", () => {
  assert.equal(draftName(7, "abc"), "exercise.7.abc");
  assert.ok(draftName(7, "abc").startsWith(roundDrafts(7)));
  assert.ok(roundDrafts(7).startsWith(DRAFT_GROUP));
  // Clearing round 7 must not touch round 77
  assert.ok(!draftName(77, "abc").startsWith(roundDrafts(7)));
});

// ---------- Results ----------

test("the whole sentence stands under a result", () => {
  assert.deepEqual(sentenceNotes({ type: "choice", result: right }), ["The whole sentence: Mia is here."]);
});

test("a sentence put in order is shown again, and a second right order is not shown as a correction", () => {
  const model = "Do you know what time it is?";
  const notes = (correct, own) =>
    sentenceNotes({ type: "order", result: { correct, player_sentence: own, right_sentence: model } });
  // With its comma, which only the server knows
  assert.deepEqual(notes(true, "What time is it, do you know?"), [
    "Your sentence: What time is it, do you know?",
    `This order is right too: ${model}`,
  ]);
  assert.deepEqual(notes(true, model), [`Your sentence: ${model}`]);
  // The correction above already shows both
  assert.deepEqual(notes(false, null), []);
});

test("the end of a round names the score and only the mistakes", () => {
  const round = roundOf(right, wrong, right);
  assert.equal(summaryTexts(round).score, "2 of 3 right");
  assert.match(summaryTexts(round).text, /^Read the corrections below/);
  assert.deepEqual(mistakesOf(round).map((exercise) => exercise.id), ["q2"]);
  assert.equal(summaryTexts(roundOf(right, right)).text, "Every answer was right. Well done!");
});

test("a round ended early counts only the answers it has", () => {
  const some = summaryTexts(roundOf(right, wrong, null, null));
  assert.equal(some.score, "1 of 2 right");
  assert.match(some.text, /^You ended this round after 2 of 4 questions\. Read the corrections/);
  assert.equal(summaryTexts(roundOf(right, null)).text, "You ended this round after 1 of 2 questions. Every answer was right.");
  assert.equal(summaryTexts(roundOf(null, null)).score, "No answers yet");
  assert.deepEqual(mistakesOf(roundOf(null, right)), []);
});

test("a screen reader hears the verdict, and the right answer after a mistake", () => {
  assert.equal(resultNews(right), "Right!");
  assert.equal(resultNews(wrong), "Not quite. The right answer is: is");
});

// ---------- What the server sent, and unsent answers ----------

const open = () => ({ ...roundOf(right, null), status: "active" });

test("a round is taken as the server sends it", () => {
  const { exercises } = open();
  const sentence = "Mia is here.";
  const kinds = [
    { ...exercises[1], type: "gap", options: [], hint: null },
    { ...exercises[1], type: "order", sentence: null, words: ["Mia", "is", "here"] },
    { ...exercises[1], type: "order", sentence: null, words: ["Mia", "is"], result: { ...right, player_sentence: sentence } },
    { ...exercises[1], type: "order", sentence: null, words: ["Mia", "is"], result: wrong },
    { ...exercises[1], type: "fix", sentence, mistake: "is", mark_start: 4, mark_end: 6 },
    { ...exercises[1], ...MATCH },
    { ...exercises[1], ...MATCH, result: MATCHED },
  ];
  assert.ok(isRound(open()));
  assert.ok(isRound(open(), 7));
  assert.ok(isRound({ ...open(), exercises: [...exercises, ...kinds] }));
  // Every question of an old round can have changed since
  assert.ok(isRound({ ...roundOf(), status: "finished" }, 7));
});

test("half an answer of the server is not taken for a round", () => {
  const round = open();
  const first = (changes) => ({ ...round, exercises: [{ ...round.exercises[0], ...changes }, round.exercises[1]] });
  const broken = {
    nothing: null,
    empty: {},
    "only an id": { id: 7 },
    "no status": { ...round, status: undefined },
    "an id in words": { ...round, id: "7" },
    "no counts": { ...round, answered: undefined },
    "no exercises": { ...round, exercises: null },
    "an open round without questions": { ...round, exercises: [] },
    "an open round with every answer": { ...roundOf(right, right), status: "active" },
    "an empty exercise": { ...round, exercises: [null, round.exercises[1]] },
    "an unknown kind": first({ type: "crossword" }),
    "pairs of an unknown kind": first({ ...MATCH, kind: "toString" }),
    "a line without a partner": first({ ...MATCH, partners: MATCH.partners.slice(1), result: null }),
    "three pairs": first({ ...MATCH, items: MATCH.items.slice(1), partners: MATCH.partners.slice(1), result: null }),
    "six pairs": first({ ...MATCH, items: [...MATCH.items, "to", "up"], partners: [...MATCH.partners, "x", "y"], result: null }),
    "a match with one pair only": first({ ...MATCH, result: { ...MATCHED, pairs: MATCHED.pairs.slice(0, 1) } }),
    "the pairs in another order": first({ ...MATCH, result: { ...MATCHED, pairs: MATCHED.pairs.toReversed() } }),
    "a match without its pairs": first({ ...MATCH, result: right }),
    "a pair without its partner": first({ ...MATCH, result: { ...MATCHED, pairs: [{ item: "near", chosen: null, correct: false }, ...MATCHED.pairs.slice(1)] } }),
    "a choice without options": first({ options: [] }),
    "an order without words": first({ type: "order" }),
    "a mistake without its place": first({ type: "fix", mistake: "is" }),
    "an empty result": first({ result: {} }),
    "no result at all": first({ result: undefined }),
    "a result without its explanation": first({ result: { ...right, explanation: undefined } }),
    "a right order without its sentence": first({ type: "order", words: ["Mia"] }),
  };
  assert.ok(!isRound(round, 8));
  for (const [name, data] of Object.entries(broken)) assert.ok(!isRound(data), name);
});

test("half an answer of the server is not taken for the options", () => {
  assert.ok(isOptions(OPTIONS));
  assert.ok(isOptions({ ...OPTIONS, open_round_id: 7 }));
  for (const open_round_id of [undefined, false, 0, "7"]) assert.ok(!isOptions({ ...OPTIONS, open_round_id }), String(open_round_id));
  const skill = OPTIONS.skills[0];
  for (const skills of [null, [], [null], [{ ...skill, levels: [] }], [{ ...skill, levels: [{ level: "A1" }] }]]) {
    assert.ok(!isOptions({ ...OPTIONS, skills }), JSON.stringify(skills));
  }
  for (const data of [null, {}, { ...OPTIONS, suggested_level: null }]) assert.ok(!isOptions(data));
});

test("a round whose questions have all changed says so", () => {
  assert.equal(summaryTexts({ ...roundOf(), status: "finished" }).score, "Nothing to show");
});

test("only the drafts of questions that can still be answered are kept", () => {
  // q9 was taken out of the round; round 77 is somebody else's business
  const names = ["exercise.7.q1", "exercise.7.q2", "exercise.7.q9", "exercise.77.q1"];
  const round = { ...roundOf(right, null), status: "active" };
  assert.deepEqual(usedUpDrafts(names, round), ["exercise.7.q1", "exercise.7.q9"]);
  assert.deepEqual(usedUpDrafts(names, { ...round, status: "finished" }), names.slice(0, 3));
});

test("drafts of rounds that are not open any more are old", () => {
  const names = ["exercise.7.q1", "exercise.77.q1"];
  assert.deepEqual(oldRoundDrafts(names, 7), ["exercise.77.q1"]);
  assert.deepEqual(oldRoundDrafts(names, null), names);
});
