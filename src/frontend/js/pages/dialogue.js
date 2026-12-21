// Dialogue page: the conversation with the NPC of a quest, language feedback and quest completion.
// Replies, feedback, goals and XP all come from the API; the browser only shows them.

import {
  ApiError,
  completeQuest,
  getActiveQuest,
  getDialogueHistory,
  getDialogueSummary,
  getLineHelp,
  getLocations,
  getQuests,
  startQuest,
  handleApiError,
  sendDialogueMessage,
} from "../api.js";
import { announceBadges } from "../components/badges.js";
import { showDecisions } from "../components/decisions.js";
import { decisionPanelVisible, reactionParts } from "../components/story-view.js";
import { clearDraft, loadDraft, saveDraft } from "../components/draft.js";
import { createDictation, createSpeaker } from "../components/voice.js";
import { explanationNote } from "../components/explanation.js";
import { reducedMotion, wordCard } from "../components/word-card.js";
import { ruleButton } from "../components/rule-card.js";
import { lineHelp } from "../components/line-help.js";
import { showAlert } from "../components/form.js";
import { ACTION } from "../components/actions.js";
import { nextStep, showCelebration } from "../components/celebration.js";
import { hasSeenGuide, markGuideSeen, openGuide } from "../components/guide.js";
import { ENDING_PAGE, chapterName, dialogueUrl, portraitUrl } from "../components/quests.js";
import {
  correctedSentence,
  isPractice,
  markMistakes,
  nextGoal,
  sentenceStarters,
  starterText,
} from "../components/notebook.js";
import { skillLabel } from "../components/skills.js";
import { aiUnavailableText } from "../components/status.js";
import { getSession } from "../state.js";

const loading = document.querySelector("#dialogue-loading");
const alertBox = document.querySelector("#dialogue-alert");
const emptyBox = document.querySelector("#dialogue-empty");
const content = document.querySelector("#dialogue-content");
const conversation = document.querySelector("#conversation");
const pendingBox = document.querySelector("#pending-turn");
const typingStatus = document.querySelector("#typing-status");
const form = document.querySelector("#message-form");
const input = document.querySelector("#player-message");
const counter = document.querySelector("#message-count");
const sendButton = document.querySelector("#send-button");
const retryBox = document.querySelector("#retry-box");
const completeBox = document.querySelector("#complete-box");
const completeButton = document.querySelector("#complete-button");
const resultBox = document.querySelector("#result-box");
const questCall = document.querySelector("#quest-call");
const questCallText = document.querySelector("#quest-call-text");
const questCallButton = document.querySelector("#quest-call-button");
const celebration = document.querySelector("#celebration");
const guide = document.querySelector("#guide");
const guideOpen = document.querySelector("#guide-open");

const state = {
  quest: null,
  npc: null,
  place: null,
  sending: false,
  finished: false,
  objectives: [],
  // How many story decisions the quest has, and how many are not made yet; "Complete quest"
  // waits for them, and the panel shows once a goal is met (#123)
  decisions: 0,
  openDecisions: 0,
  // The decisions could not be loaded: the panel says so, and "Complete quest" stays hidden
  decisionsFailed: false,
  // The corrected sentence "Write it correctly" put in the reply box, until a message is sent
  practiceSentence: null,
  // Whether this conversation has already shown a correction: only its first one starts open (#120)
  correctionShown: false,
};

// Whose drafts this page reads and writes, also after the session has ended
const playerId = getSession().userId;

// Read-aloud for NPC lines; off by default, settings kept in this browser only
const voice = createSpeaker();

function showEmpty(message) {
  document.querySelector("#dialogue-empty-text").textContent = message;
  emptyBox.hidden = false;
  content.hidden = true;
}

function scrollToLatest() {
  conversation.lastElementChild?.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

// message: the stored line ({ id, helps }) when there is one, so the player can ask for help with it
function npcBubble(text, message = null) {
  const row = document.createElement("div");
  row.className = "sq-bubble-row";
  const portrait = npcPortrait();
  const bubble = document.createElement("div");
  bubble.className = "sq-bubble sq-bubble-npc";
  const speaker = document.createElement("p");
  speaker.className = "sq-speaker";
  speaker.textContent = state.npc?.name ?? "Character";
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
  row.append(portrait, bubble);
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
  const name = state.npc?.name ?? "The character";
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

let feedbackCount = 0;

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
  if (corrected && !state.finished) {
    const rewrite = document.createElement("button");
    rewrite.type = "button";
    rewrite.className = "sq-rewrite";
    // The visible words are the button's name; the sentence lands in the reply box, which is focused
    rewrite.textContent = "Write it correctly";
    rewrite.addEventListener("click", () => {
      input.value = corrected;
      state.practiceSentence = corrected;
      replyChanged();
      input.focus();
    });
    panel.append(rewrite);
  }

  function setOpen(open) {
    toggle.setAttribute("aria-expanded", String(open));
    panel.hidden = !open;
    // The red pencil writes the corrections above the player's own words
    line.classList.toggle("is-revealed", open);
  }
  toggle.addEventListener("click", () => setOpen(toggle.getAttribute("aria-expanded") !== "true"));
  setOpen(!state.correctionShown);
  state.correctionShown = true;
  box.append(toggle, panel);
  return box;
}

function playerLine(text, corrections) {
  const bubble = playerBubble(text, corrections);
  // The plain text, for the corrected sentence (the bubble's own text also holds the corrections)
  bubble.dataset.text = text;
  return bubble;
}

// A reply slower than this is still normal (the AI has up to 30 seconds), so the page says so
const SLOW_REPLY_MS = 8000;
let slowTimer;

function npcPortrait() {
  const portrait = document.createElement("img");
  portrait.className = `sq-portrait sq-portrait-sm sq-${state.quest.location_slug}`;
  portrait.src = portraitUrl(state.quest.npc_slug);
  portrait.alt = "";
  return portrait;
}

// The player's line and "Alex is writing…" while the answer is on its way. Only a preview: it is
// removed whatever the answer is, so nothing the server has not confirmed stays in the conversation.
function showPending(text) {
  const name = state.npc?.name ?? "Character";
  const row = document.createElement("div");
  row.className = "sq-bubble-row";
  // Screen readers hear it once, from the status line
  row.setAttribute("aria-hidden", "true");
  const bubble = document.createElement("div");
  bubble.className = "sq-bubble sq-bubble-npc sq-typing";
  const words = document.createElement("span");
  words.textContent = `${name} is writing…`;
  const dots = document.createElement("span");
  dots.className = "sq-typing-dots";
  dots.append(...[1, 2, 3].map(() => document.createElement("span")));
  bubble.append(words, dots);
  row.append(npcPortrait(), bubble);

  pendingBox.replaceChildren(playerBubble(text), row);
  pendingBox.hidden = false;
  typingStatus.textContent = `${name} is writing…`;
  slowTimer = window.setTimeout(() => {
    words.textContent = `Still thinking… ${name} sometimes needs a little longer.`;
  }, SLOW_REPLY_MS);
  pendingBox.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

function clearPending() {
  window.clearTimeout(slowTimer);
  pendingBox.hidden = true;
  pendingBox.replaceChildren();
  typingStatus.textContent = "";
}

function addTurn(turn) {
  const line = playerLine(turn.player_message.text, turn.corrections);
  conversation.append(line);
  conversation.append(feedbackBlock(turn.player_message, turn.corrections, line));
  conversation.append(npcBubble(turn.npc_reply, turn.npc_message));
  const reaction = reactionLine(turn.story_action);
  if (reaction) conversation.append(reaction);
  scrollToLatest();
  if (voice.settings.autoRead) voice.speak(turn.npc_reply);
  helpWhenUnclear(turn.communication_success);
}

function showHistory(messages) {
  for (const message of messages) {
    if (message.role === "npc") {
      conversation.append(npcBubble(message.text, message));
      continue;
    }
    const line = playerLine(message.text, message.corrections ?? []);
    conversation.append(line);
    if (message.communication_success !== null) {
      conversation.append(feedbackBlock(message, message.corrections, line));
    }
  }
  const last = messages.findLast((message) => message.role === "player");
  if (last) helpWhenUnclear(last.communication_success !== false);
  scrollToLatest();
}

// newlyMet: the goals the last message met for the first time; their tick is drawn in once
function showObjectives(objectives, newlyMet = []) {
  const list = document.querySelector("#objective-list");
  list.replaceChildren();
  for (const objective of objectives) {
    const item = document.createElement("li");
    item.className = `sq-goal ${objective.met ? "is-met" : ""} ${newlyMet.includes(objective.id) ? "is-new" : ""}`;
    const mark = document.createElement("span");
    mark.className = "sq-goal-mark";
    mark.setAttribute("aria-hidden", "true");
    mark.textContent = objective.met ? "✓" : "○";
    const text = document.createElement("span");
    text.textContent = objective.description;
    const status = document.createElement("span");
    status.className = "visually-hidden";
    status.textContent = objective.met ? " (done)" : " (not done yet)";
    item.append(mark, text, status);
    list.append(item);
  }

  const done = objectives.filter((objective) => objective.met).length;
  const bar = document.querySelector("#objective-bar");
  bar.setAttribute("aria-valuenow", String(done));
  bar.setAttribute("aria-valuemax", String(objectives.length));
  bar.firstElementChild.style.width = `${objectives.length ? (done / objectives.length) * 100 : 0}%`;
  document.querySelector("#objective-text").textContent = `${done} of ${objectives.length} goals done`;
  state.objectives = objectives;
  const allDone = !state.finished && objectives.length > 0 && done === objectives.length;
  // A quest cannot be completed with a decision left open, so point to the choice instead. While
  // the decisions are not loaded it is not known whether one is open.
  completeBox.hidden = !allDone || state.openDecisions > 0 || state.decisionsFailed;
  document.querySelector("#decision-note").hidden = !allDone || state.openDecisions === 0;
  // Both ways to finish (here and next to the reply box) wait for the choices to be loaded
  updateQuestCall(allDone && !state.decisionsFailed);
  updateHint();
  updateDecisionPanel();
}

function updateDecisionPanel() {
  document.querySelector("#decision-panel").hidden = !decisionPanelVisible({
    failed: state.decisionsFailed,
    decisions: state.decisions,
    chosen: state.decisions - state.openDecisions,
    goalsMet: state.objectives.filter((objective) => objective.met).length,
    finished: state.finished || state.quest?.status === "completed",
  });
}

// What the NPC did after the player's message ("Alex smiles. +2 trust"), under the reply (#123)
function reactionLine(storyAction) {
  const parts = reactionParts(storyAction);
  if (!parts) return null;
  const line = document.createElement("p");
  line.className = "sq-reaction";
  line.textContent = parts.text;
  if (parts.trust) {
    const trust = document.createElement("span");
    trust.className = "sq-reaction-trust";
    trust.textContent = parts.trust;
    // A real space, so the line reads (and is copied) as "Alex smiles. +2 trust"
    line.append(" ", trust);
  }
  return line;
}

// "Your choice" and "Complete quest" are in the left column, far from the reply box in a long
// conversation or on a phone, so the next step is also shown where the player writes (#119)
function updateQuestCall(allDone) {
  questCall.hidden = !allDone;
  if (!allDone) return;
  const choosing = state.openDecisions > 0;
  questCallText.textContent = choosing
    ? "All goals are done. Make your choice to finish the quest."
    : "All goals are done. Finish the quest to collect your XP.";
  questCallButton.textContent = choosing ? ACTION.makeChoice : ACTION.completeQuest;
}

function onQuestCall() {
  if (state.openDecisions > 0) {
    const panel = document.querySelector("#decision-panel");
    panel.scrollIntoView({ behavior: reducedMotion() ? "auto" : "smooth", block: "center" });
    panel.querySelector("button")?.focus({ preventScroll: true });
  } else {
    finishQuest();
  }
}


// The quest's London and British English notes (#27) as word cards; hidden when it has none
function showCultureNotes(notes) {
  const list = document.querySelector("#culture-list");
  list.replaceChildren(...notes.map(wordCard));
  document.querySelector("#culture-panel").hidden = notes.length === 0;
}

// ---------- Hints: the next goal and a few ways to start a sentence ----------

const hintButton = document.querySelector("#hint-button");
const hintPanel = document.querySelector("#hint-panel");

function updateHint() {
  const goal = nextGoal(state.objectives);
  document.querySelector("#hint-goal").textContent = goal
    ? `Next goal: ${goal.description}`
    : "Every goal is done. Say goodbye, or finish the quest.";
}

function showHintStarters(skills) {
  const box = document.querySelector("#hint-starters");
  box.replaceChildren(
    ...sentenceStarters(skills).map((starter) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "sq-starter";
      button.textContent = starter;
      button.addEventListener("click", () => {
        // Start the reply with it, keeping what the player already wrote after it
        const start = starterText(starter);
        input.value = input.value.trim() ? `${input.value.trimEnd()} ${start}` : start;
        replyChanged();
        input.focus();
        input.setSelectionRange(input.value.length, input.value.length);
      });
      return button;
    }),
  );
}

let hintOpenedByGame = false;

function setHint(open) {
  hintButton.setAttribute("aria-expanded", String(open));
  hintPanel.hidden = !open;
  hintButton.textContent = open ? "Hide the hint" : "Stuck? Get a hint";
  hintOpenedByGame = false;
}

hintButton.addEventListener("click", () => setHint(hintButton.getAttribute("aria-expanded") !== "true"));

// A message the NPC did not understand opens the hint by itself (#120); the next one that is
// understood closes it again, unless the player opened it
function helpWhenUnclear(understood) {
  if (!understood && hintPanel.hidden) {
    setHint(true);
    hintOpenedByGame = true;
  } else if (understood && hintOpenedByGame) {
    setHint(false);
  }
}

// Goals are verified by the backend, so they are fetched again after each message.
async function refreshObjectives() {
  try {
    const active = await getActiveQuest();
    if (active && active.id === state.quest.id) showObjectives(active.objectives);
  } catch {
    // The conversation itself worked; the goal list updates on the next message
  }
}

function lockConversation(note) {
  state.finished = true;
  input.disabled = true;
  sendButton.disabled = true;
  document.querySelector("#voice-button").disabled = true;
  input.placeholder = note;
  completeBox.hidden = true;
  questCall.hidden = true;
  // What was chosen stays readable on a finished page
  updateDecisionPanel();
  hintButton.hidden = true;
  hintPanel.hidden = true;
  // A finished page cannot be written on again
  document.querySelectorAll(".sq-rewrite").forEach((button) => button.remove());
}

function setSending(sending) {
  state.sending = sending;
  sendButton.disabled = sending;
  sendButton.textContent = sending ? "Sending…" : "Send";
  sendButton.setAttribute("aria-busy", String(sending));
  input.readOnly = sending;
  document.querySelector("#voice-button").disabled = sending || state.finished;
  document.querySelector("#retry-button").disabled = sending;
  // These write into the reply box, which is cleared when the answer arrives
  document.querySelectorAll(".sq-rewrite, .sq-starter").forEach((button) => (button.disabled = sending));
}

async function sendCurrentMessage() {
  const message = input.value.trim();
  if (state.sending || state.finished) return;
  if (!message) {
    showAlert(alertBox, "Write a message first.", "warning");
    input.focus();
    return;
  }

  alertBox.hidden = true;
  retryBox.hidden = true;
  setSending(true);
  dictation.stop();
  keepDraft(true);
  showPending(message);
  try {
    const turn = await sendDialogueMessage(message, isPractice(message, state.practiceSentence));
    clearPending();
    if (turn.status === "ai_unavailable") {
      // Nothing was saved, so the text stays in the box and can be sent again
      keepDraft();
      document.querySelector("#retry-text").textContent = aiUnavailableText(turn.ai_problem);
      // Sending again cannot help while the server's AI settings are wrong (#105)
      document.querySelector("#retry-button").hidden = turn.ai_problem === "setup";
      retryBox.hidden = false;
      // Waiting scrolled up to the pending line, so bring what happened into view
      retryBox.scrollIntoView({ block: "nearest", behavior: "smooth" });
      return;
    }
    input.value = "";
    state.practiceSentence = null;
    replyChanged();
    addTurn(turn);
    // The reply already carries every goal with its state, so no second request is needed
    showObjectives(turn.objectives, turn.newly_met);
    announceBadges(turn.badges_earned);
  } catch (error) {
    clearPending();
    // Without an answer (status 0) the server may still have the message; a refusal means it has not
    if (error instanceof ApiError && error.status !== 0) keepDraft();
    if (error instanceof ApiError && error.status !== 0 && error.status !== 401) {
      showAlert(alertBox, error.message, "danger");
      alertBox.scrollIntoView({ block: "nearest", behavior: "smooth" });
      if (error.status === 409) lockConversation("This quest is not active.");
    } else {
      handleApiError(error);
      form.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }
  } finally {
    setSending(false);
    // Without preventScroll, pressing Send would jump back to the reply box and hide the answer
    if (!state.finished) input.focus({ preventScroll: true });
  }
}

function updateCounter() {
  counter.textContent = `${input.value.length} / ${input.maxLength}`;
}

// Every change of the reply box, typed or put there by the page, is kept as the quest's draft (#130)
function replyChanged() {
  updateCounter();
  keepDraft();
}

// sent: the text is on its way to the server
function keepDraft(sent = false) {
  if (state.quest && !state.finished) {
    saveDraft(playerId, state.quest.id, { text: input.value, practice: state.practiceSentence, sent });
  }
}

// Puts the unsent reply back. A page left while the answer was on its way still holds the text of a
// message the server did get; that one is not offered again.
function restoreDraft(messages) {
  const draft = loadDraft(playerId, state.quest.id);
  if (!draft) return;
  const last = messages.findLast((message) => message.role === "player");
  if (draft.sent && last?.text === draft.text.trim()) {
    clearDraft(playerId, state.quest.id);
    return;
  }
  input.value = draft.text;
  state.practiceSentence = draft.practice;
  updateCounter();
}

// The end-of-quest summary comes from stored data (GET /dialogue/summary), so it is the same after
// a reload. If it cannot be loaded the quest is still complete and the rest of the page works.
async function showSummary() {
  const panel = document.querySelector("#summary-panel");
  const body = document.querySelector("#summary-body");
  try {
    const summary = await getDialogueSummary(state.quest.id);
    body.replaceChildren();

    const understood = document.createElement("p");
    understood.className = "mb-2";
    understood.textContent = summary.messages_sent
      ? `${state.npc?.name ?? "The character"} understood ${summary.understood} of your ${summary.messages_sent} messages.`
      : "You finished this quest without sending any messages.";
    const xp = document.createElement("p");
    xp.className = "mb-3 fw-bold";
    xp.textContent = `XP earned: +${state.quest.reward_xp}`;
    body.append(understood, xp);

    if (!summary.mistakes) {
      const clean = document.createElement("p");
      clean.className = "sq-right mb-0";
      clean.textContent = "No grammar mistakes. Great work!";
      body.append(clean);
    } else {
      const top = document.createElement("p");
      top.className = "mb-2";
      top.textContent = `Most common mistake: ${skillLabel(summary.top_category)} (${summary.mistakes} in total).`;
      const heading = document.createElement("h3");
      heading.className = "h6";
      heading.textContent = summary.examples.length === 1 ? "Example correction" : "Example corrections";
      body.append(top, heading, correctionList(summary.examples, "Example corrections"));
    }
    panel.hidden = false;
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return handleApiError(error);
    body.textContent = "Your summary could not be loaded.";
    panel.hidden = false;
  }
}

// The celebration window over the finished page (#119). Where the browser has no <dialog>, the
// result text above and the badge toast are the celebration.
async function celebrate(done) {
  let recommended = null;
  if (!done.ending) {
    try {
      recommended = (await getQuests()).find((quest) => quest.recommended) ?? null;
    } catch {
      // Without the suggestion the button leads to the dashboard
    }
  }
  const shown = showCelebration(celebration, done, nextStep(done, recommended), {
    reduced: reducedMotion(),
    onNext: goOn,
  });
  if (!shown) announceBadges(done.badges_earned);
}

async function goOn(next, button) {
  if (next.kind === "ending") {
    window.location.assign(ENDING_PAGE);
    return;
  }
  if (next.kind === "dashboard") {
    window.location.assign("/pages/dashboard.html");
    return;
  }
  button.disabled = true;
  button.textContent = "Starting…";
  try {
    const started = await startQuest(next.questId);
    window.location.assign(dialogueUrl(started.id));
  } catch (error) {
    // For example, the quest was started in another tab: the dashboard shows where things stand
    if (error instanceof ApiError && error.status === 409) window.location.assign("/pages/dashboard.html");
    else handleApiError(error);
  }
}

async function finishQuest() {
  // The server refuses a quest with an open choice anyway; do not even ask while one may be open
  if (state.decisionsFailed || state.openDecisions > 0) return;
  completeButton.disabled = true;
  completeButton.textContent = "Completing…";
  questCallButton.disabled = true;
  questCallButton.textContent = "Completing…";
  try {
    const done = await completeQuest(state.quest.id);
    lockConversation("This quest is complete.");
    clearDraft(playerId, state.quest.id);
    resultBox.replaceChildren();
    const title = document.createElement("p");
    title.className = "fw-bold mb-1";
    title.textContent = `Quest complete! +${done.xp_gained} XP`;
    const total = document.createElement("p");
    total.className = "small mb-2";
    total.textContent = done.leveled_up
      ? `Level up! You are now level ${done.level} with ${done.xp} XP.`
      : `You now have ${done.xp} XP (level ${done.level}).`;
    const link = document.createElement("a");
    link.className = "btn btn-sm btn-outline-primary";
    link.href = "/pages/dashboard.html";
    link.textContent = ACTION.backToDashboard;
    resultBox.append(title, total);
    if (done.ending) {
      // This was the last quest the story allows: show how it ended
      const ending = document.createElement("div");
      ending.className = "sq-ending mb-2";
      ending.innerHTML = '<p class="small text-secondary mb-1">The end</p><p class="fw-bold mb-1"></p><p class="small mb-0"></p>';
      ending.querySelector(".fw-bold").textContent = done.ending.title;
      ending.querySelector(".small.mb-0").textContent = done.ending.summary;
      resultBox.append(ending);
      // The ending screen replaces the dashboard as the next step
      link.href = ENDING_PAGE;
      link.textContent = ACTION.seeEnding;
    }
    if (done.unlocked_quests?.length) {
      const unlocked = document.createElement("p");
      unlocked.className = "small mb-2";
      unlocked.textContent = `New quest unlocked: ${done.unlocked_quests.map((quest) => quest.title).join(", ")}.`;
      resultBox.append(unlocked);
    }
    if (done.badges_earned?.length) {
      const badges = document.createElement("p");
      badges.className = "small mb-2";
      badges.textContent = `New badge: ${done.badges_earned.map((badge) => badge.title).join(", ")}.`;
      resultBox.append(badges);
    }
    resultBox.append(link);
    resultBox.hidden = false;
    // The result is in the left column: bring it into view wherever the player clicked (#119)
    resultBox.scrollIntoView({ behavior: reducedMotion() ? "auto" : "smooth", block: "center" });
    await showSummary();
    await celebrate(done);
  } catch (error) {
    completeButton.disabled = false;
    completeButton.textContent = ACTION.completeQuest;
    questCallButton.disabled = false;
    questCallButton.textContent = ACTION.completeQuest;
    if (error instanceof ApiError && error.status === 409) {
      showAlert(alertBox, error.message, "warning");
      await refreshObjectives();
    } else {
      handleApiError(error);
    }
  }
}

async function loadDialogue() {
  try {
    const requested = Number(new URLSearchParams(window.location.search).get("quest"));
    const [quests, active, locations] = await Promise.all([getQuests(), getActiveQuest(), getLocations()]);

    const questId = requested || active?.id;
    const summary = quests.find((quest) => quest.id === questId);
    if (!questId || !summary) {
      showEmpty(
        requested
          ? "That quest does not exist."
          : "You have no active quest right now. Pick a place on the city map to start one.",
      );
      return;
    }
    if (summary.status === "locked" || summary.status === "available") {
      showEmpty(`"${summary.title}" has not been started yet. Start it from the city map.`);
      return;
    }

    const isActive = summary.status === "active";
    state.quest = isActive ? active : summary;
    state.place = locations.find((place) => place.slug === summary.location_slug);
    state.npc = state.place?.npcs.find((npc) => npc.slug === summary.npc_slug) ?? null;
    const history = await getDialogueHistory(summary.id);

    document.title = `${summary.title} – SpeakQuest`;
    document.querySelector("#quest-title").textContent = summary.title;
    document.querySelector("#quest-chapter").textContent = chapterName(summary);
    // The place's colour runs through the whole book: lines, cards, the scene's frame
    content.classList.add(`sq-${summary.location_slug}`);
    showHintStarters(summary.target_skills ?? []);
    showCultureNotes(summary.culture_notes ?? []);
    document.querySelector("#quest-panel").classList.add(`sq-${summary.location_slug}`);
    document.querySelector("#scene-bg").src = `/assets/scenes/${summary.location_slug}.svg`;
    document.querySelector("#scene").classList.add(`sq-${summary.location_slug}`);
    document.querySelector("#scene-portrait").src = portraitUrl(summary.npc_slug);
    document.querySelector("#scene-name").textContent = state.npc?.name ?? "";
    document.querySelector("#scene-role").textContent =
      [state.npc?.role, state.place?.name].filter(Boolean).join(" · ");

    showHistory(history.messages);
    const decisionPanel = document.querySelector("#decision-panel");
    const useDecisions = (decisions) => {
      state.decisionsFailed = decisions.failed;
      state.decisions = decisions.total;
      state.openDecisions = decisions.open;
      // After "Try again" the goals decide again whether "Complete quest" may show
      if (state.objectives.length) showObjectives(state.objectives);
      updateDecisionPanel();
    };
    useDecisions(await showDecisions(decisionPanel, summary.id, useDecisions));
    decisionPanel.addEventListener("decision-made", () => {
      state.openDecisions = Math.max(0, state.openDecisions - 1);
      showObjectives(state.objectives);
    });
    if (isActive) {
      showObjectives(active.objectives);
      restoreDraft(history.messages);
      // The player's first conversation: the short guide opens by itself, once (#119)
      if (!hasSeenGuide(playerId)) {
        markGuideSeen(playerId);
        openGuide(guide, { focus: false });
      }
    } else {
      clearDraft(playerId, summary.id);
      document.querySelector("#objective-list").replaceChildren();
      document.querySelector("#objective-bar").hidden = true;
      document.querySelector("#objective-text").textContent = "You completed this quest.";
      lockConversation("This quest is complete.");
      await showSummary();
    }
    content.hidden = false;
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      showEmpty("This conversation could not be found. Start a quest from the city map.");
    } else {
      showAlert(alertBox, "Your conversation could not be loaded. Refresh the page to try again.");
      handleApiError(error);
    }
  } finally {
    loading.hidden = true;
  }
}

// ---------- Voice (#28) ----------

function setupVoicePanel() {
  const panel = document.querySelector("#voice-panel");
  if (!voice.supported) return;
  const auto = document.querySelector("#voice-auto");
  const select = document.querySelector("#voice-select");
  const rate = document.querySelector("#voice-rate");
  const rateValue = document.querySelector("#voice-rate-value");

  function fillVoices() {
    const voices = voice.voices();
    select.replaceChildren(
      ...voices.map((item) => {
        const option = document.createElement("option");
        option.value = item.voiceURI;
        option.textContent = `${item.name} (${item.lang})`;
        option.selected = item.voiceURI === voice.settings.voiceURI;
        return option;
      }),
    );
    select.disabled = voices.length === 0;
    if (!voices.length) select.append(new Option("Your browser's default voice", ""));
  }

  auto.checked = voice.settings.autoRead;
  rate.value = String(voice.settings.rate);
  rateValue.textContent = `${voice.settings.rate.toFixed(1)}×`;
  fillVoices();
  // Browsers load their voice list a little later
  window.speechSynthesis.addEventListener?.("voiceschanged", fillVoices);

  auto.addEventListener("change", () => {
    voice.update({ autoRead: auto.checked });
    if (!auto.checked) voice.stop();
  });
  select.addEventListener("change", () => voice.update({ voiceURI: select.value || null }));
  rate.addEventListener("input", () => {
    const { rate: value } = voice.update({ rate: Number(rate.value) });
    rateValue.textContent = `${value.toFixed(1)}×`;
  });
  document.querySelector("#voice-test").addEventListener("click", () => {
    voice.speak("Hello! This is how the characters will sound.");
  });
  panel.hidden = false;
}

const dictation = createDictation({
  button: document.querySelector("#voice-button"),
  input,
  status: document.querySelector("#voice-status"),
  onChange: replyChanged,
});
setupVoicePanel();
// Reading or listening never continues on another page
window.addEventListener("pagehide", () => {
  voice.stop();
  dictation.stop();
});

form.addEventListener("submit", (event) => {
  event.preventDefault();
  sendCurrentMessage();
});

// Enter sends; Shift+Enter adds a new line. isComposing keeps IME input (accents, etc.) working.
input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    sendCurrentMessage();
  }
});
input.addEventListener("input", replyChanged);
document.querySelector("#retry-button").addEventListener("click", sendCurrentMessage);
completeButton.addEventListener("click", finishQuest);
questCallButton.addEventListener("click", onQuestCall);
guideOpen.addEventListener("click", () => {
  guideOpen.setAttribute("aria-expanded", "true");
  openGuide(guide, {
    onClose: () => {
      markGuideSeen(playerId);
      guideOpen.setAttribute("aria-expanded", "false");
      guideOpen.focus();
    },
  });
});

loadDialogue();
