// The words of the reading corner (#188). Pure functions over the answers of /reading, tested
// without a browser (tests/reading.test.mjs). What is right is decided by the backend.

export const READING_PAGE = "/pages/reading.html";

export const LEVELS = Object.freeze(["A1", "A2", "B1", "B2"]);

const KIND_LABELS = Object.freeze({
  news: "News story",
  letter: "Letter",
  email: "Email",
  advert: "Advert",
  menu: "Menu",
  notice: "Notice",
  leaflet: "Leaflet",
  article: "Article",
});

const STATEMENT_LABELS = Object.freeze({
  true: "True",
  false: "False",
  not_given: "The text does not say",
});

const INSTRUCTIONS = Object.freeze({
  choice: "Choose the right answer.",
  true_false: "Is this true, false, or does the text not say?",
  find: "Choose the sentence from the text.",
});

export const kindLabel = (kind) => KIND_LABELS[kind] ?? "Text";
export const instruction = (type) => INSTRUCTIONS[type] ?? INSTRUCTIONS.choice;

/** An answer as the player reads it. */
export function answerLabel(type, answer) {
  return type === "true_false" ? (STATEMENT_LABELS[answer] ?? answer) : answer;
}

export function textUrl(id) {
  return `${READING_PAGE}?text=${encodeURIComponent(id)}`;
}

/** The shelf, open at one level. */
export function shelfUrl(level) {
  return `${READING_PAGE}?level=${encodeURIComponent(level)}`;
}

/** How far the player is with a text. */
export function statusText({ status, answered, total, correct }) {
  if (status === "finished") return `✓ Read · ${correct} of ${total} right`;
  if (status === "started") return `Started · ${answered} of ${total} questions answered`;
  return "New";
}

/** "3 of 8 texts read" for one level. */
export function levelText(texts) {
  const read = texts.filter((text) => text.status === "finished").length;
  return `${read} of ${texts.length} texts read`;
}

/** What the button of the suggested text says. */
export function openLabel(status) {
  return status === "started" ? "Continue reading" : "Read this text";
}

/**
 * A sentence cut into plain pieces and hard words: [{ text }, { text, word }, …]. Only the first
 * place of each word is marked, and only as a whole word.
 */
export function sentenceParts(sentence, words) {
  const found = words
    .map((word) => ({ word, at: wordPosition(sentence, word.word) }))
    .filter(({ at }) => at >= 0)
    .sort((one, other) => one.at - other.at);
  const parts = [];
  let done = 0;
  for (const { word, at } of found) {
    if (at < done) continue;
    if (at > done) parts.push({ text: sentence.slice(done, at) });
    done = at + word.word.length;
    parts.push({ text: sentence.slice(at, done), word });
  }
  if (done < sentence.length) parts.push({ text: sentence.slice(done) });
  return parts;
}

const isLetter = (char) => Boolean(char) && /[\p{L}\p{N}_]/u.test(char);

function wordPosition(sentence, word) {
  let at = sentence.indexOf(word);
  while (at >= 0 && (isLetter(sentence[at - 1]) || isLetter(sentence[at + word.length]))) {
    at = sentence.indexOf(word, at + 1);
  }
  return at;
}

/** The place of the first question without an answer, starting after `from`; -1 when all have one. */
export function nextOpen(questions, from = -1) {
  const after = questions.findIndex((question, index) => index > from && !question.result);
  return after >= 0 ? after : questions.findIndex((question) => !question.result);
}

export function verdictText({ correct }) {
  return correct ? "✓ That's right!" : "Not quite.";
}

/** A sentence of the text in quotes, unless somebody speaks in it and it has its own. */
export function quoted(sentence) {
  return sentence.includes('"') ? sentence : `“${sentence}”`;
}

/** The end of a text. */
export function doneText({ correct, total }) {
  if (correct === total) return `You got all ${total} questions right. Excellent reading!`;
  if (correct * 2 >= total) return `You got ${correct} of ${total} questions right. Well done!`;
  return `You got ${correct} of ${total} questions right. Look at the marked sentences and read the text once more.`;
}

// --- the text in the player's own words, read by the AI ---------------------------------------------

// As in app/engines/reading.py; the backend decides
export const RETELLING_MIN_WORDS = 5;

const MATCH_TEXTS = Object.freeze({
  yes: "✓ That is what the text says.",
  partly: "Partly right.",
  no: "This does not fit the text.",
});

export const matchText = (match) => MATCH_TEXTS[match] ?? MATCH_TEXTS.partly;

/** What is wrong with the player's words before they are sent; null when nothing is. */
export function retellingProblem(text) {
  const words = text.split(/\s+/).filter((part) => /[\p{L}\p{N}]/u.test(part)).length;
  return words < RETELLING_MIN_WORDS ? `Write at least ${RETELLING_MIN_WORDS} words.` : null;
}

export function retellingUnavailableText(problem) {
  return problem === "setup"
    ? "The AI teacher is not set up on this server. Everything else in the reading corner works without it."
    : "The AI teacher is not available right now. Your words are still in the box. Try again in a moment.";
}
