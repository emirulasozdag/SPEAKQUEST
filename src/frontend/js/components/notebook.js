// The teaching side of the London notebook: where the red pencil goes in the player's own line,
// the corrected sentence to write again, and the hints for a player who is stuck.
// Pure functions over the API's data, so they are tested without a browser (tests/notebook.test.mjs).

/**
 * Splits the player's text into plain parts and marked mistakes.
 * Each correction's `original` is looked up in the text (case-insensitive, left to right, without
 * overlaps); one the AI quoted differently is simply not marked, the margin note still shows it.
 * Returns [{ text, fix? }, …] whose texts join back into the original text.
 */
export function markMistakes(text, corrections) {
  const found = [];
  const lower = text.toLowerCase();
  for (const fix of corrections) {
    const needle = fix.original?.trim().toLowerCase();
    if (!needle) continue;
    let from = 0;
    let at = lower.indexOf(needle, from);
    // The first place that does not overlap a mistake already marked
    while (at !== -1 && found.some((mark) => at < mark.end && at + needle.length > mark.start)) {
      from = at + 1;
      at = lower.indexOf(needle, from);
    }
    if (at !== -1) found.push({ start: at, end: at + needle.length, fix });
  }
  found.sort((a, b) => a.start - b.start);

  const parts = [];
  let cursor = 0;
  for (const mark of found) {
    if (mark.start > cursor) parts.push({ text: text.slice(cursor, mark.start) });
    parts.push({ text: text.slice(mark.start, mark.end), fix: mark.fix });
    cursor = mark.end;
  }
  if (cursor < text.length) parts.push({ text: text.slice(cursor) });
  return parts;
}

/** The player's line with every mistake that could be found replaced by its correction; null if none. */
export function correctedSentence(text, corrections) {
  const parts = markMistakes(text, corrections);
  if (!parts.some((part) => part.fix)) return null;
  return parts.map((part) => (part.fix ? part.fix.corrected : part.text)).join("");
}

// How much of the corrected sentence must still be in the box for the message to be practice
const PRACTICE_SHARE = 0.8;
// The message must also be mostly that sentence: more new words than kept ones make it the player's own
const OWN_WORDS_SHARE = 0.5;

function words(text) {
  return text.toLowerCase().match(/[\p{L}\p{N}'’]+/gu) ?? [];
}

/**
 * Whether a message only repeats the corrected sentence that "Write it correctly" put in the box
 * (#120). Small changes and a few added words keep it practice; a sentence of the player's own, or
 * the corrected one with a longer text of their own, does not count as one.
 * `corrected` is null when the player did not use the button.
 */
export function isPractice(text, corrected) {
  const expected = corrected ? words(corrected) : [];
  if (!expected.length) return false;
  const left = words(text);
  const total = left.length;
  let kept = 0;
  for (const word of expected) {
    const at = left.indexOf(word);
    if (at === -1) continue;
    left.splice(at, 1);
    kept += 1;
  }
  return kept / expected.length >= PRACTICE_SHARE && kept / total > OWN_WORDS_SHARE;
}

// Ways to start a sentence that practise each skill the game teaches
const STARTERS = {
  present_simple: ["I usually …", "Every morning I …", "I live …"],
  past_simple: ["Yesterday I …", "Last week I …", "When I arrived, I …"],
  question_formation: ["Where do you …?", "What time does …?", "Could you tell me …?"],
  prepositions: ["It's next to …", "It's behind …", "It's opposite …"],
  vocabulary_usage: ["I'd like …, please.", "Could I have …?", "That sounds …"],
};

/** Up to `limit` sentence starters for the quest's target skills, in their order, without repeats. */
export function sentenceStarters(skills, limit = 4) {
  const starters = [];
  // One from each skill first, so every skill of the quest is represented
  for (let round = 0; starters.length < limit && round < 3; round += 1) {
    for (const skill of skills) {
      const starter = STARTERS[skill]?.[round];
      if (starter && !starters.includes(starter) && starters.length < limit) starters.push(starter);
    }
  }
  return starters;
}

/** The text a starter puts in the reply box: what comes before its "…", ready to go on typing. */
export function starterText(starter) {
  return starter.split("…")[0];
}

/** The first goal that is not met yet, or null when all are done. */
export function nextGoal(objectives) {
  return objectives.find((objective) => !objective.met) ?? null;
}
