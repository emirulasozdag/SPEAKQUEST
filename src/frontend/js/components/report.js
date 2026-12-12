// Pure helpers for the printable learning report. No DOM here, so Node can test them.

import { hasScore, skillLabel, statusText } from "./skills.js";

// How many of the latest mistakes the report lists
export const MISTAKES_IN_REPORT = 5;

export const EMPTY_TEXT = {
  quests: "You have not completed a quest yet.",
  skills: "Your skills appear here after your first conversations.",
  mistakes: "No mistakes recorded yet. Keep talking and they will show up here with their corrections.",
  focus: "A study focus appears after you have practised a skill.",
};

export function formatReportDate(date) {
  return date.toLocaleDateString("en-GB");
}

export function questsSummary(completed, total) {
  return `${completed} of ${total} ${total === 1 ? "quest" : "quests"} completed`;
}

export function completedQuests(quests) {
  return quests.filter((quest) => quest.status === "completed");
}

// The score and status exactly as the Learning Engine reports them; a skill that was neither
// practised nor tested has no score
export function skillRow(skill) {
  return {
    name: skillLabel(skill.category),
    score: hasScore(skill) ? `${skill.score} / 100` : "–",
    status: statusText(skill),
  };
}

// The API lists mistakes newest first and does not rank them, so the report shows the latest few
export function latestMistakes(errors, limit = MISTAKES_IN_REPORT) {
  return errors.slice(0, limit).map((error) => ({
    original: error.original,
    corrected: error.corrected,
    category: skillLabel(error.category),
  }));
}

export function hasAnyData(skills) {
  return skills.some(hasScore);
}
