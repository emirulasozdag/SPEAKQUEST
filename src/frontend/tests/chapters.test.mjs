// Chapter names in the UI (#122): "Chapter 2 · Settling In", and the journal's chapter order.

import assert from "node:assert/strict";
import { test } from "node:test";

import { chapterName, groupByChapter } from "../js/components/quests.js";

test("a quest's chapter by number and by name", () => {
  assert.equal(chapterName({ chapter: 2, chapter_title: "Settling In" }), "Chapter 2 · Settling In");
  assert.equal(chapterName({ number: 1, title: "A New Address" }), "Chapter 1 · A New Address");
});

test("without a name the number is enough", () => {
  assert.equal(chapterName({ chapter: 5, chapter_title: null }), "Chapter 5");
});

test("quests are grouped by chapter, in chapter order, keeping the story order inside", () => {
  const quests = [
    { slug: "walk", chapter: 3, chapter_title: "Finding My Feet" },
    { slug: "neighbour", chapter: 1, chapter_title: "A New Address" },
    { slug: "cafe", chapter: 2, chapter_title: "Settling In" },
    { slug: "flat", chapter: 2, chapter_title: "Settling In" },
  ];
  const chapters = groupByChapter(quests);
  assert.deepEqual(chapters.map((chapter) => [chapter.number, chapter.title]), [
    [1, "A New Address"],
    [2, "Settling In"],
    [3, "Finding My Feet"],
  ]);
  assert.deepEqual(chapters[1].quests.map((quest) => quest.slug), ["cafe", "flat"]);
});
