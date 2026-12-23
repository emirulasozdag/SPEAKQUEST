// Where links and redirects go (#118): the logo, the menu, and coming back after logging in.

import assert from "node:assert/strict";
import { test } from "node:test";

import { homeFor, loginUrl, menuPageFor, safeNextPage } from "../js/components/navigation.js";

test("the logo opens the game for a logged-in player and the landing page for everyone else", () => {
  assert.equal(homeFor(true), "/pages/dashboard.html");
  assert.equal(homeFor(false), "/");
});

test("only the game's own pages are accepted as the page to come back to", () => {
  assert.equal(safeNextPage("/pages/dialogue.html?quest=3"), "/pages/dialogue.html?quest=3");
  assert.equal(safeNextPage("/pages/placement.html?from=profile"), "/pages/placement.html?from=profile");
  assert.equal(safeNextPage("/pages/practice-history.html"), "/pages/practice-history.html");
  assert.equal(safeNextPage("/pages/dictation.html"), "/pages/dictation.html");
  assert.equal(safeNextPage("/pages/reading.html?text=a1_lost_cat"), "/pages/reading.html?text=a1_lost_cat");
  assert.equal(safeNextPage("/pages/errors.html?category=past_simple"), "/pages/errors.html?category=past_simple");
  for (const bad of [
    "https://evil.example/pages/map.html",
    "//evil.example/pages/map.html",
    "/pages/login.html",
    "/pages/register.html",
    "/pages/../api/docs",
    "/pages/map.html#x",
    "/pages/map.html?next=//evil.example",
    "javascript:alert(1)",
    "",
    null,
    undefined,
  ]) {
    assert.equal(safeNextPage(bad), null, String(bad));
  }
});

test("the login address carries the page to come back to and whether the session ended", () => {
  assert.equal(
    loginUrl("/pages/dialogue.html?quest=3", { expired: true }),
    "/pages/login.html?next=%2Fpages%2Fdialogue.html%3Fquest%3D3&expired=1",
  );
  assert.equal(loginUrl("/pages/map.html"), "/pages/login.html?next=%2Fpages%2Fmap.html");
  assert.equal(loginUrl("/pages/login.html"), "/pages/login.html");
  assert.equal(loginUrl("/"), "/pages/login.html");
});

test("pages without their own menu item mark the one they belong to", () => {
  assert.equal(menuPageFor("/pages/dialogue.html"), "/pages/map.html");
  assert.equal(menuPageFor("/pages/report.html"), "/pages/progress.html");
  assert.equal(menuPageFor("/pages/ending.html"), "/pages/journal.html");
  assert.equal(menuPageFor("/pages/errors.html"), "/pages/progress.html");
  assert.equal(menuPageFor("/pages/journal.html"), "/pages/journal.html");
  // Free chat has a menu item of its own (#184)
  assert.equal(menuPageFor("/pages/chat.html"), "/pages/chat.html");
});
