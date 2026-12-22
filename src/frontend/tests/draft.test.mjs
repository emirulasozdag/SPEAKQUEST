// Tests for the unsent reply kept in the browser (#130). Run: node --test src/frontend/tests/*.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";

import { clearDraft, clearDrafts, loadDraft, saveDraft } from "../js/components/draft.js";
import { draftNames } from "../js/components/draft.js";

function fakeStorage(entries = {}) {
  const map = new Map(Object.entries(entries));
  return {
    map,
    get length() {
      return map.size;
    },
    key: (index) => [...map.keys()][index] ?? null,
    getItem: (key) => map.get(key) ?? null,
    setItem: (key, value) => map.set(key, String(value)),
    removeItem: (key) => map.delete(key),
  };
}

const refuse = () => {
  throw new Error("SecurityError");
};
const blockedStorage = { getItem: refuse, setItem: refuse, removeItem: refuse, key: refuse, length: 1 };

test("a draft comes back with its practice sentence", () => {
  const storage = fakeStorage();
  saveDraft(1, 7, { text: "My name is Deniz.\n", practice: "My name is Deniz." }, storage);
  assert.deepEqual(loadDraft(1, 7, storage), { text: "My name is Deniz.\n", practice: "My name is Deniz.", sent: false });
  saveDraft(1, 7, { text: "Hello" }, storage);
  assert.deepEqual(loadDraft(1, 7, storage), { text: "Hello", practice: null, sent: false });
  saveDraft(1, 7, { text: "Hello", sent: true }, storage);
  assert.equal(loadDraft(1, 7, storage).sent, true);
});

test("each player and quest has its own draft", () => {
  const storage = fakeStorage();
  saveDraft(1, 7, { text: "Hello" }, storage);
  assert.equal(loadDraft(2, 7, storage), null);
  assert.equal(loadDraft(1, 8, storage), null);
});

test("an emptied box or clearDraft removes the draft", () => {
  const storage = fakeStorage();
  saveDraft(1, 7, { text: "Hello" }, storage);
  saveDraft(1, 7, { text: "  \n" }, storage);
  assert.equal(storage.map.size, 0);
  saveDraft(1, 7, { text: "Hello" }, storage);
  clearDraft(1, 7, storage);
  assert.equal(storage.map.size, 0);
});

test("clearDrafts removes all of one player's drafts and nothing else", () => {
  const storage = fakeStorage({ "speakquest.session": "{}" });
  for (const [user, quest] of [[1, 1], [1, 2], [11, 1], [2, 1]]) saveDraft(user, quest, { text: "Hello" }, storage);
  clearDrafts(1, storage);
  assert.deepEqual([...storage.map.keys()].sort(), [
    "speakquest.draft.11.1",
    "speakquest.draft.2.1",
    "speakquest.session",
  ]);
});

test("without a known player nothing is stored or read", () => {
  const storage = fakeStorage({ "speakquest.draft.undefined.7": JSON.stringify({ text: "Hello" }) });
  saveDraft(undefined, 8, { text: "Hello" }, storage);
  assert.equal(storage.map.size, 1);
  assert.equal(loadDraft(undefined, 7, storage), null);
});

test("damaged entries are ignored", () => {
  for (const value of ["not json", "null", "{}", '{"text":5}']) {
    assert.equal(loadDraft(1, 7, fakeStorage({ "speakquest.draft.1.7": value })), null);
  }
});

test("storage that is missing or refuses access changes nothing", () => {
  for (const storage of [blockedStorage, undefined]) {
    assert.equal(loadDraft(1, 7, storage), null);
    saveDraft(1, 7, { text: "Hello" }, storage);
    clearDraft(1, 7, storage);
    clearDrafts(1, storage);
  }
});

test("the drafts of a group are found by name, without other drafts and other players", () => {
  const storage = fakeStorage({ "speakquest.session": "{}" });
  for (const [user, name] of [[1, "exercise.7.a"], [1, "exercise.77.a"], [1, "5"], [11, "exercise.7.a"]]) {
    saveDraft(user, name, { text: "Hello" }, storage);
  }
  assert.deepEqual(draftNames(1, "exercise.", storage), ["exercise.7.a", "exercise.77.a"]);
  assert.deepEqual(draftNames(1, "exercise.7.", storage), ["exercise.7.a"]);
  assert.deepEqual(draftNames(undefined, "exercise.", storage), []);
  assert.deepEqual(draftNames(1, "exercise.", blockedStorage), []);
});
