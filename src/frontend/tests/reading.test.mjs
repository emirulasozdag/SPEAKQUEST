// The wording of the reading corner and the marks in its texts (#188).

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  answerLabel,
  doneText,
  kindLabel,
  levelText,
  matchText,
  nextOpen,
  openLabel,
  quoted,
  retellingProblem,
  retellingUnavailableText,
  sentenceParts,
  shelfUrl,
  statusText,
  textUrl,
} from "../js/components/reading.js";
import { menuPageFor, safeNextPage } from "../js/components/navigation.js";

const word = (text) => ({ word: text, meaning: "m", turkish: "t" });
const pieces = (sentence, ...words) =>
  sentenceParts(sentence, words.map(word)).map((part) => (part.word ? `[${part.text}]` : part.text));

test("hard words are cut out of their sentence and nothing is lost", () => {
  assert.deepEqual(pieces("Roses last a week.", "last"), ["Roses ", "[last]", " a week."]);
  assert.deepEqual(pieces("Ripe fruit is bad.", "Ripe"), ["[Ripe]", " fruit is bad."]);
  assert.deepEqual(pieces("You can sleep on it", "sleep on it"), ["You can ", "[sleep on it]"]);
  assert.deepEqual(pieces("No hard words here."), ["No hard words here."]);
});

test("two words are marked in the order of the sentence, whatever the order of the list", () => {
  assert.deepEqual(pieces("Fill a bucket if it is cloudy.", "cloudy", "bucket"), [
    "Fill a ",
    "[bucket]",
    " if it is ",
    "[cloudy]",
    ".",
  ]);
});

test("only a whole word is marked, and only its first place", () => {
  assert.deepEqual(pieces("The blast was the last, the very last.", "last"), [
    "The blast was the ",
    "[last]",
    ", the very last.",
  ]);
  assert.deepEqual(pieces("A lasting effect", "last"), ["A lasting effect"]);
});

test("a text says how far the player is", () => {
  assert.equal(statusText({ status: "new", answered: 0, total: 6, correct: 0 }), "New");
  assert.equal(
    statusText({ status: "started", answered: 2, total: 6, correct: 1 }),
    "Started · 2 of 6 questions answered",
  );
  assert.equal(statusText({ status: "finished", answered: 6, total: 6, correct: 5 }), "✓ Read · 5 of 6 right");
  assert.equal(levelText([{ status: "finished" }, { status: "started" }, { status: "new" }]), "1 of 3 texts read");
  assert.equal(openLabel("started"), "Continue reading");
  assert.equal(openLabel("new"), "Read this text");
});

test("the next question is the next open one, then an earlier open one", () => {
  const questions = [true, false, true, false].map((answered) => ({ result: answered ? {} : null }));
  assert.equal(nextOpen(questions), 1);
  assert.equal(nextOpen(questions, 1), 3);
  assert.equal(nextOpen(questions, 3), 1);
  assert.equal(nextOpen([{ result: {} }], 0), -1);
});

test("the end of a text fits the result", () => {
  assert.match(doneText({ correct: 6, total: 6 }), /all 6 questions right/);
  assert.match(doneText({ correct: 3, total: 6 }), /3 of 6 .* Well done/);
  assert.match(doneText({ correct: 1, total: 6 }), /1 of 6 .* once more/);
});

test("a sentence gets quotes only when it has none", () => {
  assert.equal(quoted("The bus is late."), "“The bus is late.”");
  assert.equal(quoted('"I am late," says Tariq.'), '"I am late," says Tariq.');
});

test("true, false and not given are words, other answers stay as they are", () => {
  assert.equal(answerLabel("true_false", "not_given"), "The text does not say");
  assert.equal(answerLabel("choice", "true"), "true");
  assert.equal(kindLabel("news"), "News story");
  assert.equal(kindLabel("something new"), "Text");
});

test("a text and a level have an address the login page may lead back to", () => {
  for (const url of [textUrl("b2_queue_rules"), shelfUrl("B1")]) assert.equal(safeNextPage(url), url);
  assert.equal(menuPageFor("/pages/reading.html"), "/pages/progress.html");
});

test("a retelling needs a few words before it is sent", () => {
  assert.match(retellingProblem("  "), /at least 5 words/);
  assert.match(retellingProblem("A bus – at night"), /at least 5 words/);
  assert.equal(retellingProblem("It is about a bus."), null);
});

test("the AI teacher's view and its absence are said in words", () => {
  assert.match(matchText("yes"), /what the text says/);
  assert.match(matchText("partly"), /Partly/);
  assert.match(matchText("no"), /does not fit/);
  assert.match(retellingUnavailableText("setup"), /works without it/);
  assert.match(retellingUnavailableText("temporary"), /still in the box/);
});
