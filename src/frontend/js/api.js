// Thin wrapper around fetch for the SpeakQuest REST API (served under /api by FastAPI).

import { loginUrl } from "./components/navigation.js";
import { showToast } from "./components/toast.js";
import { clearSession, getSession } from "./state.js";
import { hasValidSession, noteLeaving } from "./state.js";

const API_BASE = "/api";
export const LOGIN_PAGE = "/pages/login.html";

function requestHeaders(token) {
  const headers = { "Content-Type": "application/json" };
  // The server counts the streak and the reminder in the player's own days (#131)
  const timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  if (timeZone) {
    headers["X-Time-Zone"] = timeZone;
  }
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  return headers;
}

export async function apiRequest(path, { method = "GET", body, token } = {}) {
  const headers = requestHeaders(token);

  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    // fetch only throws when the server cannot be reached at all
    throw new ApiError(0, "The server could not be reached.");
  }

  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(response.status, data?.detail);
  }
  return data;
}

// Whose page this is: the player who was logged in when it was opened
const openedBy = hasValidSession() ? getSession().userId : null;

// The player can log out in another tab, or another one can log in there. This page then acts for
// nobody: a click must not change the new player's game, and a late answer to the old player must
// neither end the new one's session nor bring back the one that was left (#177).
function stayWithPlayer() {
  const { userId } = getSession();
  if (!openedBy || userId === openedBy) return;
  if (userId) openAgain();
  else redirectToLogin();
  throw new ApiError(401, "The player of this page is not logged in any more.");
}

/** For logging out on purpose: a late answer must not open the login page on the way out, and a
 * login that is still on its way in another tab must not bring the player back. */
export function leaveOnPurpose() {
  // First the session: a full storage has room for the note only then
  clearSession();
  noteLeaving();
  leavingForLogin = true;
}

function openAgain() {
  leavingForLogin = true;
  window.location.reload();
}

// `refused`: the token the server did not take. When the same player has logged in again in another
// tab, that session stays and the page is opened again with it.
function endSession(refused) {
  const { token } = getSession();
  if (token && token !== refused) openAgain();
  else redirectToLogin();
}

// For endpoints that need a logged-in player. An expired or invalid session ends here:
// the player is sent back to the login page.
export async function authRequest(path, options = {}) {
  stayWithPlayer();
  const { token } = getSession();
  try {
    return await apiRequest(path, { ...options, token: getSession().token });
  } catch (error) {
    stayWithPlayer();
    if (error.status === 401) endSession(token);
    if (error.status === 401) {
      redirectToLogin();
    }
    throw error;
  } finally {
    // What the old player asked for may be done, but nothing may be changed for the new one
    stayWithPlayer();
  }
}

let leavingForLogin = false;
// A page brought back with the browser's Back button may have to leave again
globalThis.addEventListener?.("pageshow", (event) => {
  if (event.persisted) leavingForLogin = false;
});

// The player comes back to this page after logging in. "expired" says the session ended, so the
// login page can tell them why they are there (#118).
// Only the first call counts: several refused requests, or a page handling the same 401 again, would
// find the session already cleared and lose "expired".
export function redirectToLogin() {
  if (leavingForLogin) return;
  leavingForLogin = true;
  const expired = Boolean(getSession().token);
  clearSession();
  window.location.assign(loginUrl(window.location.pathname + window.location.search, { expired }));
}

// The one place that turns API errors into feedback for the player.
// Validation errors (422) are handed back to the page so it can show them next to the fields.
export function handleApiError(error, { onFieldErrors } = {}) {
  if (!(error instanceof ApiError)) {
    console.error(error);
    showToast("Something went wrong. Please try again.");
  } else if (error.status === 401) {
    redirectToLogin();
  } else if (error.status === 422 && onFieldErrors) {
    onFieldErrors(error.fieldErrors);
  } else if (error.status === 0) {
    showToast("The server could not be reached. Check that it is running and try again.");
  } else {
    showToast(error.message);
  }
}

// detail is a string for most errors, or a list of field errors for validation (422) responses.
// status is 0 when the server could not be reached.
export class ApiError extends Error {
  constructor(status, detail) {
    const message = Array.isArray(detail)
      ? detail.map((error) => error.msg).join(" ")
      : detail ?? `Request failed with status ${status}`;
    super(message);
    this.status = status;
    this.fieldErrors = Array.isArray(detail) ? detail : [];
  }
}

export function registerUser(email, password) {
  return apiRequest("/auth/register", { method: "POST", body: { email, password } });
}

export function loginUser(email, password) {
  return apiRequest("/auth/login", { method: "POST", body: { email, password } });
}

// Demo players (#122 presentation): the server answers 404 unless DEMO_MODE is on
export function getDemoAccounts() {
  return apiRequest("/demo/accounts");
}

export function demoLogin(slug) {
  return apiRequest("/demo/login", { method: "POST", body: { slug } });
}

/** Whose token this is, before it becomes the session of this browser. */
export function getPlayerOf(token) {
  return apiRequest("/auth/me", { token });
}

export function getCurrentUser() {
  return authRequest("/auth/me");
}

export function changePassword(currentPassword, newPassword) {
  return authRequest("/auth/change-password", {
    method: "POST",
    body: { current_password: currentPassword, new_password: newPassword },
  });
}

export function resetProgress() {
  return authRequest("/player/reset", { method: "POST" });
}

export function deleteAccount(password) {
  return authRequest("/auth/me", { method: "DELETE", body: { password } });
}

// Download my data (#135): the file the server builds for this request, and the name it gave it
export async function downloadPlayerData() {
  stayWithPlayer();
  const { token } = getSession();
  let response;
  try {
    response = await fetch(`${API_BASE}/player/export`, { headers: requestHeaders(getSession().token) });
  } catch {
    throw new ApiError(0, "The server could not be reached.");
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    stayWithPlayer();
    if (response.status === 401) endSession(token);
    if (response.status === 401) {
      redirectToLogin();
    }
    throw new ApiError(response.status, data?.detail);
  }
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const filename = /filename="([^"]+)"/.exec(disposition)?.[1] ?? "speakquest-my-data.json";
  const blob = await response.blob();
  stayWithPlayer();
  return { blob, filename };
}

export function getProfile() {
  return authRequest("/player/profile");
}

export function getProgress() {
  return authRequest("/player/progress");
}

export function saveProfile(profile) {
  return authRequest("/player/profile", { method: "PUT", body: profile });
}

// Every badge with its state and progress, and the daily streak (#93)
export function getBadges() {
  return authRequest("/player/badges");
}

export function getLocations() {
  return authRequest("/locations");
}

export function getQuests() {
  return authRequest("/quests");
}

// Resolves to null when the player has no active quest (the API answers 404)
export async function getActiveQuest() {
  try {
    return await authRequest("/quests/active");
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
}

export function startQuest(questId) {
  return authRequest(`/quests/${questId}/start`, { method: "POST" });
}

export function completeQuest(questId) {
  return authRequest(`/quests/${questId}/complete`, { method: "POST" });
}

export function getDialogueHistory(questId) {
  return authRequest(`/dialogue/history/${questId}`);
}

export function getDialogueSummary(questId) {
  return authRequest(`/dialogue/summary/${questId}`);
}

// practice: the player sends a corrected sentence again; it does not count in the skill scores (#120)
export function sendDialogueMessage(message, practice = false) {
  return authRequest("/dialogue/message", { method: "POST", body: { message, practice } });
}

// An NPC line said more simply ("simpler") or in Turkish ("turkish") (#137)
export function getLineHelp(messageId, kind) {
  return authRequest(`/dialogue/messages/${messageId}/help`, { method: "POST", body: { kind } });
}

// An NPC line in the character's own AI voice, as a Blob; null when there is none now. It never
// throws and never logs the player out: the browser's voice can read the line instead.
export function getLineSpeech(messageId) {
  return fetchSpeech(`/dialogue/messages/${messageId}/speech`, "POST");
}

async function fetchSpeech(path, method) {
  try {
    const response = await fetch(`${API_BASE}${path}`, {
      method,
      headers: requestHeaders(getSession().token),
    });
    return response.status === 200 ? await response.blob() : null;
  } catch {
    return null;
  }
}

// Listen and write (#187): the sentences of a round, at the player's own level without `level`.
// `skip`: the ids of the round before.
export function getDictationRound({ level = null, skip = [] } = {}) {
  const params = new URLSearchParams(skip.map((id) => ["skip", id]));
  if (level) params.set("level", level);
  return authRequest(`/dictation/round?${params}`);
}

// What the player heard, checked word by word; nothing is stored
export function checkDictation(sentenceId, answer) {
  return authRequest("/dictation/check", { method: "POST", body: { sentence_id: sentenceId, answer } });
}

// The sentence in the character's voice, as a Blob; null without a recording
export function getSentenceSpeech(sentenceId) {
  return fetchSpeech(`/dictation/sentences/${sentenceId}/speech`, "GET");
}

// The reading corner (#188): every text with how far the player is, and the suggested one
export function getReadingShelf() {
  return authRequest("/reading/texts");
}

// A text with its questions; the right answer only of those already answered
export function getReadingText(textId) {
  return authRequest(`/reading/texts/${encodeURIComponent(textId)}`);
}

// The first answer to a question counts; the answer is the text again, with the result in it
export function answerReadingQuestion(textId, questionId, answer) {
  return authRequest(`/reading/texts/${encodeURIComponent(textId)}/answers`, {
    method: "POST",
    body: { question_id: questionId, answer },
  });
}

// What the AI thinks of a finished text in the player's own words; nothing is stored
export function sendRetelling(textId, text) {
  return authRequest(`/reading/texts/${encodeURIComponent(textId)}/retelling`, { method: "POST", body: { text } });
}

// The player's chapter, flags and trust with every NPC; 404 until the character is created
export function getStoryState() {
  return authRequest("/story/state");
}

export function getDecisions(questId) {
  return authRequest(`/story/decisions/${questId}`);
}

export function makeDecision(questId, decisionId, optionId) {
  return authRequest("/story/decision", {
    method: "POST",
    body: { quest_id: questId, decision_id: decisionId, option_id: optionId },
  });
}

// Resolves to null while the story goes on (the API answers 404)
export async function getStoryEnding() {
  try {
    return await authRequest("/story/ending");
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
}

export function getSkills() {
  return authRequest("/learning/skills");
}

// The player's mistakes, newest first. `category` and `offset` filter and page them (#134).
export function getLearningErrors(limit = 100, { category = null, offset = 0 } = {}) {
  const params = new URLSearchParams({ limit: String(limit) });
  if (category) params.set("category", category);
  if (offset) params.set("offset", String(offset));
  return authRequest(`/learning/errors?${params}`);
}

export function getLearningTimeline() {
  return authRequest("/learning/timeline");
}

export function getRecommendations() {
  return authRequest("/learning/recommendations");
}

// The review deck (#121): today's cards from the player's own mistakes. The answer is checked by the
// server, which also decides when the card comes back.
export function getReviewDeck() {
  return authRequest("/learning/review");
}

export function answerReviewCard(errorId, answer) {
  return authRequest(`/learning/review/${encodeURIComponent(errorId)}/answer`, { method: "POST", body: { answer } });
}

// The London notes of the quests the player has played (#121)
export function getMyWords() {
  return authRequest("/learning/words");
}

// A short rule with two examples for every skill (#121)
export function getRules() {
  return authRequest("/learning/rules");
}

// Free chats (#139): talking again with the NPCs of completed quests, with no goals
export function getChatOptions() {
  return authRequest("/chats/options");
}

export function getChats() {
  return authRequest("/chats");
}

export function getChat(chatId) {
  return authRequest(`/chats/${encodeURIComponent(chatId)}`);
}

export function startChat(npcSlug, topic = null) {
  return authRequest("/chats", { method: "POST", body: { npc_slug: npcSlug, topic } });
}

export function sendChatMessage(chatId, message, practice = false) {
  return authRequest(`/chats/${encodeURIComponent(chatId)}/messages`, { method: "POST", body: { message, practice } });
}

export function finishChat(chatId) {
  return authRequest(`/chats/${encodeURIComponent(chatId)}/finish`, { method: "POST" });
}

// The exercise workshop (#176, #177): short rounds of exercises on one skill. The server checks the
// answers; the right one comes back only with the result of the player's own answer.
export function getExerciseOptions() {
  return authRequest("/exercises/options");
}

export function startExerciseRound(category, level) {
  return authRequest("/exercises/rounds", { method: "POST", body: { category, level } });
}

/** A round of the questions answered wrong last time; without a skill and level, where most of them are (#186). */
export function startMistakesRound(category = null, level = null) {
  return authRequest("/exercises/rounds", { method: "POST", body: { category, level, mistakes: true } });
}

/** The finished rounds, the newest first (#186). */
export function getExerciseHistory(limit, before = null) {
  return authRequest(`/exercises/rounds?${new URLSearchParams({ limit, ...(before && { before }) })}`);
}

/** The latest rounds of every skill, for the chart (#186). */
export function getExerciseProgress() {
  return authRequest("/exercises/progress");
}

export function getExerciseRound(roundId) {
  return authRequest(`/exercises/rounds/${encodeURIComponent(roundId)}`);
}

export function answerExercise(roundId, exerciseId, answer) {
  return authRequest(`/exercises/rounds/${encodeURIComponent(roundId)}/answers`, {
    method: "POST",
    body: { exercise_id: exerciseId, answer },
  });
}

export function finishExerciseRound(roundId) {
  return authRequest(`/exercises/rounds/${encodeURIComponent(roundId)}/finish`, { method: "POST" });
}

// The level test (#95): questions without answers, and the scored suggestion
export function getPlacementTest() {
  return authRequest("/placement/test");
}

export function submitPlacementTest(answers, writing) {
  return authRequest("/placement/result", { method: "POST", body: { answers, writing } });
}

export function getHealth() {
  return apiRequest("/health");
}
