// The wording of "Listen and write" and the wait for the browser's voices (#187).

import assert from "node:assert/strict";
import { test } from "node:test";

import { englishVoiceReady, roundText, verdictText, wordText } from "../js/components/dictation.js";

const result = (right, total, correct = right === total) => ({ right, total, correct });

test("every mark has words for a screen reader", () => {
  assert.equal(wordText({ status: "right", expected: "walk", written: "walk" }), "walk");
  assert.equal(wordText({ status: "missing", expected: "the", written: "" }), "missing: the");
  assert.equal(wordText({ status: "extra", expected: "", written: "big" }), "extra: big");
  assert.equal(wordText({ status: "different", expected: "walk", written: "work" }), "you wrote work, it was walk");
});

test("the verdict tells an extra word from a missed one", () => {
  assert.equal(verdictText(result(7, 7)), "✓ You heard every word!");
  assert.equal(verdictText(result(5, 7)), "You heard 5 of 7 words.");
  assert.match(verdictText(result(7, 7, false)), /something extra/);
});

test("the end of a round counts sentences and words", () => {
  assert.equal(
    roundText([result(7, 7), result(5, 7)]),
    "1 of 2 sentences completely right. You heard 12 of 14 words.",
  );
  assert.equal(
    roundText([result(7, 7), null]),
    "1 of 2 sentences completely right. You heard 7 of 7 words in the sentences you answered. You skipped 1.",
  );
  assert.match(roundText([null, null]), /skipped every sentence/);
});

// A browser whose voices arrive with "voiceschanged"
function lateBrowser() {
  let heard = null;
  const scope = {
    setTimeout,
    clearTimeout,
    speechSynthesis: {
      addEventListener: (_, listener) => (heard = listener),
      removeEventListener: () => (heard = null),
    },
  };
  return { scope, change: () => heard?.(), waiting: () => heard !== null };
}

test("a browser without speech is not waited for", async () => {
  assert.equal(await englishVoiceReady({ supported: false }), false);
});

test("the page waits for voices that load late", async () => {
  const browser = lateBrowser();
  let voices = 0;
  const ready = englishVoiceReady({ supported: true, canBeHeard: () => voices > 1 }, browser.scope);
  voices = 1;
  browser.change();
  assert.ok(browser.waiting(), "the first voice was not an English one");
  voices = 2;
  browser.change();
  assert.equal(await ready, true);
  assert.ok(!browser.waiting());
});

test("but not for ever", async () => {
  assert.equal(await englishVoiceReady({ supported: true, canBeHeard: () => false }, lateBrowser().scope, 5), false);
});
