// Login flow shared by the login and register pages.

import { ApiError, demoLogin, getCurrentUser, getProfile, loginUser } from "./api.js";
import { DASHBOARD_PAGE } from "./components/navigation.js";
import { setSession } from "./state.js";

export { DASHBOARD_PAGE };
export const CHARACTER_PAGE = "/pages/character.html";

// Exchanges email and password for a token and stores the session.
export async function logIn(email, password) {
  await startSession(await loginUser(email, password));
}

// One click on a demo player on the login page; works only while the server is in demo mode
export async function logInAsDemo(slug) {
  await startSession(await demoLogin(slug));
}

async function startSession({ access_token: token, expires_in: expiresIn }) {
  // The browser's last player is forgotten until the new one is known
  setSession({ token, tokenExpiresAt: Date.now() + expiresIn * 1000, email: undefined, userId: undefined });

  const user = await getCurrentUser();
  setSession({ email: user.email, userId: user.id });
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
