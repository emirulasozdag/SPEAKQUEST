// Tests for the unsent reply kept in the browser (#130). Run: node --test src/frontend/tests/*.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  chatDraftKey,
  clearCharacterDraft,
  clearDraft,
  clearDrafts,
  clearEndedChatDrafts,
  draftNames,
  loadCharacterDraft,
  loadDraft,
  saveCharacterDraft,
  saveDraft,
  unsentDraft,
} from "../js/components/draft.js";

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

test("a chat and a quest with the same number have their own drafts", () => {
  const storage = fakeStorage();
  saveDraft(1, 7, { text: "In the quest" }, storage);
  saveDraft(1, chatDraftKey(7), { text: "In the chat", practice: "In the chat" }, storage);
  assert.equal(loadDraft(1, 7, storage).text, "In the quest");
  assert.deepEqual(loadDraft(1, chatDraftKey(7), storage), { text: "In the chat", practice: "In the chat", sent: false });
  clearDraft(1, chatDraftKey(7), storage);
  assert.equal(loadDraft(1, 7, storage).text, "In the quest");
});

test("clearEndedChatDrafts keeps the open chat, the quests, the character and other players", () => {
  const storage = fakeStorage();
  const keys = [[1, 3], [1, chatDraftKey(3)], [1, chatDraftKey(31)], [1, chatDraftKey(4)], [2, chatDraftKey(4)]];
  for (const [user, key] of keys) saveDraft(user, key, { text: "Hello" }, storage);
  saveCharacterDraft(1, { character_name: "Deniz" }, storage);
  const left = () => keys.filter(([user, key]) => loadDraft(user, key, storage)).map(([user, key]) => `${user}.${key}`);

  clearEndedChatDrafts(1, 3, storage);
  assert.deepEqual(left(), ["1.3", "1.chat-3", "2.chat-4"]);
  clearEndedChatDrafts(undefined, null, storage);
  clearEndedChatDrafts(1, undefined, storage);
  assert.deepEqual(left(), ["1.3", "2.chat-4"]);
  assert.deepEqual(loadCharacterDraft(1, storage), { character_name: "Deniz" });
});

test("a message the server already has is not offered again", () => {
  const messages = [
    { role: "player", text: "Hello." },
    { role: "npc", text: "Hi!" },
  ];
  const storage = fakeStorage();
  saveDraft(1, 7, { text: " Hello. ", sent: true }, storage);
  assert.equal(unsentDraft(1, 7, messages, storage), null);
  assert.equal(loadDraft(1, 7, storage), null);

  // On its way, but another message is the last one; and the same text typed again
  saveDraft(1, 7, { text: "Goodbye.", sent: true }, storage);
  assert.equal(unsentDraft(1, 7, messages, storage).text, "Goodbye.");
  saveDraft(1, 7, { text: "Hello." }, storage);
  assert.equal(unsentDraft(1, 7, messages, storage).text, "Hello.");
  assert.equal(unsentDraft(1, 8, [], storage), null);
});

test("the character draft belongs to one player and goes with the other drafts", () => {
  const storage = fakeStorage();
  const fields = { character_name: "Deniz", avatar: "2" };
  assert.equal(saveCharacterDraft(1, fields, storage), true);
  assert.deepEqual(loadCharacterDraft(1, storage), fields);
  assert.equal(loadCharacterDraft(2, storage), null);
  clearCharacterDraft(1, storage);
  assert.equal(loadCharacterDraft(1, storage), null);
  saveCharacterDraft(1, fields, storage);
  clearDrafts(1, storage);
  assert.equal(loadCharacterDraft(1, storage), null);
});

test("a broken character draft, no player or no storage is no draft", () => {
  for (const value of ["", "{", "null", "7", '"Deniz"', "[1]"]) {
    assert.equal(loadCharacterDraft(1, fakeStorage({ "speakquest.draft.1.character": value })), null);
  }
  assert.equal(saveCharacterDraft(undefined, { character_name: "Deniz" }, fakeStorage()), false);
  assert.equal(loadCharacterDraft(undefined, fakeStorage({ "speakquest.draft.undefined.character": "{}" })), null);
  assert.equal(saveCharacterDraft(1, {}, blockedStorage), false);
  assert.equal(loadCharacterDraft(1, blockedStorage), null);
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
