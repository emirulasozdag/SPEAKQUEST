// Unit tests for "Say it" (#138): comparing what the browser heard with the corrected sentence.
// Run with: node --test src/frontend/tests/

import assert from "node:assert/strict";
import { test } from "node:test";

import { compareSpoken, hasPauses, resultText, sayItTools, sayProblem } from "../js/components/say-it.js";

const missed = (sentence, spoken) =>
  compareSpoken(sentence, spoken).words.filter((word) => !word.heard).map((word) => word.text);

test("punctuation and capital letters make no difference", () => {
  const result = compareSpoken("Hi Alex, my name is Deniz.", "hi alex my name is deniz");
  assert.equal(result.complete, true);
  assert.deepEqual(result.extra, []);
  assert.deepEqual(result.words.map((word) => word.text), ["Hi", "Alex,", "my", "name", "is", "Deniz."]);
});

test("a different word is missed in the sentence and extra in what was heard", () => {
  const result = compareSpoken("Yesterday I went there.", "yesterday I go there");
  assert.deepEqual(result.words.filter((word) => !word.heard).map((word) => word.text), ["went"]);
  assert.deepEqual(result.extra, ["go"]);
  assert.equal(result.complete, false);
});

test("a left out word is found, also when the same word comes twice", () => {
  assert.deepEqual(missed("I listen to music at home.", "I listen music at home"), ["to"]);
  assert.deepEqual(missed("I go to work and to school.", "I go to work and school"), ["to"]);
});

test("the order of the words counts", () => {
  assert.equal(compareSpoken("Where do you live?", "where you do live").complete, false);
});

test("extra words do not hide that every word was said", () => {
  const result = compareSpoken("I live here.", "well I live here now");
  assert.equal(result.complete, true);
  assert.deepEqual(result.extra, ["well", "now"]);
});

test("the same words written another way are not mistakes", () => {
  for (const [sentence, spoken] of [
    ["I’m from Izmir.", "I am from Izmir"],
    ["I do not know.", "I don't know"],
    ["We can't come, it's late.", "we cannot come it is late"],
    ["I'd like a coffee.", "I would like a coffee"],
    ["I start at 9.", "I start at nine"],
    ["I am twenty-one.", "I am 21"],
    ["It costs £20.", "it costs 20 pounds"],
    ["The rent is £1,200.", "the rent is 1200 pounds"],
    ["The bus leaves at 10:30.", "the bus leaves at ten thirty"],
    ["I get up at 7 a.m. every day.", "I get up at 7am every day"],
    ["My favorite color is gray.", "my favourite colour is grey"],
  ]) {
    assert.deepEqual(missed(sentence, spoken), [], `${sentence} / ${spoken}`);
  }
});

test("a possessive is not read as 'is'", () => {
  assert.deepEqual(missed("Alex's bag is new.", "Alex bag is new"), ["Alex's"]);
});

test("nothing heard means no word was heard", () => {
  const result = compareSpoken("I live here.", "");
  assert.equal(result.complete, false);
  assert.match(resultText(result), /^None of the words were heard/);
});

test("a sentence without words is never complete", () => {
  assert.deepEqual(compareSpoken("…", "hello"), { words: [], extra: ["hello"], complete: false });
});

test("the result is said in one sentence", () => {
  assert.equal(resultText(compareSpoken("I live here.", "I live here")), "Every word was heard. Well done!");
  assert.equal(resultText(compareSpoken("I live here.", "so I live here")), "Every word was heard, with a few extra ones.");
  assert.match(resultText(compareSpoken("I live here.", "I live there")), /^2 of 3 words were heard\./);
});

test("only a text of more than one sentence has pauses", () => {
  assert.equal(hasPauses("My name is Deniz."), false);
  assert.equal(hasPauses("Hi Alex, my name is Deniz. I am from Izmir."), true);
  assert.equal(hasPauses("Really? Yes!"), true);
});

test("silence names the Say it button, other problems keep their own explanation", () => {
  assert.match(sayProblem(null), /Press Say it/);
  assert.match(sayProblem("no-speech"), /Press Say it/);
  assert.match(sayProblem("not-allowed"), /Microphone access was blocked/);
});

test("a browser that can neither speak nor listen gets no buttons", () => {
  assert.equal(sayItTools("I live here.", { supported: false }, { scope: {} }), null);
});
