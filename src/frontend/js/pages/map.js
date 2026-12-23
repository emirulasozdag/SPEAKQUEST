// City map: draws each place's state from the API, lists its characters and quests,
// and starts a quest. Quest status and locks are decided by the backend only.

import { getChatOptions, getLocations, getQuests, handleApiError } from "../api.js";
import { ACTION } from "../components/actions.js";
import { chatUrl } from "../components/chat.js";
import { showAlert } from "../components/form.js";
import { finishFirstNote, startQuestControl } from "../components/quest-start.js";
import { QUEST_STATUS_LABELS, dialogueUrl, portraitUrl } from "../components/quests.js";

const alertBox = document.querySelector("#map-alert");
const loading = document.querySelector("#places-loading");
const list = document.querySelector("#places-list");
const detail = document.querySelector("#place-detail");

let places = new Map();
// The quest the Adaptive Quest Engine suggests next, from GET /api/quests
let recommended = null;
// The quest being played, or null: the others wait for it
let active = null;
// Every quest from GET /api/quests by id: the place list has no lock reason (#119)
let questsById = new Map();
// The people the player can chat with again (#139), by NPC slug; empty when unknown
let chatPartners = new Map();

// The place of the suggested quest is marked on the map and in the list (#119)
function isSuggestedPlace(place) {
  return Boolean(recommended) && place.quests.some((quest) => quest.id === recommended.id);
}

function placeText(place) {
  const text = placeState(place).text;
  return isSuggestedPlace(place) ? `${text} · Suggested for you` : text;
}

// One state per place, shown on the map with a style and always with text as well
function placeState(place) {
  const statuses = place.quests.map((quest) => quest.status);
  const open = statuses.filter((status) => status === "available").length;
  if (statuses.includes("active")) return { key: "active", text: "Quest in progress" };
  if (open) return { key: "open", text: open === 1 ? "1 quest open" : `${open} quests open` };
  if (statuses.length && statuses.every((status) => status === "completed")) {
    return { key: "done", text: "All quests done" };
  }
  if (statuses.length && statuses.every((status) => status === "locked")) {
    return { key: "locked", text: "Locked" };
  }
  // Some quests done, the rest still locked
  return { key: "open", text: "More quests later" };
}

function drawMap() {
  document.querySelectorAll(".sq-place[data-location]").forEach((marker) => {
    const place = places.get(marker.dataset.location);
    // A drawn place that the API does not know about is not shown
    marker.style.display = place ? "" : "none";
    if (!place) return;
    const state = placeState(place);
    marker.classList.toggle("is-locked", state.key === "locked");
    marker.classList.toggle("is-active", state.key === "active");
    marker.classList.toggle("is-suggested", isSuggestedPlace(place));
    marker.querySelector("[data-place-status]").textContent = isSuggestedPlace(place) ? "Suggested for you" : state.text;
    marker.setAttribute("aria-label", `${place.name}, ${placeText(place)}`);
  });
}

// On a phone only a part of the map is on the screen: begin with the place to go to
function showNextPlace() {
  const marker = document.querySelector(".sq-place.is-active .sq-place-label, .sq-place.is-suggested .sq-place-label");
  const frame = document.querySelector(".sq-map-scroll");
  if (!marker) return;
  const place = marker.getBoundingClientRect();
  const view = frame.getBoundingClientRect();
  frame.scrollLeft += place.left + place.width / 2 - (view.left + view.width / 2);
}

function drawList() {
  list.replaceChildren();
  if (!places.size) {
    list.innerHTML = '<p class="text-secondary mb-0">The city has no places yet. Please try again later.</p>';
    return;
  }
  for (const place of places.values()) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `sq-panel sq-line-tag sq-place-button sq-${place.slug}`;
    button.classList.toggle("is-suggested", isSuggestedPlace(place));
    button.dataset.location = place.slug;
    // Only phrasing content inside a button: a heading or a paragraph there is invalid HTML and some
    // screen readers then cannot name the button (#107). The classes keep the old look.
    button.innerHTML = '<span class="sq-place-name sq-display d-block mb-1"></span><span class="d-block small text-secondary"></span>';
    button.querySelector(".sq-place-name").textContent = place.name;
    const people = place.npcs.map((npc) => npc.name).join(", ");
    button.querySelector(".small").textContent = [people, placeText(place)].filter(Boolean).join(" · ");
    list.append(button);
  }
}

function questItem(quest) {
  const item = document.createElement("li");
  item.className = "sq-skill-row";
  item.innerHTML = `
    <div class="d-flex justify-content-between align-items-start gap-2">
      <h4 class="h6 mb-1"></h4>
      <span class="sq-quest-status" data-status="${quest.status}"></span>
    </div>
    <p class="small mb-2"></p>`;
  item.querySelector("h4").textContent = quest.title;
  item.querySelector(".sq-quest-status").textContent = QUEST_STATUS_LABELS[quest.status] ?? quest.status;
  item.querySelector("p").textContent = quest.summary;
  if (recommended?.id === quest.id) {
    const note = document.createElement("p");
    note.className = "sq-recommended small mb-2";
    note.innerHTML = "<strong>Suggested for you.</strong> ";
    note.append(recommended.recommendation_reason);
    item.querySelector("p").after(note);
  }

  if (quest.status === "available") {
    // A button that can only be refused would be a trap: the active quest comes first
    item.append(active ? finishFirstNote(active) : startQuestControl(quest.id, "btn btn-sm btn-primary"));
  } else if (quest.status === "active") {
    const link = document.createElement("a");
    link.className = "btn btn-sm btn-outline-primary";
    link.href = dialogueUrl(quest.id);
    link.textContent = ACTION.continueQuest;
    item.append(link);
  } else if (quest.status === "locked") {
    // The real reason, as in the quest journal: a decision can also close a quest for good (#119)
    const lock = document.createElement("p");
    lock.className = "sq-lock-reason small mb-0";
    lock.textContent = questsById.get(quest.id)?.locked_reason ?? "Unlocks as the story moves on.";
    item.append(lock);
  }
  return item;
}

function showPlace(slug) {
  const place = places.get(slug);
  if (!place) return;

  detail.className = `sq-panel sq-index-card sq-line-tag mb-4 sq-${place.slug}`;
  detail.innerHTML = `
    <h2 class="h4 mb-2"></h2>
    <p class="place-description"></p>
    <h3 class="sq-panel-title mb-2">People here</h3>
    <ul class="list-unstyled d-grid gap-2 mb-3 place-npcs"></ul>
    <h3 class="sq-panel-title mb-0">Quests</h3>
    <ul class="list-unstyled mb-0 place-quests"></ul>`;
  detail.querySelector("h2").textContent = place.name;
  detail.querySelector(".place-description").textContent = place.description;

  const npcs = detail.querySelector(".place-npcs");
  for (const npc of place.npcs) {
    const item = document.createElement("li");
    item.className = "d-flex align-items-center gap-2";
    item.innerHTML = `<img class="sq-portrait sq-portrait-sm sq-${place.slug}" src="${portraitUrl(npc.slug)}" alt=""><span><strong></strong> · <span class="npc-role"></span></span>`;
    item.querySelector("strong").textContent = npc.name;
    item.querySelector(".npc-role").textContent = npc.role;
    const partner = chatPartners.get(npc.slug);
    if (partner) {
      // A finished quest's character can be talked to again, with no goals (#139)
      const chat = document.createElement("a");
      chat.className = "btn btn-sm btn-outline-primary ms-auto";
      chat.href = partner.open_chat_id ? chatUrl(partner.open_chat_id) : "/pages/chat.html";
      chat.textContent = partner.open_chat_id ? "Continue chat" : "Chat";
      chat.setAttribute("aria-label", `${chat.textContent} with ${npc.name}`);
      item.append(chat);
    }
    npcs.append(item);
  }

  const quests = detail.querySelector(".place-quests");
  if (!place.quests.length) {
    quests.innerHTML = '<li class="text-secondary small pt-2">No quests here yet.</li>';
  }
  place.quests.forEach((quest) => quests.append(questItem(quest)));

  detail.hidden = false;
  detail.focus();
}

document.addEventListener("click", (event) => {
  const trigger = event.target.closest(".sq-place[data-location], .sq-place-button");
  if (trigger) {
    event.preventDefault();
    showPlace(trigger.dataset.location);
  }
});

async function loadMap() {
  try {
    // The map works without the chat list: a failed request only hides the Chat buttons
    const [locations, quests, chats] = await Promise.all([
      getLocations(),
      getQuests(),
      getChatOptions().catch(() => null),
    ]);
    chatPartners = new Map((chats?.partners ?? []).map((partner) => [partner.npc_slug, partner]));
    recommended = quests.find((quest) => quest.recommended) ?? null;
    active = quests.find((quest) => quest.status === "active") ?? null;
    questsById = new Map(quests.map((quest) => [quest.id, quest]));
    places = new Map(locations.map((place) => [place.slug, place]));
    drawMap();
    showNextPlace();
    drawList();
  } catch (error) {
    showAlert(alertBox, "The city map could not be loaded. Refresh the page to try again.");
    document.querySelectorAll("[data-place-status]").forEach((status) => {
      status.textContent = "Unavailable";
    });
    handleApiError(error);
  } finally {
    loading.hidden = true;
  }
}

loadMap();
