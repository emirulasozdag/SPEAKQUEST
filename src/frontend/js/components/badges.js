// Badges and the daily streak (#93). The API decides what is earned; this file only draws it.

import { showToast } from "./toast.js";

// A toast for each badge a message or a finished quest has just earned
export function announceBadges(badges) {
  for (const badge of badges ?? []) {
    showToast(`${badge.icon} New badge: ${badge.title}. ${badge.description}`);
  }
}

function streakText(streak) {
  if (streak.current === 0) {
    return "Send a message to someone in the city to start a streak.";
  }
  const days = streak.current === 1 ? "1 day" : `${streak.current} days`;
  return streak.practised_today
    ? `${days} in a row. Come back tomorrow to keep it going.`
    : `${days} in a row. Practise today to keep your streak.`;
}

export function showStreak(element, streak) {
  element.replaceChildren();
  const count = document.createElement("p");
  count.className = "sq-streak-count mb-0";
  const flame = document.createElement("span");
  flame.setAttribute("aria-hidden", "true");
  flame.textContent = "🔥 ";
  const number = document.createElement("strong");
  number.textContent = String(streak.current);
  count.append(flame, number, " day streak");
  const text = document.createElement("p");
  text.className = "small text-secondary mb-1";
  text.textContent = streakText(streak);
  const best = document.createElement("p");
  best.className = "small text-secondary mb-0";
  best.textContent = `Longest streak: ${streak.longest} ${streak.longest === 1 ? "day" : "days"}`;
  element.append(count, text, best);
}

export function showBadges(list, badges) {
  list.replaceChildren();
  for (const badge of badges) {
    const item = document.createElement("li");
    item.className = `sq-badge ${badge.earned ? "is-earned" : "is-locked"}`;
    const icon = document.createElement("span");
    icon.className = "sq-badge-icon";
    icon.setAttribute("aria-hidden", "true");
    icon.textContent = badge.icon;
    const body = document.createElement("div");
    const title = document.createElement("p");
    title.className = "sq-badge-title mb-0";
    title.textContent = badge.title;
    const detail = document.createElement("p");
    detail.className = "small mb-0";
    detail.textContent = badge.description;
    const state = document.createElement("p");
    state.className = "small text-secondary mb-0";
    state.textContent = badge.earned
      ? `Earned ${new Date(badge.earned_at).toLocaleDateString("en-GB")}`
      : `Not earned yet: ${badge.progress} of ${badge.target}`;
    body.append(title, detail, state);
    item.append(icon, body);
    list.append(item);
  }
}
