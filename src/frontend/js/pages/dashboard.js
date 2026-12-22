// Dashboard: the player's character, level and XP, the active quest and completed quests.
// Everything shown here comes from the API; nothing is calculated in the browser.

import {
  ApiError,
  getActiveQuest,
  getBadges,
  getLocations,
  getProfile,
  getProgress,
  getQuests,
  getReviewDeck,
  getStoryEnding,
  getStoryState,
  handleApiError,
} from "../api.js";
import { showBadges, showStreak, showWeek } from "../components/badges.js";
import { showAlert } from "../components/form.js";
import { startQuestAskingFirst } from "../components/quest-start.js";
import {
  ENDING_PAGE,
  JOURNAL_PAGE,
  MAP_PAGE,
  RECOMMENDATION_HEADING,
  avatarUrl,
  chapterName,
  dialogueUrl,
  portraitUrl,
} from "../components/quests.js";
import { emptyNote } from "../components/page-state.js";
import { ACTION } from "../components/actions.js";
import { CHAT_PAGE } from "../components/chat.js";
import { showReminder } from "../components/reminder.js";
import { cardsTodayText, doneText } from "../components/review.js";
import { peopleMet, showRelationships } from "../components/relationships.js";
import { CHARACTER_PAGE } from "../session.js";

const loading = document.querySelector("#dashboard-loading");
const content = document.querySelector("#dashboard-content");
const alertBox = document.querySelector("#dashboard-alert");

// The last quests are enough here: the journal lists all of them
const COMPLETED_SHOWN = 5;

// A brand-new player (nothing started yet) gets a short welcome above the dashboard (#119)
function showWelcome(profile, isNew) {
  const welcome = document.querySelector("#welcome");
  welcome.hidden = !isNew;
  if (!isNew) return;
  welcome.querySelector("h2").textContent = `Welcome to London, ${profile.character_name}!`;
}

function showProfile(profile) {
  document.querySelector("#player-avatar").src = avatarUrl(profile.avatar);
  document.querySelector("#player-name").textContent = `Good to see you, ${profile.character_name}`;
  document.querySelector("#player-level").textContent = `Level ${profile.level} · ${profile.english_level}`;

  const bar = document.querySelector("#xp-bar");
  const text = document.querySelector("#xp-text");
  const { xp_into_level: into, xp_needed_for_next: needed } = profile;
  if (typeof into !== "number") {
    // The API does not report level progress, so only the total is shown
    bar.hidden = true;
    text.textContent = `${profile.xp} XP`;
  } else if (needed === null) {
    bar.hidden = true;
    text.textContent = `${profile.xp} XP · highest level reached`;
  } else {
    bar.setAttribute("aria-valuenow", String(into));
    bar.setAttribute("aria-valuemax", String(needed));
    bar.firstElementChild.style.width = `${Math.min(100, (into / needed) * 100)}%`;
    text.textContent = `${into} / ${needed} XP to level ${profile.level + 1}`;
  }
}

// With no active quest: the Adaptive Quest Engine's suggestion, or the ending once the story is over
function showNextStep(body, recommended, places, ending) {
  // "Active quest" would be wrong for a player without one (#184)
  document.querySelector("#active-quest-title").textContent = ending && !recommended ? "Your story" : "Next quest";
  if (recommended) {
    const place = places.get(recommended.location_slug);
    body.innerHTML = `
      <p class="sq-chapter-number mb-1"></p>
      <h3></h3>
      <div class="sq-recommended mb-3">
        <p class="small fw-bold mb-1"></p>
        <p class="quest-reason mb-0"></p>
      </div>
      <div class="d-flex flex-wrap gap-2">
        <button type="button" class="btn btn-primary" id="start-recommended">${ACTION.startQuest}</button>
        <a class="btn btn-outline-primary" href="${MAP_PAGE}">${ACTION.openMap}</a>
        <a class="btn btn-link px-0" href="${JOURNAL_PAGE}">${ACTION.openJournal}</a>
      </div>`;
    body.querySelector("#start-recommended").addEventListener("click", (event) => onStartRecommended(event.currentTarget, recommended));
    body.querySelector(".sq-chapter-number").textContent = chapterName(recommended);
    body.querySelector("h3").textContent = [recommended.title, place?.name].filter(Boolean).join(" · ");
    body.querySelector(".sq-recommended .fw-bold").textContent = RECOMMENDATION_HEADING;
    body.querySelector(".quest-reason").textContent = recommended.recommendation_reason;
  } else if (ending) {
    body.innerHTML = `
      <p class="small text-secondary mb-1">Your story has ended</p>
      <h3></h3>
      <p class="ending-summary"></p>
      <p>Your English can still grow: chat with your friends in the city, or practise your own mistakes in the review below.</p>
      <div class="d-flex flex-wrap gap-2">
        <a class="btn btn-primary" href="${ENDING_PAGE}">${ACTION.seeEnding}</a>
        <a class="btn btn-outline-primary" href="${CHAT_PAGE}">${ACTION.chatWithPeople}</a>
      </div>`;
    body.querySelector("h3").textContent = ending.title;
    body.querySelector(".ending-summary").textContent = ending.summary;
  } else {
    body.innerHTML = `
      <p>You have no active quest right now. Pick a place on the city map to start one.</p>
      <a class="btn btn-outline-primary" href="${MAP_PAGE}">${ACTION.openMap}</a>`;
  }
}

// The suggested quest starts right here: no detour through the map and the place (#119)
async function onStartRecommended(button, quest) {
  button.disabled = true;
  button.textContent = "Starting…";
  try {
    const started = await startQuestAskingFirst(quest.id);
    if (started) {
      window.location.assign(dialogueUrl(started.id));
      return;
    }
  } catch (error) {
    if (error instanceof ApiError && error.status === 409) {
      // For example, another quest became active in another tab: the API explains why
      showAlert(alertBox, error.message, "warning");
    } else {
      handleApiError(error);
    }
  }
  button.disabled = false;
  button.textContent = ACTION.startQuest;
  button.focus({ preventScroll: true });
}

function showActiveQuest(quest, places, recommended, ending) {
  const panel = document.querySelector("#active-quest");
  const body = document.querySelector("#active-quest-body");
  if (!quest) {
    showNextStep(body, recommended, places, ending);
    return;
  }

  const place = places.get(quest.location_slug);
  const npc = place?.npcs.find((item) => item.slug === quest.npc_slug);
  panel.classList.add(`sq-${quest.location_slug}`);
  body.innerHTML = `
    <p class="sq-chapter-number mb-1"></p>
    <h3></h3>
    <p class="quest-summary"></p>
    <div class="d-flex align-items-center gap-2 mb-3">
      <img class="sq-portrait sq-portrait-sm sq-${quest.location_slug}" src="${portraitUrl(quest.npc_slug)}" alt="">
      <p class="mb-0 small quest-where"></p>
    </div>
    <p class="small text-secondary quest-meta"></p>
    <a class="btn btn-primary" href="${dialogueUrl(quest.id)}">${ACTION.continueQuest}</a>`;
  body.querySelector(".sq-chapter-number").textContent = chapterName(quest);
  body.querySelector("h3").textContent = quest.title;
  body.querySelector(".quest-summary").textContent = quest.summary;
  body.querySelector(".quest-where").textContent = [npc?.name, place?.name].filter(Boolean).join(" · ");
  const done = quest.objectives.filter((objective) => objective.met).length;
  body.querySelector(".quest-meta").textContent =
    `Goals: ${done} of ${quest.objectives.length} done · Reward: ${quest.reward_xp} XP`;
}

function showCompleted(quests, places) {
  const list = document.querySelector("#completed-list");
  const completed = quests
    .filter((quest) => quest.status === "completed")
    .sort((a, b) => (b.completed_at ?? "").localeCompare(a.completed_at ?? ""));

  if (!completed.length) {
    list.replaceChildren(emptyNote("No quests completed yet. Your first one is waiting in the city.", "li"));
    return;
  }
  const all = document.querySelector("#completed-all");
  all.hidden = completed.length <= COMPLETED_SHOWN;
  all.textContent = `See all ${completed.length} in the quest journal`;
  for (const quest of completed.slice(0, COMPLETED_SHOWN)) {
    const item = document.createElement("li");
    item.className = "sq-skill-row d-flex justify-content-between gap-3";
    const name = document.createElement("span");
    name.textContent = [quest.title, places.get(quest.location_slug)?.name].filter(Boolean).join(" · ");
    const reward = document.createElement("span");
    reward.className = "text-secondary text-nowrap";
    reward.textContent = `+${quest.reward_xp} XP`;
    item.append(name, reward);
    list.append(item);
  }
}

// The reminder is a bonus: when it cannot be loaded, the dashboard works without it
async function loadReminder(activeQuest) {
  try {
    const { reminder } = await getProgress();
    showReminder(reminder, activeQuest
      ? { href: dialogueUrl(activeQuest.id), label: ACTION.continueQuest }
      : { href: MAP_PAGE, label: ACTION.openMap });
  } catch {
    // Ignored on purpose
  }
}

// "3 cards today" from the review deck (#121). Like the reminder it is a bonus: without it the
// dashboard works as before
async function loadReview() {
  try {
    const deck = await getReviewDeck();
    const panel = document.querySelector("#review-panel");
    const count = deck.cards.length;
    document.querySelector("#review-panel-count").textContent = cardsTodayText(count);
    document.querySelector("#review-panel-text").textContent = count
      ? "Your own mistakes, to write correctly again."
      : doneText(deck);
    const link = document.querySelector("#review-panel-link");
    link.textContent = count ? "Start today's review" : "Open the review";
    link.classList.toggle("btn-primary", count > 0);
    link.classList.toggle("btn-outline-primary", count === 0);
    panel.hidden = false;
  } catch {
    // Ignored on purpose
  }
}

// The people panel loads on its own: when it fails, the rest of the dashboard still works
async function loadPeople(quests) {
  const list = document.querySelector("#people-list");
  try {
    const story = await getStoryState();
    showRelationships(list, story.npcs, peopleMet(quests));
  } catch (error) {
    list.replaceChildren(emptyNote("The people you know could not be loaded. Refresh the page to try again.", "li"));
    // The note says what happened; only a lost login or a bug needs the usual handling
    if (!(error instanceof ApiError) || error.status === 401) handleApiError(error);
  }
}

async function loadDashboard() {
  try {
    const [profile, activeQuest, quests, locations, badges] = await Promise.all([
      getProfile(),
      getActiveQuest(),
      getQuests(),
      getLocations(),
      getBadges(),
    ]);
    const places = new Map(locations.map((place) => [place.slug, place]));
    showProfile(profile);
    const recommended = quests.find((item) => item.recommended);
    showWelcome(profile, !activeQuest && !quests.some((quest) => quest.status !== "available" && quest.status !== "locked"));
    // Only needed when there is nothing left to play
    const ending = activeQuest || recommended ? null : await getStoryEnding();
    showActiveQuest(activeQuest, places, recommended, ending);
    showCompleted(quests, places);
    showStreak(document.querySelector("#streak"), badges.streak);
    showWeek(document.querySelector("#weekly-goal"), badges.weekly_goal);
    showBadges(document.querySelector("#badge-list"), badges.badges);
    document.querySelector("#badge-count").textContent = `${badges.earned_count} of ${badges.badges.length} badges earned`;
    content.hidden = false;
    await Promise.all([loadReminder(activeQuest), loadReview(), loadPeople(quests)]);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      // No character yet: creating one is the first step of the game
      window.location.replace(CHARACTER_PAGE);
      return;
    }
    showAlert(alertBox, "Your adventure could not be loaded. Refresh the page to try again.");
    handleApiError(error);
  } finally {
    loading.hidden = true;
  }
}

loadDashboard();
