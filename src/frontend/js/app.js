// Entry point loaded by every page: protects game pages, renders shared components and wires
// placeholder actions.

import { getHealth, redirectToLogin } from "./api.js";
import { leaveOnPurpose } from "./api.js";
import { clearDrafts } from "./components/draft.js";
import { renderFooter } from "./components/footer.js";
import { renderNavbar } from "./components/navbar.js";
import { DASHBOARD_PAGE, LOGIN_PAGE } from "./components/navigation.js";
import { reloadOnReturn } from "./components/page-return.js";
import { reloadOnOtherPlayer } from "./components/page-return.js";
import { apiStatus } from "./components/status.js";
import { showToast } from "./components/toast.js";
import { clearSession, getSession, hasValidSession } from "./state.js";

// <body data-auth="required">: only for logged-in players, everyone else goes to log in.
// <body data-auth="guest">: the landing, login and register pages; a logged-in player is already
// in the game, so they go back there instead of seeing a login form (#118).
// Returns false when the page is being left.
function guardPage() {
  const access = document.body.dataset.auth;
  if (access === "required" && !hasValidSession()) {
    redirectToLogin();
    return false;
  }
  if (access === "guest" && hasValidSession()) {
    window.location.replace(DASHBOARD_PAGE);
    return false;
  }
  return true;
}

// Skip links and focus after navigation need the page's main content to have an id
function markMain() {
  const main = document.querySelector("main");
  if (!main) return;
  main.id ||= "main";
  main.tabIndex = -1;
}

function renderComponents() {
  document.querySelectorAll('[data-component="navbar"]').forEach(renderNavbar);
  document.querySelectorAll('[data-component="footer"]').forEach(renderFooter);
}

function wireLogout() {
  document.addEventListener("click", (event) => {
    if (!event.target.closest('[data-action="logout"]')) return;
    event.preventDefault();
    // Logging out on purpose also forgets the unsent replies; an ended session keeps them (#130)
    const { userId, demo } = getSession();
    clearDrafts(userId);
    leaveOnPurpose();
    clearSession();
    // A demo player goes back to the list of demo players, ready for the next one
    window.location.assign(demo ? LOGIN_PAGE : "/");
  });
}

// Buttons and forms marked with data-feature are planned but not built yet.
function wirePlannedFeatures() {
  document.addEventListener("click", (event) => {
    const trigger = event.target.closest("button[data-feature], a[data-feature]");
    if (!trigger) return;
    event.preventDefault();
    showToast(`${trigger.dataset.feature} is not built yet. It is on the roadmap.`);
  });

  document.querySelectorAll("form[data-feature]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      showToast(`${form.dataset.feature} is not built yet. It is on the roadmap.`);
    });
  });
}

async function showApiStatus() {
  const badges = document.querySelectorAll("[data-api-status]");
  if (!badges.length) return;

  let health = null;
  try {
    health = await getHealth();
  } catch {
    // apiStatus(null) gives the offline label
  }
  const { state, label } = apiStatus(health);

  // A working server is not news; only a problem is shown (#122)
  badges.forEach((badge) => {
    badge.dataset.state = state;
    badge.textContent = label;
    badge.hidden = state === "ok";
  });
}

reloadOnReturn(() => (hasValidSession() ? getSession().userId : null));
reloadOnOtherPlayer(() => getSession().userId);
if (guardPage()) {
  markMain();
  renderComponents();
  wireLogout();
  wirePlannedFeatures();
  showApiStatus();
}
