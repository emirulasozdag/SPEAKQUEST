// Practice history (#186): the finished rounds of the exercise workshop, a chart of how they went,
// and rounds of the questions the player got wrong last time. "?round=12" shows one old round with
// every question and answer. The server counts and checks everything; this page only shows it.

import {
  ApiError,
  getExerciseHistory,
  getExerciseOptions,
  getExerciseProgress,
  getExerciseRound,
  handleApiError,
  startMistakesRound,
} from "../api.js";
import { formatDate } from "../components/dates.js";
import { explanationNote } from "../components/explanation.js";
import { showAlert } from "../components/form.js";
import { emptyNote } from "../components/page-state.js";
import { PRACTICE_PAGE, instruction, isOptions, isRound, roundIdFrom, sentenceNotes } from "../components/practice.js";
import {
  HISTORY_PAGE_SIZE,
  chartShape,
  firstChartSkill,
  hasTried,
  historyUrl,
  isHistory,
  isPlayed,
  isProgress,
  leftOutText,
  mistakeSetText,
  mistakeSets,
  nearestPoint,
  outcomeText,
  percentRight,
  roundNumber,
  roundScore,
  roundTitle,
  seriesNumber,
} from "../components/practice-history.js";
import { correction, pairList, sentenceNodes, textElement } from "../components/practice-view.js";
import { SKILLS, skillLabel } from "../components/skills.js";

const CHARACTER_PAGE = "/pages/character.html";
const SVG_NS = "http://www.w3.org/2000/svg";

const byId = (id) => document.getElementById(id);
const alertBox = byId("history-alert");
const overview = byId("history-overview");
const more = byId("rounds-more");

// `rounds`: the finished rounds in the list, the newest first; `older`: how many the server has after them
const state = { progress: null, rounds: [], older: 0, busy: false };

/** `data` when it is what was asked for. */
function checked(data, isRight) {
  if (!isRight) throw new ApiError(0, "The answer of the server cannot be used.");
  return data;
}

const theOptions = async () => {
  const data = await getExerciseOptions();
  return checked(data, isOptions(data));
};
const theProgress = async () => {
  const data = await getExerciseProgress();
  return checked(data, isProgress(data));
};
const theHistory = async (before) => {
  const data = await getExerciseHistory(HISTORY_PAGE_SIZE, before);
  return checked(data, isHistory(data));
};

/** The newest rounds: at least `wanted` of them, and on to the round `opened`, when there are so many. */
async function theNewest(wanted, opened = null, tries = 3) {
  const rounds = [];
  let page;
  do {
    page = await theHistory(rounds.at(-1)?.id);
    rounds.push(...page.rounds);
  } while (page.older && page.rounds.length && (rounds.length < wanted || (opened !== null && rounds.at(-1).id > opened)));
  if (page.total === rounds.length + page.older) return { rounds, older: page.older };
  // A round that was finished between two pages belongs at the top: read them again
  if (tries <= 1) throw new ApiError(0, "The list changes faster than it can be read.");
  return theNewest(wanted, opened, tries - 1);
}

/** What the list was like when the player opened one of its rounds; only for the way back to it. */
function placeInTheList() {
  const [visit] = performance.getEntriesByType("navigation");
  // Opening the page again starts at the top
  if (visit?.type !== "back_forward") window.history.replaceState(null, "");
  const { shown = 0, opened = null } = window.history.state ?? {};
  return { shown, opened };
}

// ---------- Mistakes to practise ----------

// Not `disabled`: a disabled button loses the keyboard focus while it waits for the server
function setBusy(busy) {
  state.busy = busy;
  for (const button of overview.querySelectorAll("button")) button.setAttribute("aria-disabled", String(busy));
}

async function practiseMistakes(set = {}) {
  if (state.busy) return;
  setBusy(true);
  alertBox.hidden = true;
  try {
    await startMistakesRound(set.category, set.level);
    // The practice page opens the round that is open
    window.location.assign(PRACTICE_PAGE);
    return;
  } catch (error) {
    if (error instanceof ApiError && error.status === 409) {
      // Another tab opened a round, or the mistakes were practised there
      showAlert(alertBox, error.message, "warning");
      if (await refreshMistakes()) focusMistakes();
    } else if (error instanceof ApiError && (error.status === 0 || error.status >= 500)) {
      showAlert(alertBox, "We did not get an answer from the server. Please try again.", "warning");
    } else {
      handleApiError(error);
    }
  }
  setBusy(false);
}

async function refreshMistakes() {
  try {
    showMistakes(await theOptions());
    return true;
  } catch (error) {
    // The message about the round is there already; what the page shows is only a little old
    if (!(error instanceof ApiError)) throw error;
    return false;
  }
}

// The button that was pressed can be gone: the keyboard goes on with what can be done now
function focusMistakes() {
  const open = byId("history-open");
  const start = byId("mistakes-start");
  if (!open.hidden) open.querySelector("a").focus();
  else if (!start.hidden) byId("mistakes-all").focus();
  else byId("mistakes-text").focus();
}

function showMistakes(options) {
  const sets = mistakeSets(options);
  const open = options.open_round_id !== null;
  byId("history-open").hidden = !open;
  const text = sets.length
    ? "These are the questions you got wrong the last time you answered them. Get one right and it leaves this list."
    : "You have no mistakes left to practise. Well done!";
  byId("mistakes-text").textContent = hasTried(options) ? text : "You have not answered a question yet.";
  // One round at a time: the open one comes first
  byId("mistakes-start").hidden = !sets.length || open;
  byId("mistakes-sets").replaceChildren(
    ...sets.map((set) => {
      const button = textElement("button", mistakeSetText(set), "btn btn-sm btn-outline-primary");
      button.type = "button";
      button.addEventListener("click", () => practiseMistakes(set));
      const item = document.createElement("li");
      item.append(button);
      return item;
    }),
  );
  // One set alone needs no choice
  byId("mistakes-sets").hidden = sets.length < 2;
}

// ---------- Tables ----------

function table(caption, columns, rows) {
  const element = document.createElement("table");
  element.className = "table table-sm sq-practice-table mb-0";
  element.createCaption().textContent = caption;
  element.caption.className = "visually-hidden";
  const head = element.createTHead().insertRow();
  for (const column of columns) {
    const cell = textElement("th", column);
    cell.scope = "col";
    head.append(cell);
  }
  const body = element.createTBody();
  for (const [name, ...cells] of rows) {
    const row = body.insertRow();
    const first = textElement("th", name);
    first.scope = "row";
    row.append(first);
    for (const cell of cells) row.insertCell().append(cell);
  }
  return element;
}

function showTried(options) {
  const levels = options.skills[0].levels.map(({ level }) => level);
  const cell = ({ total, tried, known }) => {
    const box = document.createElement("span");
    if (!tried) {
      // Short, so that five columns fit on a phone
      const dash = textElement("span", "–", "text-secondary");
      dash.setAttribute("aria-hidden", "true");
      box.append(dash, textElement("span", "not yet", "visually-hidden"));
      return box;
    }
    box.append(`${tried}/${total}`, textElement("span", `${known} right`, "d-block small text-secondary"));
    return box;
  };
  const rows = options.skills.map((skill) => [skillLabel(skill.category), ...skill.levels.map(cell)]);
  byId("tried-table").replaceChildren(table("Questions tried and right, by skill and level", ["Skill", ...levels], rows));
}

// ---------- The chart (plain SVG) ----------

function svg(name, attributes = {}, text = "") {
  const element = document.createElementNS(SVG_NS, name);
  for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, String(value));
  element.textContent = text;
  return element;
}

function pointText(round) {
  return `${formatDate(round.finished_at)} · ${round.level} · ${roundScore(round)} (${percentRight(round)}%)`;
}

function showChart() {
  const category = byId("chart-skill").value;
  const { rounds } = state.progress.skills.find((skill) => skill.category === category);
  const host = byId("chart");
  const readout = byId("chart-readout");
  const none = !rounds.length;
  byId("chart-data").hidden = none;
  readout.hidden = none;
  byId("chart-about").hidden = none;
  if (none) {
    host.replaceChildren(emptyNote(`No answers in ${skillLabel(category)} yet. Finish a round and it will show up here.`));
    return;
  }
  const limit = state.progress.rounds_shown;
  byId("chart-about").textContent =
    `The share of right answers in your ${rounds.length < limit ? "" : `last ${limit} `}${skillLabel(category)} rounds, the oldest first. ` +
    "The level stands above the round where it changes: a new level often starts lower.";
  byId("chart-table").replaceChildren(
    table(
      `Your ${skillLabel(category)} rounds, the oldest first`,
      ["Day", "Level", "Right answers", "Share"],
      rounds.map((round) => [formatDate(round.finished_at), round.level, `${round.correct} of ${round.answered}`, `${percentRight(round)}%`]),
    ),
  );

  // Drawn at the real width, so the labels keep their size on a phone
  const width = Math.max(280, Math.round(host.clientWidth) || 720);
  const height = width < 500 ? 220 : 260;
  const { plot, points, levels, lines } = chartShape(rounds, width, height);
  const chart = svg("svg", { viewBox: `0 0 ${width} ${height}`, class: "sq-chart", "aria-hidden": "true" });
  for (const { percent, y } of lines) {
    chart.append(
      svg("line", { x1: plot.left, x2: plot.right, y1: y, y2: y, class: "sq-chart-grid" }),
      svg("text", { x: plot.left - 10, y: y + 4, "text-anchor": "end", class: "sq-chart-label" }, `${percent}%`),
    );
  }
  for (const { x, level, named } of levels) {
    chart.append(svg("line", { x1: x, x2: x, y1: plot.top - 6, y2: plot.bottom, class: "sq-chart-level" }));
    if (named) chart.append(svg("text", { x, y: plot.top - 12, "text-anchor": "middle", class: "sq-chart-label" }, level));
  }
  const day = (round) => new Date(round.finished_at).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
  const ends = points.length > 1 ? [[points[0], "start"], [points.at(-1), "end"]] : [[points[0], "middle"]];
  for (const [{ x, round }, anchor] of ends) {
    chart.append(svg("text", { x, y: height - 8, "text-anchor": anchor, class: "sq-chart-label" }, day(round)));
  }
  const series = `sq-chart-series sq-series-${seriesNumber(category)}`;
  chart.append(svg("polyline", { points: points.map(({ x, y }) => `${x},${y}`).join(" "), class: series }));
  const dots = points.map(({ x, y }) => svg("circle", { cx: x, cy: y, r: 5, class: series }));
  chart.append(...dots);
  host.replaceChildren(chart);

  // The round under the finger or the mouse; the latest one until then
  const pick = (index) => {
    dots.forEach((dot, place) => dot.classList.toggle("is-picked", place === index));
    readout.textContent = pointText(rounds[index]);
  };
  const follow = (event) => {
    const box = chart.getBoundingClientRect();
    pick(nearestPoint(points, ((event.clientX - box.left) * width) / box.width));
  };
  chart.addEventListener("pointermove", follow);
  chart.addEventListener("pointerdown", follow);
  pick(points.length - 1);
}

function showProgress(progress) {
  state.progress = progress;
  const select = byId("chart-skill");
  select.replaceChildren(
    ...SKILLS.filter(({ id }) => progress.skills.some((skill) => skill.category === id)).map(({ id, label }) => {
      const option = textElement("option", label);
      option.value = id;
      return option;
    }),
  );
  select.value = firstChartSkill(progress) ?? select.options[0].value;
  showChart();
}

// ---------- The finished rounds ----------

function roundItem(round, newer) {
  const item = document.createElement("li");
  item.className = "sq-skill-row";
  const link = textElement("a", roundTitle(round), "fw-bold");
  link.href = historyUrl(round.id);
  const day = textElement("time", formatDate(round.finished_at));
  day.dateTime = round.finished_at;
  const total = state.rounds.length + state.older;
  link.append(textElement("span", `, ${day.textContent}, ${roundNumber({ total }, newer)}`, "visually-hidden"));
  // The browser's Back button comes back to this link
  link.addEventListener("click", () => window.history.replaceState({ shown: state.rounds.length, opened: round.id }, ""));
  const about = textElement("p", "", "small text-secondary mb-0");
  about.append(day, ` · ${roundScore(round)}`);
  item.append(link, about);
  return item;
}

function showRounds({ rounds, older }) {
  state.rounds = rounds;
  state.older = older;
  const total = rounds.length + older;
  byId("rounds-list").replaceChildren(...rounds.map(roundItem));
  byId("rounds-count").textContent = `Showing ${rounds.length} of ${total} ${total === 1 ? "round" : "rounds"}`;
  more.hidden = !older;
}

/** Put the keyboard on the round at this place in the list. */
function focusRound(index) {
  (byId("rounds-list").querySelectorAll("a")[index] ?? byId("rounds-list")).focus();
}

async function loadMore() {
  if (state.busy) return;
  setBusy(true);
  alertBox.hidden = true;
  try {
    const last = state.rounds.at(-1).id;
    const page = await theHistory(last);
    const rounds = [...state.rounds, ...page.rounds];
    const same = page.total === rounds.length + page.older;
    // Rounds were finished meanwhile: they belong at the top, so the list is read again
    showRounds(same ? { rounds, older: page.older } : await theNewest(rounds.length));
    // The keyboard goes on with the first round that was not there; without one the button may be gone
    focusRound(state.rounds.findIndex((round) => round.id < last));
  } catch (error) {
    showAlert(alertBox, "More rounds could not be loaded. Try again.");
    if (!(error instanceof ApiError && error.status === 0)) handleApiError(error);
  } finally {
    setBusy(false);
  }
}

// ---------- One old round ----------

function questionItem(exercise, index) {
  const item = document.createElement("li");
  item.className = "sq-skill-row";
  const { result } = exercise;
  const heading = textElement("h2", `Question ${index + 1} · `, "h6 fw-bold");
  heading.append(textElement("span", outcomeText(exercise), result ? (result.correct ? "sq-outcome-right" : "sq-outcome-wrong") : ""));
  const question = textElement("p", "", "sq-practice-sentence mb-1");
  if (exercise.type === "match") question.append(instruction(exercise));
  else if (exercise.type === "order") question.append(textElement("span", "Words: ", "sq-gap-hint"), exercise.words.join(" / "));
  else question.append(...sentenceNodes(exercise));
  item.append(heading, question);
  // The options say what the player could have chosen, also where they chose nothing
  if (exercise.type === "choice") item.append(textElement("p", `Options: ${exercise.options.join(" / ")}`, "small text-secondary mb-1"));
  if (!result) {
    if (exercise.type === "match") {
      item.append(
        textElement("p", `Lines: ${exercise.items.join(" / ")}`, "mb-1"),
        textElement("p", `Partners: ${exercise.partners.join(" / ")}`, "small text-secondary mb-1"),
      );
    }
    return item;
  }
  if (result.correct) {
    if (exercise.type === "match") item.append(pairList(result));
    else if (exercise.type !== "order") item.append(textElement("p", `Your answer: ${result.answer}`, "mb-1"));
  } else {
    item.append(correction(result));
  }
  item.append(
    ...sentenceNotes(exercise).map((note) => textElement("p", note, "mb-1")),
    explanationNote(result.explanation, "small d-block text-secondary", result.explanation_language),
  );
  return item;
}

async function showRound(roundId) {
  let round;
  try {
    round = await getExerciseRound(roundId);
    checked(round, isRound(round, roundId) && isPlayed(round));
  } catch (error) {
    if (!(error instanceof ApiError && error.status === 404)) throw error;
    showAlert(alertBox, "This round is not in your history.", "warning");
    window.history.replaceState(null, "", window.location.pathname);
    await showOverview();
    return;
  }
  if (round.status === "active") {
    // Not history yet: it is played on the practice page
    window.location.replace(PRACTICE_PAGE);
    return;
  }
  byId("round-title").textContent = roundTitle(round);
  document.title = `${roundTitle(round)} – Practice history – SpeakQuest`;
  // The same day and numbers as in the list, also when questions have changed since
  byId("round-score").textContent = `${formatDate(round.finished_at)} · ${roundScore(round.played)}`;
  const leftOut = byId("round-left-out");
  leftOut.textContent = leftOutText(round.left_out);
  leftOut.hidden = !leftOut.textContent;
  byId("round-questions").replaceChildren(...round.exercises.map(questionItem));
  byId("history-round").hidden = false;
}

// ---------- Opening the page ----------

async function showOverview() {
  const { shown, opened } = placeInTheList();
  const [options, history, progress] = await Promise.all([theOptions(), theNewest(shown, opened), theProgress()]);
  if (!history.rounds.length) {
    byId("empty-start").textContent = options.open_round_id === null ? "Start your first round" : "Go on with your round";
    byId("history-empty").hidden = false;
    return;
  }
  overview.hidden = false;
  showMistakes(options);
  showTried(options);
  showProgress(progress);
  showRounds(history);
  const place = history.rounds.findIndex((round) => round.id === opened);
  if (place >= 0) focusRound(place);
}

async function load() {
  const roundId = roundIdFrom(window.location.search);
  try {
    await (roundId ? showRound(roundId) : showOverview());
  } catch (error) {
    if (error instanceof ApiError && error.status === 409) {
      // No character yet: creating one is the first step of the game
      window.location.replace(CHARACTER_PAGE);
      return;
    }
    overview.hidden = true;
    showAlert(alertBox, "Your practice history could not be loaded. Refresh the page to try again.");
    if (!(error instanceof ApiError && (error.status === 0 || error.status >= 500))) handleApiError(error);
  } finally {
    byId("history-loading").hidden = true;
  }
}

byId("mistakes-all").addEventListener("click", () => practiseMistakes());
byId("chart-skill").addEventListener("change", showChart);
more.addEventListener("click", loadMore);
let resizing;
window.addEventListener("resize", () => {
  clearTimeout(resizing);
  resizing = setTimeout(() => state.progress && showChart(), 150);
});
load();
