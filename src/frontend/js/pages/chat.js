// Chat page (#139): free chats with the people of completed quests. No goals, XP or story; the
// replies, corrections, message count and the end of a chat all come from the API.

import {
  ApiError,
  finishChat,
  getChat,
  getChatOptions,
  getChats,
  handleApiError,
  sendChatMessage,
  startChat,
} from "../api.js";
import {
  blockedStep,
  chatIdFrom,
  chatStatusText,
  chatUrl,
  mistakesText,
  partnerText,
  pastChatTitle,
  placeholderText,
  startBlockedText,
} from "../components/chat.js";
import { askFirst } from "../components/confirm.js";
import { conversationView, pendingTurn, showLatest } from "../components/conversation.js";
import { chatDraftKey, clearDraft, clearEndedChatDrafts, saveDraft, unsentDraft } from "../components/draft.js";
import { showAlert } from "../components/form.js";
import { hintToggle, showStarters } from "../components/hint.js";
import { isPractice, sentenceStarters } from "../components/notebook.js";
import { emptyNote } from "../components/page-state.js";
import { portraitUrl } from "../components/quests.js";
import { SKILLS, skillLabel } from "../components/skills.js";
import { aiUnavailableText } from "../components/status.js";
import { createDictation, createSpeaker, stopListening } from "../components/voice.js";
import { setupVoicePanel } from "../components/voice-panel.js";
import { getSession } from "../state.js";

const loading = document.querySelector("#chat-loading");
const alertBox = document.querySelector("#chat-alert");
const content = document.querySelector("#chat-content");
const conversation = document.querySelector("#conversation");
const form = document.querySelector("#chat-form");
const input = document.querySelector("#chat-message");
const counter = document.querySelector("#chat-count");
const sendButton = document.querySelector("#chat-send");
const endButton = document.querySelector("#chat-end");
const retryBox = document.querySelector("#retry-box");

const state = {
  chat: null,
  // Opening a chat, sending a message or ending a chat is running: the page does one at a time
  busy: false,
  // The corrected sentence "Write it correctly" put in the reply box, until a message is sent
  practiceSentence: null,
};

// Whose drafts this page reads and writes, also after the session has ended
const playerId = getSession().userId;

const voice = createSpeaker();
const voiceButton = document.querySelector("#voice-button");
const dictation = createDictation({
  button: voiceButton,
  input,
  status: document.querySelector("#voice-status"),
  onChange: () => replyChanged(),
  // The microphone would hear the line that is still being read
  onListen: () => voice.stop(),
});
const hint = hintToggle(document.querySelector("#hint-button"), document.querySelector("#hint-panel"));

function portrait() {
  const image = document.createElement("img");
  image.className = "sq-portrait sq-portrait-sm";
  image.src = portraitUrl(state.chat.npc_slug);
  image.alt = "";
  return image;
}

const pending = pendingTurn({
  box: document.querySelector("#pending-turn"),
  status: document.querySelector("#typing-status"),
  npcName: () => state.chat?.npc_name,
  portrait,
});

let view = null;

function newView() {
  // "Say it" in the chat shown until now has no place for its result any more, and a line still being
  // read would have no Stop button
  stopListening();
  dictation.clearStatus?.();
  voice.stop();
  return conversationView({
    npcName: () => state.chat?.npc_name,
    portrait,
    voice,
    isFinished: () => state.chat?.status !== "active",
    onRewrite: (corrected) => {
      input.value = corrected;
      state.practiceSentence = corrected;
      replyChanged();
      input.focus();
    },
  });
}

function updateCounter() {
  counter.textContent = `${input.value.length} / ${input.maxLength}`;
}

// Every change of the reply box, typed or put there by the page, is kept as the chat's draft, as in
// a quest (#130)
function replyChanged() {
  updateCounter();
  keepDraft();
}

// sent: the text is on its way to the server
function keepDraft(sent = false) {
  if (state.chat?.status === "active") {
    const draft = { text: input.value, practice: state.practiceSentence, sent };
    saveDraft(playerId, chatDraftKey(state.chat.id), draft);
  }
}

// --- reading aloud: the Voice section, and a note next to the reply box while it is on ------------

const voiceNote = document.querySelector("#chat-voice");

function showVoiceNote() {
  const { listening, autoRead } = voice.settings;
  voiceNote.hidden = !voice.supported || !(listening || autoRead);
  document.querySelector("#chat-voice-text").textContent = listening
    ? "Listening mode is on: you hear a new reply before you read it."
    : "New replies are read aloud.";
}

const voicePanel = setupVoicePanel(document.querySelector("#voice-panel"), voice, {
  onListeningOff: () => view?.showHeardText(),
  onChange: showVoiceNote,
});

document.querySelector("#chat-voice-off").addEventListener("click", () => {
  voice.update({ listening: false, autoRead: false });
  voice.stop();
  view.showHeardText();
  voicePanel.refresh();
  showVoiceNote();
  // The button is gone
  input.focus();
});

// --- the left page: who to talk to, and past chats --------------------------------------------

function showOptions(options) {
  const blocked = startBlockedText(options);
  document.querySelector("#start-blocked").hidden = !blocked;
  document.querySelector("#start-blocked-text").textContent = blocked ?? "";
  const step = document.querySelector("#start-blocked-link");
  step.textContent = blockedStep(options).label;
  step.href = blockedStep(options).href;
  const startForm = document.querySelector("#start-form");
  startForm.hidden = Boolean(blocked);
  if (blocked) return;

  const topic = document.querySelector("#chat-topic");
  topic.replaceChildren(
    ...SKILLS.map(({ id, label }) => {
      const option = document.createElement("option");
      option.value = id;
      option.textContent = id === options.suggested_topic ? `${label} (suggested)` : label;
      option.selected = id === options.suggested_topic;
      return option;
    }),
  );
  document.querySelector("#chat-topic-note").textContent =
    `We suggest practising ${skillLabel(options.suggested_topic)}. You can choose a different skill.`;
  document.querySelector("#chat-max").textContent = options.max_messages;

  const list = document.querySelector("#partner-list");
  list.replaceChildren(
    ...options.partners.map((partner) => {
      const item = document.createElement("li");
      item.className = "d-flex align-items-center gap-2";
      const image = document.createElement("img");
      image.className = "sq-portrait sq-portrait-sm";
      image.src = portraitUrl(partner.npc_slug);
      image.alt = "";
      const who = document.createElement("span");
      who.className = "flex-grow-1";
      const name = document.createElement("strong");
      name.textContent = partner.name;
      who.append(name, ` · ${partnerText(partner)}`);
      const button = document.createElement("button");
      button.type = "button";
      // One line, however long the text beside it is (#184)
      button.className = "btn btn-sm btn-primary text-nowrap flex-shrink-0";
      if (partner.open_chat_id) {
        button.textContent = "Continue the chat";
        button.addEventListener("click", () => playerOpens(partner.open_chat_id));
      } else {
        button.textContent = "Start a chat";
        button.setAttribute("aria-label", `Start a chat with ${partner.name}`);
        button.addEventListener("click", () => beginChat(partner, topic.value, button));
      }
      item.append(image, who, button);
      return item;
    }),
  );
}

function showPastChats(chats) {
  const list = document.querySelector("#past-chats");
  if (!chats.length) {
    list.replaceChildren(emptyNote("No chats yet.", "li"));
    return;
  }
  list.replaceChildren(
    ...chats.map((chat) => {
      const item = document.createElement("li");
      const link = document.createElement("a");
      link.href = chatUrl(chat.id);
      link.textContent = pastChatTitle(chat);
      link.addEventListener("click", (event) => {
        event.preventDefault();
        playerOpens(chat.id);
      });
      const note = document.createElement("span");
      note.className = "small text-secondary";
      note.textContent = chat.status === "active" ? " · still open" : ` · ${skillLabel(chat.topic)}`;
      item.append(link, note);
      return item;
    }),
  );
}

let leftPageReads = 0;

async function refreshLeftPage() {
  const read = ++leftPageReads;
  const [options, chats] = await Promise.all([getChatOptions(), getChats()]);
  // Only the latest read is shown: an older one that comes back late never replaces it
  if (read === leftPageReads) {
    // A chat can also end elsewhere: in another tab, or because a quest was started
    clearEndedChatDrafts(playerId, options.partners.find((partner) => partner.open_chat_id)?.open_chat_id);
    showOptions(options);
    showPastChats(chats.chats);
    document.querySelector("#chat-placeholder").textContent = placeholderText(options, chats.chats);
  }
  return options;
}

// Reads the left page again without making the right page wait for it, so a slow list never
// keeps the reply box locked
function refreshLeftPageSoon() {
  refreshLeftPage().catch(() => {});
}

// --- the right page: one chat ------------------------------------------------------------------

function showHeader(chat) {
  document.querySelector("#chat-title").textContent = `Chat with ${chat.npc_name}`;
  document.querySelector("#chat-topic-line").textContent = `Practising: ${skillLabel(chat.topic)}`;
  document.querySelector("#chat-status").textContent = chatStatusText(chat);
}

function showHint(chat, messages) {
  document.querySelector("#hint-topic").textContent = `Tell ${chat.npc_name} about your day, or ask a question.`;
  showStarters(document.querySelector("#hint-starters"), sentenceStarters([chat.topic]), input, replyChanged);
  const last = messages.findLast((message) => message.role === "player");
  if (last) hint.afterMessage(last.communication_success !== false);
}

function showMessages(messages) {
  conversation.replaceChildren();
  for (const message of messages) {
    if (message.role === "npc") {
      conversation.append(view.npcBubble(message.text, message));
      continue;
    }
    const line = view.playerLine(message.text, message.corrections ?? []);
    conversation.append(line);
    if (message.communication_success !== null) {
      conversation.append(view.feedbackBlock(message, message.corrections, line));
    }
  }
  showLatest(conversation, form);
}

function showSummary(summary) {
  const box = document.querySelector("#chat-summary");
  const sent = summary.messages_sent;
  document.querySelector("#chat-summary-numbers").textContent = sent
    ? `You sent ${sent} ${sent === 1 ? "message" : "messages"}; ${state.chat.npc_name} understood ${summary.understood}.`
    : "You did not send a message in this chat.";
  document.querySelector("#chat-summary-top").textContent = mistakesText(summary, state.chat.npc_name);
  const examples = document.querySelector("#chat-summary-examples");
  examples.replaceChildren();
  if (summary.examples.length) examples.append(view.correctionList(summary.examples, "Example corrections"));
  document.querySelector("#chat-summary-note").hidden = true;
  box.hidden = false;
}

function setOpen(open) {
  form.hidden = !open;
  if (!open) retryBox.hidden = true;
}

function setBusy(busy) {
  state.busy = busy;
  sendButton.disabled = busy;
  endButton.disabled = busy;
  input.readOnly = busy;
  voiceButton.disabled = busy;
  // These write into the reply box, which is cleared when the answer arrives
  document.querySelectorAll(".sq-rewrite, .sq-starter").forEach((button) => (button.disabled = busy));
  content.setAttribute("aria-busy", String(busy));
}

// One thing at a time: opening a chat, sending a message or ending a chat. While one runs, the
// others are ignored, so an answer always lands in the chat it was sent in and the page never
// shows one chat's header with another chat's lines.
async function exclusively(action) {
  if (state.busy) return;
  setBusy(true);
  try {
    await action();
  } finally {
    setBusy(false);
  }
}

// Opens a chat from a list, the address or a new start, and says so when it no longer exists
async function openListedChat(chatId, options) {
  const result = await openChat(chatId, options);
  if (result === "missing") {
    history.replaceState(null, "", "/pages/chat.html");
    showAlert(alertBox, "This chat could not be found.", "warning");
    refreshLeftPageSoon();
  }
  return result;
}

// A click on a chat in the lists
function playerOpens(chatId) {
  exclusively(() => openListedChat(chatId));
}

// The chat on the right page is gone (a reset in another tab): nothing is shown there any more
function closeChatView() {
  clearDraft(playerId, chatDraftKey(state.chat.id));
  state.chat = null;
  input.value = "";
  state.practiceSentence = null;
  updateCounter();
  history.replaceState(null, "", "/pages/chat.html");
  pending.clear();
  retryBox.hidden = true;
  document.querySelector("#chat-view").hidden = true;
  document.querySelector("#chat-placeholder").hidden = false;
}

// Shows a chat on the right page. Returns "ok", "missing" (it no longer exists) or "failed".
async function openChat(chatId, { focus = true } = {}) {
  alertBox.hidden = true;
  let detail;
  try {
    detail = await getChat(chatId);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      if (state.chat?.id === chatId) closeChatView();
      return "missing";
    }
    handleApiError(error);
    return "failed";
  }
  const draftKey = chatDraftKey(detail.chat.id);
  if (detail.chat.status !== "active") clearDraft(playerId, draftKey);
  if (state.chat?.id !== detail.chat.id) {
    // Another chat: its own unsent text, and whether that was a practice sentence, replace what was
    // typed for the last one. The same chat read again (after a 409) keeps both.
    const draft = unsentDraft(playerId, draftKey, detail.messages);
    input.value = draft?.text ?? "";
    state.practiceSentence = draft?.practice ?? null;
    updateCounter();
    // The same chat read again keeps a hint the player opened
    hint.set(false);
  }
  state.chat = detail.chat;
  view = newView();
  history.replaceState(null, "", chatUrl(chatId));
  pending.clear();
  retryBox.hidden = true;
  document.querySelector("#chat-placeholder").hidden = true;
  document.querySelector("#chat-view").hidden = false;
  document.querySelector("#chat-summary").hidden = true;
  showHeader(detail.chat);
  showHint(detail.chat, detail.messages);
  showMessages(detail.messages);
  const open = detail.chat.status === "active";
  setOpen(open);
  if (!open) showSummary(detail.summary);
  if (focus) (open ? input : document.querySelector("#chat-title")).focus();
  return "ok";
}

function beginChat(partner, topic, button) {
  exclusively(async () => {
    button.disabled = true;
    alertBox.hidden = true;
    try {
      const chat = await startChat(partner.npc_slug, topic);
      await openListedChat(chat.id);
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        showAlert(alertBox, error.message, "warning");
      } else {
        handleApiError(error);
      }
    } finally {
      button.disabled = false;
      refreshLeftPageSoon();
    }
  });
}

const CHAT_GONE = "This chat no longer exists, for example because the game was reset.";
const ENDED_NOT_SENT = "This chat has ended, so your message was not sent.";

// A note next to the summary of an ended chat, so that it is seen with the focused summary
function showSummaryNote(note) {
  const summaryNote = document.querySelector("#chat-summary-note");
  summaryNote.textContent = note;
  summaryNote.hidden = false;
}

// The chat is known to be gone (the server said so): the view is cleared at once and the player
// told why, without asking the server again
function sayChatIsGone() {
  closeChatView();
  showAlert(alertBox, CHAT_GONE, "warning");
  refreshLeftPageSoon();
}

// Reads the chat back from the server (its summary, or what another tab changed) and then says
// why, when there is a note: next to the summary when the chat has ended, so that the note and
// the focused summary are seen together, else above the chat. Returns what openChat returned.
async function showStoredChat(chatId, note = null) {
  const result = await openChat(chatId, { focus: false });
  refreshLeftPageSoon();
  if (result === "missing") {
    showAlert(alertBox, note ? `${note} ${CHAT_GONE}` : CHAT_GONE, "warning");
    return result;
  }
  if (result === "ok" && state.chat.status !== "active") {
    if (note) showSummaryNote(note);
    document.querySelector("#chat-summary-title").focus();
    return result;
  }
  if (note) showAlert(alertBox, note, "warning");
  return result;
}

// The last answer has just arrived: the chat stays as it is, with the goodbye still being read, and
// its summary is added under it
async function showEnding(chatId) {
  let detail;
  try {
    detail = await getChat(chatId);
  } catch {
    // Reading the whole chat back says what is wrong
    await showStoredChat(chatId);
    return;
  }
  state.chat = detail.chat;
  showHeader(detail.chat);
  // An ended chat cannot be written on again
  conversation.querySelectorAll(".sq-rewrite").forEach((button) => button.remove());
  showSummary(detail.summary);
  refreshLeftPageSoon();
  document.querySelector("#chat-summary-title").focus();
}

async function sendCurrentMessage() {
  // The reply comes later, and may then be read aloud: browsers allow that only from the click or key
  // itself, so this comes before anything that waits
  voice.unlock();
  if (state.busy || state.chat?.status !== "active") return;
  const message = input.value.trim();
  if (!message) {
    showAlert(alertBox, "Write a message first.", "warning");
    input.focus();
    return;
  }
  dictation.stop();
  await exclusively(() => sendMessage(message));
  if (state.chat?.status === "active") input.focus({ preventScroll: true });
}

async function sendMessage(message) {
  const chatId = state.chat.id;
  const sentBefore = state.chat.player_messages;
  alertBox.hidden = true;
  retryBox.hidden = true;
  sendButton.textContent = "Sending…";
  keepDraft(true);
  pending.show(view.playerBubble(message));
  try {
    const turn = await sendChatMessage(chatId, message, isPractice(message, state.practiceSentence));
    pending.clear();
    if (turn.status !== "ok") {
      // Nothing was saved, so the text stays in the box and can be sent again
      keepDraft();
      if (turn.chat.status !== "active") {
        // The chat ended meanwhile (another tab, a quest started): nothing was sent
        await showStoredChat(chatId, ENDED_NOT_SENT);
        return;
      }
      if (turn.chat.player_messages !== sentBefore) {
        // Another tab sent a message meanwhile: show it before the player tries again (the text
        // and its practice mark stay, as it is the same chat)
        await showStoredChat(chatId);
        // While it was read back the chat may have gone (showStoredChat said so) or ended: then
        // there is nothing to retry
        if (state.chat?.id !== chatId) return;
        if (state.chat.status !== "active") {
          showSummaryNote(ENDED_NOT_SENT);
          return;
        }
      }
      document.querySelector("#retry-text").textContent = aiUnavailableText(turn.ai_problem);
      retryBox.hidden = false;
      return;
    }
    clearDraft(playerId, chatDraftKey(chatId));
    state.chat = turn.chat;
    showHeader(turn.chat);
    const line = view.playerLine(turn.player_message.text, turn.corrections);
    conversation.append(line, view.feedbackBlock(turn.player_message, turn.corrections, line));
    conversation.append(view.newNpcBubble(turn.npc_reply, turn.npc_message));
    showLatest(conversation, form, "smooth");
    input.value = "";
    state.practiceSentence = null;
    updateCounter();
    dictation.clearStatus?.();
    hint.afterMessage(turn.player_message.communication_success);
    if (turn.chat.status !== "active") {
      setOpen(false);
      await showEnding(chatId);
    }
  } catch (error) {
    pending.clear();
    // Without an answer (status 0) the server may still have the message; a refusal means it has not
    if (error instanceof ApiError && error.status !== 0) keepDraft();
    if (error instanceof ApiError && (error.status === 409 || error.status === 404)) {
      // The chat ended, changed or is gone (a quest was started, another tab, a reset): show what
      // is stored first, then why nothing was saved
      await showStoredChat(chatId, error.status === 409 ? error.message : "Your message was not sent.");
    } else if (error instanceof ApiError && (error.status === 422 || error.status === 429)) {
      showAlert(alertBox, error.message, "warning");
    } else {
      handleApiError(error);
    }
  } finally {
    sendButton.textContent = "Send";
  }
}

// Ending is final, so it is asked first; a chat with nothing in it has nothing to lose
async function endChat() {
  if (state.busy) return;
  dictation.stop();
  const chatId = state.chat.id;
  if (state.chat.player_messages || input.value.trim()) {
    const sure = await askFirst({
      title: `End your chat with ${state.chat.npc_name}?`,
      text: "You will see how it went, but you cannot continue this chat later. A message you have written but not sent will be lost.",
      yes: "End the chat",
      no: "Keep chatting",
    });
    if (!sure) return;
  }
  await exclusively(async () => {
    try {
      await finishChat(chatId);
      setOpen(false);
      await showStoredChat(chatId);
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) {
        // The chat is gone (a reset in another tab)
        sayChatIsGone();
      } else {
        handleApiError(error);
      }
    }
  });
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  sendCurrentMessage();
});
input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    sendCurrentMessage();
  }
});
input.addEventListener("input", replyChanged);
endButton.addEventListener("click", endChat);
// Reading or listening never continues on another page
window.addEventListener("pagehide", () => {
  voice.stop();
  stopListening();
});

async function loadPage() {
  try {
    const options = await refreshLeftPage();
    loading.hidden = true;
    content.hidden = false;
    const wanted = chatIdFrom(location.search) ?? options.partners.find((p) => p.open_chat_id)?.open_chat_id;
    if (wanted) await exclusively(() => openListedChat(wanted, { focus: false }));
  } catch (error) {
    loading.hidden = true;
    if (error instanceof ApiError && error.status === 409) {
      showAlert(alertBox, "Create your character first, then come back for a chat.", "warning");
      return;
    }
    showAlert(alertBox, "Your chats could not be loaded. Refresh the page to try again.");
    handleApiError(error);
  }
}

showVoiceNote();
loadPage();
