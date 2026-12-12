// The teaching side of the London notebook: the red pencil, the corrected sentence and the hints.

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  correctedSentence,
  isPractice,
  markMistakes,
  nextGoal,
  sentenceStarters,
  starterText,
} from "../js/components/notebook.js";

const fix = (original, corrected) => ({ original, corrected, category: "past_simple", explanation: "" });
const TEXT = "Yesterday I arrive in London and I sleep very late.";

// ---------- the red pencil ----------

test("each mistake is marked where it is, and the parts join back into the text", () => {
  const parts = markMistakes(TEXT, [fix("arrive", "arrived"), fix("sleep", "slept")]);

  assert.deepEqual(
    parts.map((part) => [part.text, part.fix?.corrected ?? null]),
    [
      ["Yesterday I ", null],
      ["arrive", "arrived"],
      [" in London and I ", null],
      ["sleep", "slept"],
      [" very late.", null],
    ],
  );
  assert.equal(parts.map((part) => part.text).join(""), TEXT);
});

test("corrections given out of order are still marked left to right", () => {
  const parts = markMistakes(TEXT, [fix("sleep", "slept"), fix("arrive", "arrived")]);
  assert.deepEqual(parts.filter((part) => part.fix).map((part) => part.text), ["arrive", "sleep"]);
});

test("matching ignores case but keeps the player's own spelling", () => {
  const parts = markMistakes("My Name Are Deniz.", [fix("my name are", "my name is")]);
  assert.equal(parts[0].text, "My Name Are");
});

test("the same mistake twice is marked in two places", () => {
  const parts = markMistakes("I go there and I go home.", [fix("go", "went"), fix("go", "went")]);
  assert.equal(parts.filter((part) => part.fix).length, 2);
});

test("a correction the AI quoted differently is not marked, and nothing breaks", () => {
  const parts = markMistakes(TEXT, [fix("arived", "arrived"), fix("", "x"), { corrected: "x" }]);
  assert.deepEqual(parts, [{ text: TEXT }]);
});

// ---------- writing it again ----------

test("the corrected sentence replaces every marked mistake", () => {
  assert.equal(
    correctedSentence(TEXT, [fix("arrive", "arrived"), fix("sleep", "slept")]),
    "Yesterday I arrived in London and I slept very late.",
  );
});

test("there is no corrected sentence when no mistake could be found in the text", () => {
  assert.equal(correctedSentence(TEXT, [fix("goed", "went")]), null);
  assert.equal(correctedSentence(TEXT, []), null);
});

// ---------- hints ----------

test("sentence starters take one from each target skill first", () => {
  assert.deepEqual(sentenceStarters(["past_simple", "question_formation"]), [
    "Yesterday I …",
    "Where do you …?",
    "Last week I …",
    "What time does …?",
  ]);
});

test("unknown skills give no starters, and the limit is kept", () => {
  assert.deepEqual(sentenceStarters(["dancing"]), []);
  assert.equal(sentenceStarters(["present_simple", "past_simple", "prepositions"], 2).length, 2);
});

test("a starter goes into the reply box without its dots, ready to go on typing", () => {
  assert.equal(starterText("Yesterday I …"), "Yesterday I ");
  assert.equal(starterText("Where do you …?"), "Where do you ");
  assert.equal(starterText("I'd like …, please."), "I'd like ");
});

test("the next goal is the first one not met", () => {
  const goals = [
    { id: "greet", met: true },
    { id: "introduce", met: false },
    { id: "routine", met: false },
  ];
  assert.equal(nextGoal(goals).id, "introduce");
  assert.equal(nextGoal(goals.map((goal) => ({ ...goal, met: true }))), null);
});

// ---------- Practice (#120) ----------

test("the corrected sentence sent again is practice, also after small changes", () => {
  const corrected = "Last year I worked in a restaurant in Izmir.";
  assert.equal(isPractice(corrected, corrected), true);
  assert.equal(isPractice("last year i worked in a restaurant in izmir", corrected), true);
  assert.equal(isPractice("Last year I worked in a restaurant in London.", corrected), true);
});

test("a few words added to the corrected sentence keep it practice", () => {
  assert.equal(isPractice("I went home yesterday.", "I went home."), true);
  assert.equal(isPractice("I went there by bus.", "I went there."), true);
  assert.equal(isPractice("I went to London last year. And you?", "I went to London last year."), true);
  // More new words than corrected ones: the player's own message
  assert.equal(isPractice("I went home. Then my sister called me.", "I went home."), false);
});

test("the player's own sentence is not practice", () => {
  const corrected = "Last year I worked in a restaurant in Izmir.";
  assert.equal(isPractice("I walk to work every day.", corrected), false);
  assert.equal(isPractice(`${corrected} Now I am looking for a new job near the river.`, corrected), false);
  assert.equal(isPractice("", corrected), false);
  assert.equal(isPractice("Anything", null), false);
  assert.equal(isPractice("", "..."), false);
});
