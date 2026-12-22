import assert from "node:assert/strict";
import { test } from "node:test";

import { shouldReload } from "../js/components/page-return.js";
import { isOtherPlayer } from "../js/components/page-return.js";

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

test("a page is opened again only when somebody else has logged in", () => {
  assert.equal(isOtherPlayer(1, 2), true);
  assert.equal(isOtherPlayer(1, 1), false);
  // Logged out: the page waits for a click, which leads to the login page
  assert.equal(isOtherPlayer(1, null), false);
  assert.equal(isOtherPlayer(1, undefined), false);
  // The login page belongs to nobody
  assert.equal(isOtherPlayer(undefined, 2), false);
});
