// One conversation's lines, shared by the quest dialogue and the free chat (#139): the NPC's
// bubble with Listen and Help, the player's line with red-pencil marks, and the feedback under it.
// Everything shown comes from the API.

import { getLineHelp } from "../api.js";
import { explanationNote } from "./explanation.js";
import { lineHelp } from "./line-help.js";
import { correctedSentence, markMistakes } from "./notebook.js";
import { ruleButton } from "./rule-card.js";
import { skillLabel } from "./skills.js";

let feedbackCount = 0;

// npcName(): the NPC's name, or null while it is not known; portrait(): a new <img> of the NPC;
// voice: createSpeaker(); isFinished(): the conversation takes no more messages;
// onRewrite(sentence): "Write it correctly" was pressed with the corrected sentence.
export function conversationView({ npcName, portrait, voice, isFinished, onRewrite }) {
  // Whether this conversation has already shown a correction: only its first one starts open (#120)
  let correctionShown = false;

  // message: the stored line ({ id, helps }) when there is one, so the player can ask for help with it
  function npcBubble(text, message = null) {
    const row = document.createElement("div");
    row.className = "sq-bubble-row";
    const picture = portrait();
    const bubble = document.createElement("div");
    bubble.className = "sq-bubble sq-bubble-npc";
    const speaker = document.createElement("p");
    speaker.className = "sq-speaker";
    speaker.textContent = npcName() ?? "Character";
    const line = document.createElement("p");
    line.className = "mb-0";
    line.textContent = text;
    bubble.append(speaker, line);
    const tools = document.createElement("div");
    tools.className = "sq-line-tools";
    if (voice.supported) {
      // Each line can be heard again, whether or not "Read replies aloud" is on
      const listen = document.createElement("button");
      listen.type = "button";
      listen.className = "btn btn-link btn-sm p-0 sq-listen";
      listen.textContent = "Listen";
      listen.setAttribute("aria-label", `Listen to ${speaker.textContent}'s line`);
      listen.addEventListener("click", () => voice.speak(text));
      tools.append(listen);
    }
    if (message?.id) {
      // Not understood? The line more simply or in Turkish (#137); changes nothing in the game
      tools.append(lineHelp(message.id, message.helps, speaker.textContent, getLineHelp));
    }
    if (tools.childElementCount) bubble.append(tools);
    row.append(picture, bubble);
    return row;
  }

  // The player's own line, written in pen. Each mistake the AI found is underlined in red pencil;
  // its correction is written above it when the player opens the corrections (feedbackBlock).
  function playerBubble(text, corrections = []) {
    const bubble = document.createElement("div");
    bubble.className = "sq-bubble sq-bubble-player";
    const line = document.createElement("p");
    line.className = "mb-0";
    for (const part of markMistakes(text, corrections)) {
      if (!part.fix) {
        line.append(part.text);
        continue;
      }
      const mark = document.createElement("span");
      mark.className = "sq-pencil";
      mark.textContent = part.text;
      // Screen readers get the correction from the list, not twice
      const fix = document.createElement("span");
      fix.className = "sq-pencil-fix";
      fix.setAttribute("aria-hidden", "true");
      fix.textContent = part.fix.corrected;
      mark.append(fix);
      line.append(mark);
      bubble.classList.add("has-marks");
    }
    bubble.append(line);
    return bubble;
  }

  // Whether the NPC understood the player is shown apart from grammar: a message can be
  // understood and still contain mistakes.
  function communicationNote(success) {
    const note = document.createElement("p");
    note.className = `sq-comm ${success ? "is-understood" : "is-missed"} mb-0`;
    const name = npcName() ?? "The character";
    note.textContent = success
      ? `✓ ${name} understood you.`
      : `✗ ${name} did not fully understand.`;
    return note;
  }

  const UNCLEAR_FALLBACK = "Try saying it another way, in one short and complete sentence.";

  function feedbackLine(className, text) {
    const line = document.createElement("p");
    line.className = `${className} mb-0`;
    line.textContent = text;
    return line;
  }

  // What the AI said about the message: its comment (or, when the NPC did not understand, why and an
  // example) and the skills that were used well (#120)
  function teacherNotes(message) {
    const notes = [];
    const comment = message.feedback || (message.communication_success ? "" : UNCLEAR_FALLBACK);
    if (comment) notes.push(feedbackLine("sq-feedback", comment));
    if (message.correctly_used.length) {
      notes.push(feedbackLine("sq-well-used", `Well used: ${message.correctly_used.map(skillLabel).join(", ")}`));
    }
    return notes;
  }

  function correctionItem(fix) {
    const item = document.createElement("li");
    item.className = "sq-fix-item";
    const category = document.createElement("span");
    category.className = "small text-secondary d-block";
    category.textContent = skillLabel(fix.category);
    const change = document.createElement("span");
    change.className = "d-block";
    const wrong = document.createElement("span");
    wrong.className = "sq-wrong";
    wrong.textContent = fix.original;
    const right = document.createElement("span");
    right.className = "sq-right";
    right.textContent = fix.corrected;
    change.append(wrong, " → ", right);
    // The skill's short rule with two examples (#121)
    item.append(
      category,
      change,
      explanationNote(fix.explanation, undefined, fix.explanation_language),
      ruleButton(fix.category),
    );
    return item;
  }

  function correctionList(corrections, label) {
    const list = document.createElement("ul");
    list.className = "list-unstyled mb-0";
    list.setAttribute("aria-label", label);
    list.append(...corrections.map(correctionItem));
    return list;
  }

  // What is shown under the player's line. A badge opens the corrections: the first ones of a
  // conversation start open, so the player learns where they are (#120), and the later ones closed, so
  // the story is not interrupted (#32). The button is keyboard operable and announces its state.
  function feedbackBlock(message, corrections, line) {
    const box = document.createElement("div");
    box.className = "sq-turn-feedback";
    if (message.practice) box.append(feedbackLine("sq-practice-note", "Practice · not counted in your scores"));
    box.append(communicationNote(message.communication_success), ...teacherNotes(message));
    if (!corrections.length) return box;

    const panelId = `corrections-${(feedbackCount += 1)}`;
    const count = corrections.length;
    const label = count === 1 ? "1 correction" : `${count} corrections`;
    const toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = "sq-correction-badge";
    toggle.setAttribute("aria-controls", panelId);
    toggle.textContent = label;
    const panel = document.createElement("div");
    panel.id = panelId;
    panel.className = "sq-margin-note";
    panel.append(correctionList(corrections, label));

    // Practice: the whole line, corrected, goes back into the reply box to be written again
    const corrected = correctedSentence(line.dataset.text, corrections);
    if (corrected && !isFinished()) {
      const rewrite = document.createElement("button");
      rewrite.type = "button";
      rewrite.className = "sq-rewrite";
      // The visible words are the button's name; the sentence lands in the reply box, which is focused
      rewrite.textContent = "Write it correctly";
      rewrite.addEventListener("click", () => onRewrite(corrected));
      panel.append(rewrite);
    }

    function setOpen(open) {
      toggle.setAttribute("aria-expanded", String(open));
      panel.hidden = !open;
      // The red pencil writes the corrections above the player's own words
      line.classList.toggle("is-revealed", open);
    }
    toggle.addEventListener("click", () => setOpen(toggle.getAttribute("aria-expanded") !== "true"));
    setOpen(!correctionShown);
    correctionShown = true;
    box.append(toggle, panel);
    return box;
  }

  function playerLine(text, corrections) {
    const bubble = playerBubble(text, corrections);
    // The plain text, for the corrected sentence (the bubble's own text also holds the corrections)
    bubble.dataset.text = text;
    return bubble;
  }

  return { npcBubble, playerBubble, playerLine, feedbackBlock, communicationNote, correctionList };
}
