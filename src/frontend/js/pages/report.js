// Printable learning report. Every number and text comes from the API; nothing is scored here.

import {
  ApiError,
  getLearningErrors,
  getProgress,
  getProfile,
  getQuests,
  getRecommendations,
  getSkills,
  handleApiError,
} from "../api.js";
import { emptyNote } from "../components/page-state.js";
import { showAlert } from "../components/form.js";
import {
  EMPTY_TEXT,
  completedQuests,
  hasAnyData,
  latestMistakes,
  questsSummary,
  skillRow,
} from "../components/report.js";
import { formatDate } from "../components/dates.js";
import { skillLabel } from "../components/skills.js";

const loading = document.querySelector("#report-loading");
const alertBox = document.querySelector("#report-alert");
const content = document.querySelector("#report-content");

document.querySelector("#print-button").addEventListener("click", () => window.print());

function text(tag, value, className) {
  const element = document.createElement(tag);
  element.textContent = value;
  if (className) element.className = className;
  return element;
}

function showHeader(profile, progress) {
  document.querySelector("#report-player").textContent =
    `${profile.character_name} · Level ${progress.level} · ${progress.xp} XP`;
  document.querySelector("#report-date").textContent = `Report created on ${formatDate(new Date())}`;
}

function showQuests(progress, quests) {
  document.querySelector("#report-quests-summary").textContent = questsSummary(progress.completed_quests, progress.total_quests);
  const done = completedQuests(quests);
  const list = document.querySelector("#report-quest-list");
  const empty = document.querySelector("#report-quests-empty");
  list.replaceChildren(...done.map((quest) => text("li", quest.title)));
  list.hidden = !done.length;
  empty.textContent = EMPTY_TEXT.quests;
  empty.hidden = done.length > 0;
}

function showSkills(skills) {
  const body = document.querySelector("#report-skill-rows");
  if (!skills.length) {
    const row = body.insertRow();
    const cell = row.insertCell();
    cell.colSpan = 3;
    cell.textContent = EMPTY_TEXT.skills;
    return;
  }
  body.replaceChildren(
    ...skills.map((skill) => {
      const data = skillRow(skill);
      const row = document.createElement("tr");
      const name = text("th", data.name);
      name.scope = "row";
      row.append(name, text("td", data.score), text("td", data.status));
      return row;
    }),
  );
}

function showMistakes(errors) {
  const list = document.querySelector("#report-mistake-list");
  const items = latestMistakes(errors);
  if (!items.length) {
    list.replaceChildren(emptyNote(EMPTY_TEXT.mistakes, "li"));
    return;
  }
  list.replaceChildren(
    ...items.map((item) => {
      const entry = document.createElement("li");
      entry.className = "mb-2";
      entry.append(
        text("span", item.original, "sq-wrong"),
        " → ",
        text("span", item.corrected, "sq-right"),
        text("span", ` (${item.category})`, "small text-secondary"),
      );
      return entry;
    }),
  );
}

function showFocus(target) {
  const focus = document.querySelector("#report-focus");
  focus.textContent = target ? `${skillLabel(target.category)}. ${target.message}` : EMPTY_TEXT.focus;
}

async function optionalTarget() {
  try {
    return (await getRecommendations()).target;
  } catch (error) {
    // The recommendation needs a character; the rest of the report does not
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
}

async function loadReport() {
  try {
    const [profile, progress, quests, skills, errors] = await Promise.all([
      getProfile(),
      getProgress(),
      getQuests(),
      getSkills(),
      getLearningErrors(),
    ]);
    showHeader(profile, progress);
    showQuests(progress, quests);
    showSkills(skills.skills);
    showMistakes(errors.errors);
    showFocus(hasAnyData(skills.skills) ? await optionalTarget() : null);
    content.hidden = false;
  } catch (error) {
    showAlert(alertBox, "Your report could not be loaded. Refresh the page to try again.");
    handleApiError(error);
  } finally {
    loading.hidden = true;
  }
}

loadReport();
