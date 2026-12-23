// Where links and redirects go (#118). Pure functions, tested in tests/navigation.test.mjs.

export const LANDING_PAGE = "/";
export const DASHBOARD_PAGE = "/pages/dashboard.html";
export const LOGIN_PAGE = "/pages/login.html";

// The game's own pages a player may be sent back to after logging in. Anything else, including
// another site or the login and register pages themselves, is ignored (no open redirect).
const RETURN_PAGES = new Set([
  "dashboard", "map", "dialogue", "chat", "journal", "progress", "errors", "report", "review", "ending", "profile",
  "placement", "dictation", "reading",
  "practice", "practice-history",
]);

/** The page to open after logging in, or null when `value` is not one of the game's own pages. */
export function safeNextPage(value) {
  if (typeof value !== "string") return null;
  const match = /^\/pages\/([a-z-]+)\.html(\?[\w=&%.-]*)?$/.exec(value);
  return match && RETURN_PAGES.has(match[1]) ? value : null;
}

/** The login page's address for someone leaving `here` (path and query of the current page). */
export function loginUrl(here, { expired = false } = {}) {
  const params = new URLSearchParams();
  const next = safeNextPage(here);
  if (next) params.set("next", next);
  if (expired) params.set("expired", "1");
  const query = params.toString();
  return query ? `${LOGIN_PAGE}?${query}` : LOGIN_PAGE;
}

// Pages that belong under a menu item without being its own page
const SECTIONS = {
  "/pages/dialogue.html": "/pages/map.html",
  "/pages/report.html": "/pages/progress.html",
  "/pages/errors.html": "/pages/progress.html",
  "/pages/review.html": "/pages/progress.html",
  "/pages/dictation.html": "/pages/progress.html",
  "/pages/reading.html": "/pages/progress.html",
  "/pages/ending.html": "/pages/journal.html",
  "/pages/practice-history.html": "/pages/practice.html",
  "/pages/placement.html": "/pages/profile.html",
};

/** The menu link to mark as current on `pathname`. */
export function menuPageFor(pathname) {
  return SECTIONS[pathname] ?? pathname;
}

/** Where the logo goes: the game for a logged-in player, the landing page for everyone else. */
export function homeFor(loggedIn) {
  return loggedIn ? DASHBOARD_PAGE : LANDING_PAGE;
}
