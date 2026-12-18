// Shared wording and links for quests, so the dashboard and the map describe them the same way.

export const QUEST_STATUS_LABELS = {
  locked: "Locked",
  available: "Available",
  active: "In progress",
  completed: "Completed",
};

export function dialogueUrl(questId) {
  return `/pages/dialogue.html?quest=${encodeURIComponent(questId)}`;
}

export function avatarUrl(avatar) {
  return `/assets/avatars/avatar-${avatar}.svg`;
}

export function portraitUrl(npcSlug) {
  return `/assets/portraits/${npcSlug}.svg`;
}

export const MAP_PAGE = "/pages/map.html";
export const JOURNAL_PAGE = "/pages/journal.html";
export const ENDING_PAGE = "/pages/ending.html";

// Heading above the Adaptive Quest Engine's reason, the same on the dashboard and in the journal
export const RECOMMENDATION_HEADING = "Why this quest was suggested for you";

// "Chapter 2 · Settling In" (#122). Takes a quest from the API or a chapter of groupByChapter().
export function chapterName(item) {
  const number = item.chapter ?? item.number;
  const title = item.chapter_title ?? item.title;
  return title ? `Chapter ${number} · ${title}` : `Chapter ${number}`;
}

// Quests by chapter, in chapter order; within a chapter the API's story order is kept
export function groupByChapter(quests) {
  const chapters = new Map();
  for (const quest of quests) {
    if (!chapters.has(quest.chapter)) {
      chapters.set(quest.chapter, { number: quest.chapter, title: quest.chapter_title, quests: [] });
    }
    chapters.get(quest.chapter).quests.push(quest);
  }
  return [...chapters.values()].sort((a, b) => a.number - b.number);
}
