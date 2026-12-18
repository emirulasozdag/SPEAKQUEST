// The "you have been away" reminder on the dashboard. The backend decides whether there is one
// (progress.reminder); this only shows it and remembers that the player closed it for today.

export const DISMISSED_KEY = "speakquest.reminder.dismissed";

// Today as YYYY-MM-DD in the player's time zone, the same day the backend counts in (#131).
// timeZone is left out in the browser, which then uses its own.
export function localDay(now = new Date(), timeZone = undefined) {
  const format = new Intl.DateTimeFormat("en-US", { timeZone, year: "numeric", month: "2-digit", day: "2-digit" });
  const part = Object.fromEntries(format.formatToParts(now).map(({ type, value }) => [type, value]));
  return `${part.year}-${part.month}-${part.day}`;
}

// Storage can be missing or refuse access (private windows, blocked site data): the reminder
// then simply shows every time.
export function isDismissedToday() {
  try {
    return localStorage.getItem(DISMISSED_KEY) === localDay();
  } catch {
    return false;
  }
}

export function dismissForToday() {
  try {
    localStorage.setItem(DISMISSED_KEY, localDay());
  } catch {
    // Nothing to do: the reminder is hidden for this page view only
  }
}

// reminder is progress.reminder (or null); next is the link under it: { href, label }
export function showReminder(reminder, next) {
  const box = document.querySelector("#reminder");
  if (!box || !reminder || isDismissedToday()) return;
  document.querySelector("#reminder-text").textContent = reminder.message;
  const link = document.querySelector("#reminder-continue");
  link.href = next.href;
  link.textContent = next.label;
  document.querySelector("#reminder-close").addEventListener("click", () => {
    dismissForToday();
    box.hidden = true;
  });
  box.hidden = false;
}
