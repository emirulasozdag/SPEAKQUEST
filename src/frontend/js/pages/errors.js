// All my mistakes (#134): every mistake of the player, newest first, filtered by skill and paged
// with "Load more". The skill stays in the address (?category=...), so a reload keeps it. This page
// only reads: replaying mistakes belongs to the review deck.

import { getLearningErrors, handleApiError } from "../api.js";
import { ACTION } from "../components/actions.js";
import { ERRORS_PAGE_SIZE, categoryFromSearch, countText, hasMore, searchFor } from "../components/error-list.js";
import { formatDate } from "../components/dates.js";
import { explanationNote } from "../components/explanation.js";
import { showAlert } from "../components/form.js";
import { emptyNote } from "../components/page-state.js";
import { CHAT_PAGE } from "../components/chat.js";
import { dialogueUrl } from "../components/quests.js";
import { SKILLS, skillLabel } from "../components/skills.js";

const alertBox = document.querySelector("#errors-alert");
const loading = document.querySelector("#errors-loading");
const list = document.querySelector("#errors-list");
const count = document.querySelector("#errors-count");
const filter = document.querySelector("#skill-filter");
const loadMore = document.querySelector("#load-more");

const state = {
  category: categoryFromSearch(window.location.search),
  // Mistakes on the page, and how many rows the API has already given: a new mistake made meanwhile
  // pushes rows down, so the next page can start with one already shown (those are skipped)
  shown: 0,
  fetched: 0,
  seen: new Set(),
  // Answers of an older request are dropped when the player changed the skill meanwhile
  request: 0,
  busy: false,
};

function errorItem(error) {
  const item = document.createElement("li");
  item.className = "sq-skill-row";
  item.tabIndex = -1;

  const skill = document.createElement("p");
  skill.className = "small fw-bold text-secondary mb-1";
  skill.textContent = skillLabel(error.category);

  const sentence = document.createElement("p");
  sentence.className = "mb-1";
  sentence.innerHTML = '<span class="sq-wrong"></span> → <span class="sq-right"></span>';
  sentence.querySelector(".sq-wrong").textContent = error.original;
  sentence.querySelector(".sq-right").textContent = error.corrected;

  const meta = document.createElement("p");
  meta.className = "small text-secondary mb-0";
  const time = document.createElement("time");
  time.dateTime = error.created_at;
  time.textContent = formatDate(error.created_at);
  const link = document.createElement("a");
  // A mistake made in a free chat belongs to no quest: the player's chats are on the chat page
  link.href = error.quest_id ? dialogueUrl(error.quest_id) : CHAT_PAGE;
  link.textContent = ACTION.viewConversation;
  const hidden = document.createElement("span");
  hidden.className = "visually-hidden";
  hidden.textContent = ` ${error.quest_title}`;
  link.append(hidden);
  meta.append(explanationNote(error.explanation, "d-block", error.explanation_language), `${error.quest_title} · `, time, " · ", link);

  item.append(skill, sentence, meta);
  return item;
}

function buildFilter() {
  const options = [{ id: "", label: "All skills" }, ...SKILLS];
  filter.replaceChildren(
    ...options.map(({ id, label }) => {
      const option = document.createElement("option");
      option.value = id;
      option.textContent = label;
      return option;
    }),
  );
  filter.value = state.category ?? "";
}

// Not `disabled`: a disabled button loses the keyboard focus while it waits for the API
function setBusy(busy) {
  state.busy = busy;
  loadMore.setAttribute("aria-disabled", String(busy));
  loadMore.classList.toggle("disabled", busy);
}

async function load({ append }) {
  const request = ++state.request;
  alertBox.hidden = true;
  setBusy(true);
  loading.hidden = false;
  if (!append) {
    list.replaceChildren();
    state.shown = 0;
    state.fetched = 0;
    state.seen.clear();
    loadMore.hidden = true;
    count.textContent = "";
  }
  try {
    const page = await getLearningErrors(ERRORS_PAGE_SIZE, { category: state.category, offset: state.fetched });
    if (request !== state.request) return;
    state.fetched += page.errors.length;
    const fresh = page.errors.filter((error) => !state.seen.has(error.id));
    fresh.forEach((error) => state.seen.add(error.id));
    const items = fresh.map(errorItem);
    list.append(...items);
    state.shown += items.length;
    if (!state.shown) {
      const text = state.category
        ? `No mistakes in ${skillLabel(state.category)} yet. Keep talking and they will show up here with their corrections.`
        : "No mistakes yet. Keep talking and they will show up here with their corrections.";
      list.replaceChildren(emptyNote(text, "li"));
      count.textContent = "";
    } else {
      count.textContent = countText(state.shown, page.total);
    }
    // After "Load more", keyboard and screen reader users continue with the first new mistake
    // (when nothing new arrived the button may disappear, so the list takes the focus)
    if (append) (items[0] ?? list).focus();
    loadMore.textContent = "Load more";
    loadMore.hidden = !hasMore(state.fetched, page.total) || !page.errors.length;
  } catch (error) {
    if (request !== state.request) return;
    showAlert(alertBox, "Your mistakes could not be loaded. Try again.");
    handleApiError(error);
    // The same button repeats the request that failed: the next page, or the first one
    loadMore.textContent = state.shown ? "Load more" : "Try again";
    loadMore.hidden = false;
  } finally {
    if (request === state.request) {
      loading.hidden = true;
      setBusy(false);
    }
  }
}

filter.addEventListener("change", () => {
  state.category = categoryFromSearch(`?category=${filter.value}`);
  history.replaceState(null, "", window.location.pathname + searchFor(state.category));
  load({ append: false });
});
loadMore.addEventListener("click", () => {
  if (!state.busy) load({ append: true });
});

list.tabIndex = -1;
buildFilter();
load({ append: false });
