// What the player has written but not sent yet, kept in this browser so that a reload, another page or
// an ended session does not lose it (#130): the reply in a quest or a free chat, and the character
// they are creating. It is never sent to the server. Each player and conversation has its own entry,
// so someone else logging in here never sees it.
// Where storage is missing or refuses access, the page simply works without drafts.

const PREFIX = "speakquest.draft.";

const CHAT = "chat-";
const CHARACTER = "character";

const prefixOf = (userId) => `${PREFIX}${userId}.`;

// The global is read inside each try: with site data blocked, even naming it throws
const browserStorage = () => globalThis.localStorage;

/** The key of a free chat's draft. A quest's key is its bare number, so the two never meet. */
export const chatDraftKey = (chatId) => `${CHAT}${chatId}`;

/**
 * The saved draft as { text, practice, sent }, or null. `practice` is the "Write it correctly"
 * sentence; `sent` says the text was on its way to the server when it was last saved.
 */
export function loadDraft(userId, questId, storage) {
  if (!userId) return null;
  try {
    const saved = JSON.parse((storage ?? browserStorage()).getItem(prefixOf(userId) + questId));
    if (typeof saved?.text !== "string" || !saved.text) return null;
    const practice = typeof saved.practice === "string" ? saved.practice : null;
    return { text: saved.text, practice, sent: saved.sent === true };
  } catch {
    return null;
  }
}

/** Keeps the reply box's text; an empty box removes the draft. */
export function saveDraft(userId, questId, { text, practice = null, sent = false }, storage) {
  if (!userId) return;
  try {
    const target = storage ?? browserStorage();
    const key = prefixOf(userId) + questId;
    if (text.trim()) target.setItem(key, JSON.stringify({ text, practice, sent }));
    else target.removeItem(key);
  } catch {
    // Private mode or full storage: the text stays in the box for this page only
  }
}

export function clearDraft(userId, questId, storage) {
  saveDraft(userId, questId, { text: "" }, storage);
}

/**
 * The draft to put back in the reply box, or null. A page left while the answer was on its way still
 * holds the text of a message the server did get; that one is removed and not offered again.
 */
export function unsentDraft(userId, questId, messages, storage) {
  const draft = loadDraft(userId, questId, storage);
  const last = messages.findLast((message) => message.role === "player");
  if (draft?.sent && last?.text === draft.text.trim()) {
    clearDraft(userId, questId, storage);
    return null;
  }
  return draft;
}

/** The names of one player's drafts that start with `group`, such as those of one exercise round (#177). */
export function draftNames(userId, group, storage) {
  if (!userId) return [];
  try {
    const target = storage ?? browserStorage();
    const keys = Array.from({ length: target.length }, (_, index) => target.key(index));
    return keys.filter((key) => key.startsWith(prefixOf(userId) + group)).map((key) => key.slice(prefixOf(userId).length));
  } catch {
    // Nothing was stored, or it cannot be reached
    return [];
  }
}

function clearWhere(userId, isOver, storage) {
  if (!userId) return;
  try {
    const target = storage ?? browserStorage();
    const prefix = prefixOf(userId);
    const keys = Array.from({ length: target.length }, (_, index) => target.key(index));
    for (const key of keys) {
      if (key.startsWith(prefix) && isOver(key.slice(prefix.length))) target.removeItem(key);
    }
  } catch {
    // Nothing was stored, or it cannot be reached
  }
}

/** Every draft of one player: they logged out, reset the game or deleted the account. */
export function clearDrafts(userId, storage) {
  clearWhere(userId, () => true, storage);
}

/** The drafts of chats that are over, wherever they ended: all but the one open chat, if any. */
export function clearEndedChatDrafts(userId, openChatId = null, storage) {
  clearWhere(userId, (key) => key.startsWith(CHAT) && key !== chatDraftKey(openChatId), storage);
}

/** Keeps the fields of the character being created. Returns whether the browser took them. */
export function saveCharacterDraft(userId, fields, storage) {
  if (!userId) return false;
  try {
    (storage ?? browserStorage()).setItem(prefixOf(userId) + CHARACTER, JSON.stringify(fields));
    return true;
  } catch {
    return false;
  }
}

/** The fields kept by saveCharacterDraft(), or null. */
export function loadCharacterDraft(userId, storage) {
  if (!userId) return null;
  try {
    const saved = JSON.parse((storage ?? browserStorage()).getItem(prefixOf(userId) + CHARACTER));
    return saved && typeof saved === "object" && !Array.isArray(saved) ? saved : null;
  } catch {
    return null;
  }
}

export function clearCharacterDraft(userId, storage) {
  clearDraft(userId, CHARACTER, storage);
}
