// Quest journal (#122): the story's table of contents. Every quest sits in its chapter
// ("Chapter 2 · Settling In"), with its status, reward, why a locked quest is still locked and why
// the Adaptive Quest Engine suggests the next one. Everything shown comes from the API.

import { getLocations, getQuests, getStoryEnding, handleApiError } from "../api.js";
import { ACTION } from "../components/actions.js";
import { showAlert } from "../components/form.js";
import { emptyNote } from "../components/page-state.js";
import {
  ENDING_PAGE,
  MAP_PAGE,
  QUEST_STATUS_LABELS,
  RECOMMENDATION_HEADING,
  chapterName,
  dialogueUrl,
  groupByChapter,
} from "../components/quests.js";
import { skillLabel } from "../components/skills.js";

const loading = document.querySelector("#journal-loading");
const content = document.querySelector("#journal-content");
const alertBox = document.querySelector("#journal-alert");

function formatDate(value) {
  return new Date(value).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

function questMeta(quest, place) {
  const npc = place?.npcs.find((item) => item.slug === quest.npc_slug);
  if (quest.status === "completed") {
    const when = quest.completed_at ? `Completed ${formatDate(quest.completed_at)}` : "Completed";
    return [place?.name, npc?.name, when, `+${quest.reward_xp} XP`];
  }
  const practises = `Practises ${quest.target_skills.map(skillLabel).join(", ")}`;
  return [place?.name, npc?.name, practises, `Reward: ${quest.reward_xp} XP`];
}

function questAction(quest) {
  if (quest.status === "active") return { href: dialogueUrl(quest.id), label: ACTION.continueQuest, primary: true };
  if (quest.status === "available") return { href: MAP_PAGE, label: ACTION.openMap, primary: quest.recommended };
  if (quest.status === "completed") return { href: dialogueUrl(quest.id), label: "Read the conversation" };
  return null;
}

function questEntry(quest, places) {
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
  const action = questAction(quest);
  if (action) {
    const link = document.createElement("a");
    link.className = `btn btn-sm mt-2 ${action.primary ? "btn-primary" : "btn-outline-primary"}`;
    link.href = action.href;
    link.textContent = action.label;
    entry.append(link);
  }
  return entry;
}

function showChapters(chapters, places) {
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
    section.append(heading, ...chapter.quests.map((quest) => questEntry(quest, places)));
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
    body.innerHTML = '<p class="small text-secondary mb-1"></p><p class="sq-journal-next-title mb-2"></p><a class="btn btn-sm"></a>';
    body.querySelector(".small").textContent = chapterName(next);
    body.querySelector(".sq-journal-next-title").textContent = next.title;
    const link = body.querySelector("a");
    const action = questAction(next);
    link.href = action.href;
    link.textContent = action.label;
    link.classList.add("btn-primary");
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

async function loadJournal() {
  try {
    const [quests, locations] = await Promise.all([getQuests(), getLocations()]);
    const places = new Map(locations.map((place) => [place.slug, place]));
    const open = quests.some((quest) => quest.status === "active" || quest.status === "available");
    // Only asked once nothing is left to play
    const ending = open ? null : await getStoryEnding();
    showChapters(groupByChapter(quests), places);
    showTotals(quests);
    showNext(quests, ending);
    content.hidden = false;
  } catch (error) {
    showAlert(alertBox, "Your quests could not be loaded. Refresh the page to try again.");
    handleApiError(error);
  } finally {
    loading.hidden = true;
  }
}

loadJournal();
