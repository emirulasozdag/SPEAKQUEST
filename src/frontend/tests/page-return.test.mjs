import assert from "node:assert/strict";
import { test } from "node:test";

import { shouldReload } from "../js/components/page-return.js";

test("a page brought back from memory is loaded again", () => {
  assert.equal(shouldReload({ samePlayer: true, typed: false, sending: false }), true);
});

test("unsent text keeps the page, but only for the same player", () => {
  assert.equal(shouldReload({ samePlayer: true, typed: true, sending: false }), false);
  assert.equal(shouldReload({ samePlayer: false, typed: true, sending: false }), true);
});

test("a form that was being sent is never left locked", () => {
  assert.equal(shouldReload({ samePlayer: true, typed: true, sending: true }), true);
});
