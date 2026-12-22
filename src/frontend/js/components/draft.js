// The reply the player has written but not sent yet, kept in this browser so that a reload, another
// page or an ended session does not lose it (#130). It is never sent to the server. Each player and
// quest has its own entry, so someone else logging in here never sees it.
// Where storage is missing or refuses access, the page simply works without drafts.

const PREFIX = "speakquest.draft.";

const prefixOf = (userId) => `${PREFIX}${userId}.`;

// The global is read inside each try: with site data blocked, even naming it throws
const browserStorage = () => globalThis.localStorage;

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

/** Every draft of one player: they logged out, reset the game or deleted the account. */
export function clearDrafts(userId, storage) {
  if (!userId) return;
  try {
    const target = storage ?? browserStorage();
    const keys = Array.from({ length: target.length }, (_, index) => target.key(index));
    for (const key of keys) {
      if (key.startsWith(prefixOf(userId))) target.removeItem(key);
    }
  } catch {
    // Nothing was stored, or it cannot be reached
  }
}
