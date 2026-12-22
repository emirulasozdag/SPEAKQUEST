// What the Practice page (#177) and its history (#186) both draw: the sentence of a question and
// the correction of an answer.

import { pairsText, sentenceParts } from "./practice.js";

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

/** The pairs of a matching question after it was answered (#185): which are right, and what goes with the others. */
export function pairList(result) {
  const list = document.createElement("ul");
  list.className = "sq-pairs list-unstyled mb-1";
  for (const { item, partner, chosen, correct } of result.pairs) {
    const row = document.createElement("li");
    const mark = textElement("span", correct ? "✓" : "✗", correct ? "sq-outcome-right" : "sq-outcome-wrong");
    mark.setAttribute("aria-hidden", "true");
    row.append(mark, textElement("span", correct ? "Right: " : "Not right: ", "visually-hidden"), ` ${item} · `);
    if (correct) row.append(partner);
    else row.append(textElement("span", chosen ?? "no answer", "sq-wrong"), " → ", textElement("span", partner, "sq-right"));
    list.append(row);
  }
  return list;
}

/** What was wrong with an answer and what is right: "is → are", or the pairs. */
export function correction(result) {
  const { answer, right_answer: right } = result;
  if (result.pairs?.length) {
    const box = document.createElement("div");
    box.append(textElement("p", pairsText(result), "mb-1"), pairList(result));
    return box;
  }
  const change = textElement("p", "", "mb-1");
  change.append(textElement("span", answer, "sq-wrong"), " → ", textElement("span", right, "sq-right"));
  return change;
}
