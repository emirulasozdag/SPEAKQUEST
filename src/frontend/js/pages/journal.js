// Quest journal (#122): the story's table of contents. Every quest sits in its chapter
// ("Chapter 2 · Settling In"), with its status, reward, why a locked quest is still locked and why
// the Adaptive Quest Engine suggests the next one. Everything shown comes from the API.

import { ApiError, getDecisions, getLocations, getMyWords, getQuests, getStoryEnding, handleApiError } from "../api.js";
import { ACTION } from "../components/actions.js";
import { formatDate } from "../components/dates.js";
import { showAlert } from "../components/form.js";
import { emptyNote } from "../components/page-state.js";
import { finishFirstNote, startQuestControl } from "../components/quest-start.js";
import {
  ENDING_PAGE,
  QUEST_STATUS_LABELS,
  RECOMMENDATION_HEADING,
  chapterName,
  dialogueUrl,
  groupByChapter,
} from "../components/quests.js";
import { skillLabel } from "../components/skills.js";
import { chosenOnly } from "../components/story-view.js";
import { wordCard } from "../components/word-card.js";

const loading = document.querySelector("#journal-loading");
const content = document.querySelector("#journal-content");
const alertBox = document.querySelector("#journal-alert");

function questMeta(quest, place) {
  const npc = place?.npcs.find((item) => item.slug === quest.npc_slug);
  if (quest.status === "completed") {
    const when = quest.completed_at ? `Completed ${formatDate(quest.completed_at)}` : "Completed";
    return [place?.name, npc?.name, when, `+${quest.reward_xp} XP`];
  }
  const practises = `Practises ${quest.target_skills.map(skillLabel).join(", ")}`;
  return [place?.name, npc?.name, practises, `Reward: ${quest.reward_xp} XP`];
}

// Where the quest's button leads; an available quest starts right here instead (questControl)
function questAction(quest) {
  if (quest.status === "active") return { href: dialogueUrl(quest.id), label: ACTION.continueQuest };
  if (quest.status === "completed") return { href: dialogueUrl(quest.id), label: "Read the conversation" };
  return null;
}

// The button of a quest, or what to do before it can be started; null for a locked one
function questControl(quest, active, primary) {
  const look = `btn btn-sm mt-2 ${primary ? "btn-primary" : "btn-outline-primary"}`;
  if (quest.status === "available") return active ? finishFirstNote(active) : startQuestControl(quest.id, look);
  const action = questAction(quest);
  if (!action) return null;
  const link = document.createElement("a");
  link.className = look;
  link.href = action.href;
  link.textContent = action.label;
  return link;
}

function questEntry(quest, places, active) {
  const place = places.get(quest.location_slug);
  const entry = document.createElement("article");
  entry.className = "sq-journal-entry";
  entry.dataset.status = quest.status;
  if (quest.recommended) entry.classList.add("is-suggested");
  entry.innerHTML = `
    <div class="d-flex justify-content-between align-items-start gap-2 mb-1">
      <h3 class="sq-journal-quest mb-0"></h3>
      <span class="sq-quest-status"></span>
    </div>
    <p class="mb-1 quest-summary"></p>
    <p class="small text-secondary mb-0 quest-meta"></p>`;
  entry.querySelector("h3").textContent = quest.title;
  const status = entry.querySelector(".sq-quest-status");
  status.dataset.status = quest.status;
  status.textContent = QUEST_STATUS_LABELS[quest.status] ?? quest.status;
  entry.querySelector(".quest-summary").textContent = quest.summary;
  entry.querySelector(".quest-meta").textContent = questMeta(quest, place).filter(Boolean).join(" · ");

  if (quest.recommended && quest.recommendation_reason) {
    const why = document.createElement("div");
    why.className = "sq-recommended mt-2";
    why.innerHTML = '<p class="small fw-bold mb-1"></p><p class="mb-0"></p>';
    why.querySelector(".fw-bold").textContent = RECOMMENDATION_HEADING;
    why.querySelector(".mb-0").textContent = quest.recommendation_reason;
    entry.append(why);
  }
  if (quest.status === "locked" && quest.locked_reason) {
    const lock = document.createElement("p");
    lock.className = "sq-lock-reason mt-2 mb-0";
    lock.innerHTML = '<span class="fw-bold">What opens it: </span><span></span>';
    lock.lastElementChild.textContent = quest.locked_reason;
    entry.append(lock);
  }
  const control = questControl(quest, active, quest.status === "active" || quest.recommended);
  if (control) entry.append(control);
  return entry;
}

function showChapters(chapters, places, active) {
  const pages = document.querySelector("#journal-chapters");
  const contents = document.querySelector("#journal-contents");
  pages.replaceChildren();
  contents.replaceChildren();
  for (const chapter of chapters) {
    const id = `chapter-${chapter.number}`;
    const section = document.createElement("section");
    section.className = "sq-journal-chapter";
    section.setAttribute("aria-labelledby", `${id}-title`);
    section.id = id;
    const heading = document.createElement("h2");
    heading.className = "sq-journal-chapter-title";
    heading.id = `${id}-title`;
    heading.textContent = chapterName(chapter);
    section.append(heading, ...chapter.quests.map((quest) => questEntry(quest, places, active)));
    pages.append(section);

    const done = chapter.quests.filter((quest) => quest.status === "completed").length;
    const item = document.createElement("li");
    item.innerHTML = '<a class="sq-contents-link"><span class="sq-contents-name"></span><span class="sq-contents-count"></span></a>';
    item.querySelector("a").href = `#${id}`;
    item.querySelector(".sq-contents-name").textContent = chapterName(chapter);
    item.querySelector(".sq-contents-count").textContent = `${done} of ${chapter.quests.length} done`;
    if (done === chapter.quests.length) item.classList.add("is-done");
    contents.append(item);
  }
  if (!chapters.length) pages.append(emptyNote("No quests in the city yet."));
}

function showTotals(quests) {
  const count = (status) => quests.filter((quest) => quest.status === status).length;
  const open = count("active") + count("available");
  document.querySelector("#journal-totals").textContent =
    `${count("completed")} completed · ${open} open · ${count("locked")} locked`;
}

// Left page: the quest to play now (the active one, else the suggested one), or the ending
function showNext(quests, ending) {
  const box = document.querySelector("#journal-next");
  const body = document.querySelector("#journal-next-body");
  const next = quests.find((quest) => quest.status === "active") ?? quests.find((quest) => quest.recommended);
  if (next) {
    body.innerHTML = '<p class="small text-secondary mb-1"></p><p class="sq-journal-next-title mb-0"></p>';
    body.querySelector(".small").textContent = chapterName(next);
    body.querySelector(".sq-journal-next-title").textContent = next.title;
    body.append(questControl(next, null, true));
    box.hidden = false;
  } else if (ending) {
    body.innerHTML = `
      <div class="sq-ending">
        <p class="small text-secondary mb-1">Your story has ended</p>
        <p class="sq-journal-next-title mb-1"></p>
        <p class="mb-2 ending-summary"></p>
        <a class="btn btn-sm btn-primary" href="${ENDING_PAGE}">${ACTION.seeEnding}</a>
      </div>`;
    body.querySelector(".sq-journal-next-title").textContent = ending.title;
    body.querySelector(".ending-summary").textContent = ending.summary;
    box.hidden = false;
  }
}

// Left page: what the player chose in the story so far, in the order it was played. The ending
// already lists the choices; before it, every finished quest is asked for its own. A bonus: when it
// cannot be loaded, the journal works without it
async function loadChoices(quests, ending) {
  try {
    const finished = quests
      .filter((quest) => quest.status === "completed")
      .sort((a, b) => (a.completed_at ?? "").localeCompare(b.completed_at ?? ""));
    const choices = ending
      ? ending.decisions
      : (await Promise.all(finished.map(async (quest) => chosenOnly(quest.title, await getDecisions(quest.id))))).flat();
    if (!choices.length) return;
    document.querySelector("#journal-choices-list").replaceChildren(
      ...choices.map((choice) => {
        const item = document.createElement("li");
        item.className = "sq-decision";
        const quest = document.createElement("p");
        quest.className = "small text-secondary mb-0";
        quest.textContent = choice.quest_title;
        const text = document.createElement("p");
        text.className = "fw-bold mb-0";
        text.textContent = choice.choice;
        item.append(quest, text);
        return item;
      }),
    );
    document.querySelector("#journal-choices").hidden = false;
  } catch (error) {
    // Only a lost login or a bug needs the usual handling
    if (!(error instanceof ApiError) || error.status === 401) handleApiError(error);
  }
}

// ---------- My words (#121): the London notes of the quests played so far ----------

const tabs = [...document.querySelectorAll("#journal-tabs [role=tab]")];
// The request for My words: kept while it runs or after it worked, dropped when it fails so that
// opening the tab again tries once more
let wordsRequest = null;

function wordsSection(quest) {
  const section = document.createElement("section");
  section.className = "sq-words-quest";
  const id = `words-${quest.quest_id}`;
  section.setAttribute("aria-labelledby", id);
  const heading = document.createElement("h2");
  heading.className = "sq-page-heading";
  heading.id = id;
  heading.textContent = quest.quest_title;
  const where = document.createElement("p");
  where.className = "small text-secondary mb-2";
  where.textContent = [chapterName({ chapter: quest.chapter, chapter_title: quest.chapter_title }), quest.location_name]
    .filter(Boolean)
    .join(" · ");
  const list = document.createElement("ul");
  list.className = "sq-word-cards list-unstyled mb-0";
  list.append(...quest.notes.map(wordCard));
  section.append(heading, where, list);
  return section;
}

function loadWords() {
  wordsRequest ??= showWords();
  return wordsRequest;
}

async function showWords() {
  const list = document.querySelector("#words-list");
  const wait = document.querySelector("#words-loading");
  wait.hidden = false;
  try {
    const { quests } = await getMyWords();
    list.replaceChildren(
      ...(quests.length ? quests.map(wordsSection) : [emptyNote("No words yet. Start a quest and its London notes will be collected here.")]),
    );
  } catch (error) {
    wordsRequest = null;
    list.replaceChildren(emptyNote("Your words could not be loaded. Open this tab again to try once more."));
    handleApiError(error);
  } finally {
    wait.hidden = true;
  }
}

function selectTab(tab, { focus = false } = {}) {
  for (const item of tabs) {
    const selected = item === tab;
    item.setAttribute("aria-selected", String(selected));
    item.tabIndex = selected ? 0 : -1;
    document.getElementById(item.getAttribute("aria-controls")).hidden = !selected;
  }
  if (focus) tab.focus();
  // The address says which tab is open, so a link (or the Back button) can come back to it
  history.replaceState(null, "", tab.id === "tab-words" ? "#words" : window.location.pathname);
  if (tab.id === "tab-words") loadWords();
}

function setUpTabs() {
  for (const tab of tabs) {
    tab.addEventListener("click", () => selectTab(tab));
    // Arrow keys move between the tabs (the ARIA tabs pattern)
    tab.addEventListener("keydown", (event) => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
      if (!step) return;
      event.preventDefault();
      selectTab(tabs[(tabs.indexOf(tab) + step + tabs.length) % tabs.length], { focus: true });
    });
  }
  document.querySelector("#journal-tabs").hidden = false;
  if (window.location.hash === "#words") selectTab(document.querySelector("#tab-words"));
}

async function loadJournal() {
  try {
    const [quests, locations] = await Promise.all([getQuests(), getLocations()]);
    const places = new Map(locations.map((place) => [place.slug, place]));
    const open = quests.some((quest) => quest.status === "active" || quest.status === "available");
    // Only asked once nothing is left to play
    const ending = open ? null : await getStoryEnding();
    showChapters(groupByChapter(quests), places, quests.find((quest) => quest.status === "active") ?? null);
    showTotals(quests);
    showNext(quests, ending);
    content.hidden = false;
    setUpTabs();
    await loadChoices(quests, ending);
  } catch (error) {
    showAlert(alertBox, "Your quests could not be loaded. Refresh the page to try again.");
    handleApiError(error);
  } finally {
    loading.hidden = true;
  }
}

loadJournal();
