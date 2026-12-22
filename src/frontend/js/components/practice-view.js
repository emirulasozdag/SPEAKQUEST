// What the Practice page (#177) and its history (#186) both draw: the sentence of a question and
// the correction of an answer.

import { sentenceParts } from "./practice.js";

export function textElement(tag, text, className = "") {
  const element = document.createElement(tag);
  element.className = className;
  element.textContent = text;
  return element;
}

/** The sentence of a question with its gap or its marked words, and the hint after it. */
export function sentenceNodes(exercise) {
  const nodes = sentenceParts(exercise).map((part) => {
    if (part.kind === "text") return document.createTextNode(part.text);
    if (part.kind === "mistake") return textElement("mark", part.text, "sq-pencil");
    const gap = textElement("span", "", "sq-gap");
    gap.append(textElement("span", "(gap)", "visually-hidden"));
    return gap;
  });
  if (exercise.hint) nodes.push(document.createTextNode(" "), textElement("span", exercise.hint, "sq-gap-hint"));
  return nodes;
}

/** "is → are": a wrong answer and the right one. */
export function correction({ answer, right_answer: right }) {
  const change = textElement("p", "", "mb-1");
  change.append(textElement("span", answer, "sq-wrong"), " → ", textElement("span", right, "sq-right"));
  return change;
}
