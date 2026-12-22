// Badges, the daily streak (#93) and the weekly goal (#141). The API decides what is earned and
// counts the days; this file only draws them.

import { formatDate } from "./dates.js";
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

// Weeks start on Monday, in the order the API sends the days
const WEEK_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

function countDays(count) {
  return count === 1 ? "1 day" : `${count} days`;
}

// How the week is going, in one line. A missed day is never held against the player.
export function weekText(week) {
  const soFar = `${week.practised_days} of ${countDays(week.goal)}`;
  if (week.reached) {
    return week.practised_days > week.goal
      ? `You reached your weekly goal of ${countDays(week.goal)}, and practised on ${week.practised_days}!`
      : `You reached your weekly goal: ${soFar}!`;
  }
  if (!week.reachable) {
    return week.practised_days === 0
      ? `Your goal is ${countDays(week.goal)} a week. Any day still counts, and a new week starts on Monday.`
      : `${soFar} this week. Every day counts, and a new week starts on Monday.`;
  }
  if (week.practised_days === 0) {
    return `A new week. Any day is a good day to start: your goal is ${countDays(week.goal)}.`;
  }
  return `${soFar} this week. ${countDays(week.days_to_go)} to go.`;
}

// Each day of the week in words, for screen readers: the stamp and the ring only show it
export function dayLabels(days) {
  const today = days.findIndex((day) => day.is_today);
  return days.map((day, index) => {
    const name = index === today ? `${WEEK_DAYS[index]}, today` : WEEK_DAYS[index];
    if (day.practised) return `${name}: practised`;
    if (index === today) return `${name}: not yet`;
    return `${name}: ${index < today ? "no practice" : "still to come"}`;
  });
}

export function showWeek(element, week) {
  element.replaceChildren();
  element.hidden = !week;
  if (!week) return;

  const title = document.createElement("h3");
  title.className = "sq-week-title";
  title.textContent = "This week";
  const days = document.createElement("ol");
  days.className = "sq-week-days list-unstyled";
  const labels = dayLabels(week.days);
  week.days.forEach((day, index) => {
    const item = document.createElement("li");
    item.className = "sq-week-day";
    item.classList.toggle("is-practised", day.practised);
    item.classList.toggle("is-today", day.is_today);
    const short = document.createElement("span");
    short.setAttribute("aria-hidden", "true");
    short.textContent = WEEK_DAYS[index].slice(0, 3);
    const stamp = document.createElement("span");
    stamp.className = "sq-week-stamp";
    stamp.setAttribute("aria-hidden", "true");
    stamp.textContent = day.practised ? "✓" : "";
    const label = document.createElement("span");
    label.className = "visually-hidden";
    label.textContent = labels[index];
    item.append(short, stamp, label);
    days.append(item);
  });

  const text = document.createElement("p");
  text.className = "sq-week-text mb-0";
  if (week.reached) {
    text.classList.add("is-reached");
    const party = document.createElement("span");
    party.setAttribute("aria-hidden", "true");
    party.textContent = "🎉 ";
    text.append(party);
  }
  text.append(weekText(week));
  element.append(title, days, text);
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
      ? `Earned ${formatDate(badge.earned_at)}`
      : `Not earned yet: ${badge.progress} of ${badge.target}`;
    body.append(title, detail, state);
    item.append(icon, body);
    list.append(item);
  }
}
