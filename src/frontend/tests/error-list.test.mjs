// The address and wording of the full mistake list (#134).

import assert from "node:assert/strict";
import { test } from "node:test";

import { categoryFromSearch, countText, errorsUrl, hasMore, searchFor } from "../js/components/error-list.js";
import { SKILLS } from "../js/components/skills.js";

test("the skill in the address is read back, for every skill", () => {
  for (const { id } of SKILLS) assert.equal(categoryFromSearch(`?category=${id}`), id);
});

test("no skill, an unknown skill or a broken query mean all skills", () => {
  for (const bad of ["", "?", "?category=", "?category=nonsense", "?category=PAST_SIMPLE", "?category=past_simple%00",
    "?category[]=past_simple", "?other=past_simple", null, undefined, 42, {}]) {
    assert.equal(categoryFromSearch(bad), null, String(bad));
  }
});

test("other parameters do not hide the skill", () => {
  assert.equal(categoryFromSearch("?x=1&category=prepositions&y=2"), "prepositions");
});

test("the skill goes into the address and back out of it unchanged", () => {
  assert.equal(errorsUrl("past_simple"), "/pages/errors.html?category=past_simple");
  assert.equal(errorsUrl(), "/pages/errors.html");
  assert.equal(errorsUrl(null), "/pages/errors.html");
  for (const { id } of SKILLS) assert.equal(categoryFromSearch(searchFor(id)), id);
});

test("an unknown skill never reaches the address", () => {
  for (const bad of ["nonsense", "", null, undefined, "past_simple&x=1", "<script>"]) {
    assert.equal(searchFor(bad), "", String(bad));
    assert.equal(errorsUrl(bad), "/pages/errors.html", String(bad));
  }
});

test("the count says how many of how many are shown", () => {
  assert.equal(countText(20, 57), "Showing 20 of 57 mistakes");
  assert.equal(countText(1, 1), "Showing 1 of 1 mistake");
});

test("Load more is offered until every mistake is shown", () => {
  assert.equal(hasMore(20, 57), true);
  assert.equal(hasMore(57, 57), false);
  assert.equal(hasMore(0, 0), false);
  // A mistake deleted meanwhile can make the total smaller than what is shown
  assert.equal(hasMore(60, 57), false);
});
