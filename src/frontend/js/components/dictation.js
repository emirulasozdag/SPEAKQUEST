// The words of "Listen and write" (#187). Pure functions over the answers of /dictation, tested
// without a browser (tests/dictation.test.mjs). What counts as right is decided by the backend
// (engines/dictation.py).

export const DICTATION_PAGE = "/pages/dictation.html";

// "Listen slowly" against the player's own speed
export const SLOW_PACE = 0.65;

export const LEVEL_LABELS = Object.freeze({
  A1: "A1 – Short, simple sentences",
  A2: "A2 – Everyday sentences",
  B1: "B1 – Longer sentences",
  B2: "B2 – Long, natural sentences",
});

/** What a word's mark means, for a screen reader; the page shows the same with colour and lines. */
export function wordText({ status, expected, written }) {
  if (status === "missing") return `missing: ${expected}`;
  if (status === "extra") return `extra: ${written}`;
  if (status === "different") return `you wrote ${written}, it was ${expected}`;
  return expected;
}

export function verdictText(result) {
  if (result.correct) return "✓ You heard every word!";
  // Every word is there, and more
  if (result.right === result.total) return "Almost: you heard every word, but wrote something extra.";
  return `You heard ${result.right} of ${result.total} words.`;
}

/** The end of a round. results: one per sentence, null for a skipped one. */
export function roundText(results) {
  const answered = results.filter(Boolean);
  const skipped = results.length - answered.length;
  if (!answered.length) return "You skipped every sentence. Try a new round, or choose an easier level.";
  const correct = answered.filter((result) => result.correct).length;
  const right = answered.reduce((sum, result) => sum + result.right, 0);
  const total = answered.reduce((sum, result) => sum + result.total, 0);
  const parts = [
    `${correct} of ${results.length} sentences completely right.`,
    `You heard ${right} of ${total} words${skipped ? " in the sentences you answered" : ""}.`,
  ];
  if (skipped) parts.push(`You skipped ${skipped}.`);
  return parts.join(" ");
}

/**
 * Whether the browser can read English aloud. It loads its voices a little after the page, so this
 * waits for them, but not for ever.
 */
export function englishVoiceReady(voice, scope = globalThis, patience = 2000) {
  if (!voice.supported) return Promise.resolve(false);
  if (voice.canBeHeard()) return Promise.resolve(true);
  return new Promise((resolve) => {
    const done = () => {
      scope.clearTimeout(timer);
      scope.speechSynthesis.removeEventListener?.("voiceschanged", check);
      resolve(voice.canBeHeard());
    };
    const check = () => {
      if (voice.canBeHeard()) done();
    };
    const timer = scope.setTimeout(done, patience);
    scope.speechSynthesis.addEventListener?.("voiceschanged", check);
  });
}
