// All my mistakes (#134): every mistake of the player, newest first, filtered by skill and paged
// with "Load more". The skill stays in the address (?category=...), so a reload keeps it. This page
// only reads: replaying mistakes belongs to the review deck.

import { getLearningErrors, handleApiError } from "../api.js";
import { ERRORS_PAGE_SIZE, categoryFromSearch, countText, hasMore, searchFor } from "../components/error-list.js";
import { explanationNote } from "../components/explanation.js";
import { showAlert } from "../components/form.js";
import { emptyNote } from "../components/page-state.js";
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
  shown: 0,
  // Answers of an older request are dropped when the player changed the skill meanwhile
  request: 0,
};

function formatDate(value) {
  return new Date(value).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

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
  link.href = dialogueUrl(error.quest_id);
  link.textContent = "Open conversation";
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

async function load({ append }) {
  const request = ++state.request;
  alertBox.hidden = true;
  loadMore.disabled = true;
  loading.hidden = false;
  if (!append) {
    list.replaceChildren();
    state.shown = 0;
    loadMore.hidden = true;
    count.textContent = "";
  }
  try {
    const page = await getLearningErrors(ERRORS_PAGE_SIZE, { category: state.category, offset: state.shown });
    if (request !== state.request) return;
    const items = page.errors.map(errorItem);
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
    if (append) items[0]?.focus();
    loadMore.hidden = !hasMore(state.shown, page.total) || !items.length;
  } catch (error) {
    if (request !== state.request) return;
    showAlert(alertBox, "Your mistakes could not be loaded. Try again.");
    handleApiError(error);
    // A failed "Load more" can be tried again
    loadMore.hidden = !append;
  } finally {
    if (request === state.request) {
      loading.hidden = true;
      loadMore.disabled = false;
    }
  }
}

filter.addEventListener("change", () => {
  state.category = categoryFromSearch(`?category=${filter.value}`);
  history.replaceState(null, "", window.location.pathname + searchFor(state.category));
  load({ append: false });
});
loadMore.addEventListener("click", () => load({ append: true }));

buildFilter();
load({ append: false });
