// The "you have been away" reminder on the dashboard. The backend decides whether there is one
// (progress.reminder); this only shows it and remembers that the player closed it for today.

export const DISMISSED_KEY = "speakquest.reminder.dismissed";

// The current UTC day, the same day the backend counts in
export function utcDay(now = new Date()) {
  return now.toISOString().slice(0, 10);
}

// Storage can be missing or refuse access (private windows, blocked site data): the reminder
// then simply shows every time.
export function isDismissedToday() {
  try {
    return localStorage.getItem(DISMISSED_KEY) === utcDay();
  } catch {
    return false;
  }
}

export function dismissForToday() {
  try {
    localStorage.setItem(DISMISSED_KEY, utcDay());
  } catch {
    // Nothing to do: the reminder is hidden for this page view only
  }
}

// reminder is progress.reminder (or null); continueUrl is where the Continue link goes
export function showReminder(reminder, continueUrl) {
  const box = document.querySelector("#reminder");
  if (!box || !reminder || isDismissedToday()) return;
  document.querySelector("#reminder-text").textContent = reminder.message;
  document.querySelector("#reminder-continue").href = continueUrl;
  document.querySelector("#reminder-close").addEventListener("click", () => {
    dismissForToday();
    box.hidden = true;
  });
  box.hidden = false;
}
