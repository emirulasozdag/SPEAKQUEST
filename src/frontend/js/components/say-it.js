// "Listen" and "Say it" in the correction note (#138): the corrected sentence is read aloud, and
// the player can say it. What the browser heard is compared with the sentence word by word. It is
// no score and nothing is stored or sent to SpeakQuest; a word may also be missing because the
// browser misheard it, and the note under the result says so.
// The comparison is a plain function, tested without a browser (tests/say-it.test.mjs).

import { describeRecognitionError, heardText, listen, listenButton, recognitionClass } from "./voice.js";

// ---------- Comparing words ----------

const SMALL_NUMBERS = [
  "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
  "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen",
];
const TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"];

// The same word written in two ways: neither is a mistake
const SAME_WORD = new Map([
  ["ok", "okay"], ["color", "colour"], ["favorite", "favourite"], ["neighbor", "neighbour"],
  ["neighbors", "neighbours"], ["neighborhood", "neighbourhood"], ["center", "centre"],
  ["theater", "theatre"], ["gray", "grey"], ["traveled", "travelled"], ["traveling", "travelling"],
]);

const NOT_FORMS = new Map([["won't", ["will", "not"]], ["can't", ["can", "not"]], ["cannot", ["can", "not"]], ["shan't", ["shall", "not"]]]);
const ENDINGS = new Map([["'m", "am"], ["'re", "are"], ["'ve", "have"], ["'ll", "will"], ["'d", "would"]]);
// Only here is "'s" surely "is"; after a name it may also be a possessive ("Alex's bag")
const IS_WORDS = new Set(["it", "he", "she", "that", "there", "here", "what", "where", "who", "how"]);

function numberWords(digits) {
  const value = Number(digits);
  // Longer numbers (850, 2026) stay digits, as the browser writes them
  if (value >= 100 || (digits.length > 1 && digits.startsWith("0"))) return [digits];
  if (value < 20) return [SMALL_NUMBERS[value]];
  const rest = value % 10;
  return rest ? [TENS[Math.floor(value / 10)], SMALL_NUMBERS[rest]] : [TENS[value / 10]];
}

// "I'm" and "I am" sound right either way, so both become the same words
function spokenForms(word) {
  if (/^\d+$/.test(word)) return numberWords(word);
  if (NOT_FORMS.has(word)) return NOT_FORMS.get(word);
  if (word === "let's") return ["let", "us"];
  if (word.endsWith("n't")) return [word.slice(0, -3), "not"];
  const cut = word.lastIndexOf("'");
  if (cut > 0) {
    const stem = word.slice(0, cut);
    const ending = word.slice(cut);
    if (ENDINGS.has(ending)) return [stem, ENDINGS.get(ending)];
    if (ending === "'s" && IS_WORDS.has(stem)) return [stem, "is"];
  }
  return [SAME_WORD.get(word) ?? word];
}

// The words of one written piece ("twenty-one," → twenty, one; "£20" → twenty, pounds)
function piecesToWords(piece) {
  const plain = piece
    .toLowerCase()
    .replace(/[’‘]/g, "'")
    .replace(/\b([ap])\.m\b\.?/g, "$1m")
    .replace(/(\d)([ap]m)\b/g, "$1 $2")
    .replace(/\be-mail/g, "email")
    .replace(/(\d),(?=\d{3})/g, "$1")
    .replace(/£(\d+)/g, "$1 pounds");
  const found = plain.match(/[\p{L}\p{N}]+(?:'[\p{L}]+)*/gu) ?? [];
  return found.flatMap(spokenForms);
}

/**
 * Compares what was heard with the sentence to say, in order.
 * Returns { words: [{ text, heard }], extra: [...], complete }: every written word of the sentence
 * and whether it was heard, the words that are not in the sentence, and whether all words were heard.
 */
export function compareSpoken(sentence, spoken) {
  // Punctuation on its own has no words and is not shown as one
  const written = sentence.split(/\s+/).map((text) => ({ text, forms: piecesToWords(text) })).filter((word) => word.forms.length);
  const wanted = written.flatMap((word, index) => word.forms.map((form) => ({ form, index })));
  const said = piecesToWords(spoken);

  // Longest common run of words in the same order: common[i][j] for wanted from i and said from j
  const common = Array.from({ length: wanted.length + 1 }, () => new Array(said.length + 1).fill(0));
  for (let i = wanted.length - 1; i >= 0; i -= 1) {
    for (let j = said.length - 1; j >= 0; j -= 1) {
      common[i][j] = wanted[i].form === said[j]
        ? common[i + 1][j + 1] + 1
        : Math.max(common[i + 1][j], common[i][j + 1]);
    }
  }

  const missed = new Set();
  const extra = [];
  let i = 0;
  let j = 0;
  while (i < wanted.length || j < said.length) {
    if (i < wanted.length && j < said.length && wanted[i].form === said[j]) {
      i += 1;
      j += 1;
    } else if (j === said.length || (i < wanted.length && common[i + 1][j] >= common[i][j + 1])) {
      missed.add(wanted[i].index);
      i += 1;
    } else {
      extra.push(said[j]);
      j += 1;
    }
  }
  return {
    words: written.map(({ text }, index) => ({ text, heard: !missed.has(index) })),
    extra,
    complete: written.length > 0 && missed.size === 0,
  };
}

/** The result in one sentence. */
export function resultText({ words, extra, complete }) {
  if (complete) {
    return extra.length ? "Every word was heard, with a few extra ones." : "Every word was heard. Well done!";
  }
  const heard = words.filter((word) => word.heard).length;
  if (!heard) return "None of the words were heard. Press Listen, then try again.";
  return `${heard} of ${words.length} words were heard. The underlined ones were missing or different.`;
}

// Always under the buttons, so the player knows where their words go before they speak
export const PRACTICE_NOTE = "Just practice: SpeakQuest does not record your voice, and your words are not sent as a reply or saved.";
export const NOT_A_SCORE = "It is not a pronunciation score: the browser can mishear you.";

/** More than one sentence: a pause between them must not end the listening. */
export function hasPauses(sentence) {
  return /[.!?…]["'”’]?\s+\S/.test(sentence.trim());
}

// ---------- The buttons ----------

function paragraph(className, text = "") {
  const line = document.createElement("p");
  line.className = className;
  line.textContent = text;
  return line;
}

function toolButton(label) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "btn btn-sm btn-outline-primary";
  button.textContent = label;
  return button;
}

function youSaid(heard) {
  const line = paragraph("mb-1", "You said: ");
  const words = document.createElement("strong");
  words.textContent = heard;
  line.append(words);
  return line;
}

function resultParts(result, heard) {
  const sentence = paragraph("sq-say-words mb-1", "The sentence: ");
  for (const { text, heard: wasHeard } of result.words) {
    if (wasHeard) {
      sentence.append(text, " ");
      continue;
    }
    const missed = document.createElement("span");
    missed.className = "sq-say-missed";
    missed.textContent = text;
    // The underline alone would be lost on a screen reader
    const note = document.createElement("span");
    note.className = "visually-hidden";
    note.textContent = " (not heard)";
    missed.append(note);
    sentence.append(missed, " ");
  }
  return [
    youSaid(heard),
    // With every word there, the sentence again would say nothing new
    ...(result.complete ? [] : [sentence]),
    paragraph("fw-bold mb-1", resultText(result)),
    paragraph("small text-secondary mb-0", NOT_A_SCORE),
  ];
}

/**
 * The corrected sentence with "Listen" and "Say it", or null where the browser can do neither.
 * Each button is there only when the browser supports it. voice: createSpeaker(); showSentence: false
 * when the note above already shows the whole sentence.
 */
export function sayItTools(sentence, voice, { showSentence = true, scope = globalThis } = {}) {
  const canListen = voice.supported;
  const canSay = Boolean(recognitionClass(scope));
  if (!canListen && !canSay) return null;

  const box = document.createElement("div");
  box.className = "sq-say-it";
  if (showSentence) box.append(paragraph("sq-say-sentence mb-2", sentence));
  const buttons = document.createElement("div");
  buttons.className = "d-flex flex-wrap gap-2";
  box.append(buttons);

  if (canListen) {
    const hear = toolButton("Listen");
    listenButton(hear, voice, sentence, "the correct sentence");
    buttons.append(hear);
  }
  if (!canSay) return box;

  const say = toolButton("Say it");
  say.setAttribute("aria-pressed", "false");
  const output = document.createElement("div");
  output.className = "sq-say-result";
  output.setAttribute("role", "status");
  // The words while the player speaks. Not for screen readers: read aloud, they would be heard again
  // by the microphone. The result below is read when the player has finished.
  const live = paragraph("mb-0 mt-2");
  live.setAttribute("aria-hidden", "true");
  buttons.append(say);
  box.append(paragraph("small text-secondary mt-1 mb-0", PRACTICE_NOTE), live, output);
  let session = null;

  function start() {
    voice.stop();
    let heard = "";
    let problem = null;
    let finished = false;
    const started = listen({
      scope,
      continuous: hasPauses(sentence),
      onStart() {
        say.textContent = "Stop";
        say.setAttribute("aria-pressed", "true");
        output.replaceChildren(paragraph("mb-0", "Listening… say the sentence, then press Stop."));
      },
      onResult(event) {
        const { text, final } = heardText(event);
        if (!text) return;
        heard = text;
        // The words appear while the player speaks, so it is clear that they are heard
        live.textContent = heard;
        // Everything is said: no need to press Stop
        if (final && compareSpoken(sentence, heard).complete) session?.stop();
      },
      onError(code) {
        problem = code;
      },
      onEnd(cancelled) {
        finished = true;
        session = null;
        live.textContent = "";
        say.textContent = "Say it";
        say.setAttribute("aria-pressed", "false");
        if (heard) output.replaceChildren(...resultParts(compareSpoken(sentence, heard), heard));
        else if (cancelled) output.replaceChildren();
        else output.replaceChildren(paragraph("small mb-0", sayProblem(problem)));
      },
    });
    if (!finished) session = started;
  }

  say.addEventListener("click", () => (session ? session.stop() : start()));
  return box;
}

/** Why nothing was heard, with this button's name instead of the microphone's. */
export function sayProblem(code) {
  if (!code || code === "no-speech" || code === "aborted") return "No speech was heard. Press Say it and try again.";
  return describeRecognitionError(code);
}
