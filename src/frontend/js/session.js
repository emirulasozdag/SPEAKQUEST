// Login flow shared by the login and register pages.

import { ApiError, demoLogin, getPlayerOf, getProfile, loginUser } from "./api.js";
import { DASHBOARD_PAGE } from "./components/navigation.js";
import { setSession } from "./state.js";
import { getSession, lastLeft } from "./state.js";

export { DASHBOARD_PAGE };
export const CHARACTER_PAGE = "/pages/character.html";

/** Somebody logged in or out in another tab while this login was on its way. */
export class SessionChangedError extends ApiError {}

/** What there was when the player pressed the button; each login is measured against its own. */
export function sessionNow() {
  return { token: getSession().token, left: lastLeft() };
}

// Exchanges email and password for a token and stores the session. `before` is for a page that has
// asked the server for something else first.
export async function logIn(email, password, before = sessionNow()) {
  await startSession(await loginUser(email, password), before);
}

// One click on a demo player on the login page; works only while the server is in demo mode
export async function logInAsDemo(slug) {
  const before = sessionNow();
  await startSession(await demoLogin(slug), before, { demo: true });
}

async function startSession({ access_token: token, expires_in: expiresIn }, before, { demo = false } = {}) {
  const tokenExpiresAt = Date.now() + expiresIn * 1000;
  // Kept in one step, when it is known whose token this is: other tabs never see a session without
  // its player (#177)
  const user = await getPlayerOf(token);
  const now = getSession();
  if (now.token && now.token !== before.token && now.userId !== user.id) {
    // Somebody was faster in another tab and may be playing: a late login must not push them out
    throw new SessionChangedError(409, "Somebody else has just logged in in another tab. To log in here instead, try again.");
  }
  // Also when somebody has logged in again since: that session is newer than this one
  if (lastLeft() !== before.left) {
    throw new SessionChangedError(409, "Somebody has just logged out in another tab. To log in here, try again.");
  }
  // demo: logging out goes back to the list of demo players (app.js)
  setSession({ token, tokenExpiresAt, email: user.email, userId: user.id, demo });
}

// Players without a character create one first; everyone else goes to the dashboard.
export async function pageAfterLogin() {
  try {
    await getProfile();
    return DASHBOARD_PAGE;
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      return CHARACTER_PAGE;
    }
    throw error;
  }
}
