// Renders the shared site header into <header data-component="navbar">.
// data-variant: "game" for in-game pages, "public" for landing and auth pages, "auto" for pages
// anyone may open (privacy, 404): the game menu for a logged-in player, the public one otherwise.
// Log out buttons are handled in app.js through data-action="logout".

import { hasValidSession } from "../state.js";
import { homeFor, menuPageFor } from "./navigation.js";

const LOGOUT_BUTTON =
  '<button type="button" class="btn btn-sm btn-outline-light" data-action="logout">Log out</button>';

const GAME_LINKS = [
  { href: "/pages/dashboard.html", label: "Dashboard" },
  { href: "/pages/map.html", label: "City map" },
  { href: "/pages/chat.html", label: "Chat" },
  { href: "/pages/journal.html", label: "Quest journal" },
  { href: "/pages/practice.html", label: "Practice" },
  { href: "/pages/progress.html", label: "Progress" },
  { href: "/pages/profile.html", label: "Profile" },
];

function linkItem({ href, label }) {
  // A page without its own menu item (dialogue, report, …) marks the one it belongs to
  const current = menuPageFor(window.location.pathname) === href ? ' aria-current="page"' : "";
  return `<li class="nav-item"><a class="nav-link px-lg-3" href="${href}"${current}>${label}</a></li>`;
}

function gameNav() {
  return `
    <button class="navbar-toggler border-light" type="button" data-bs-toggle="collapse"
            data-bs-target="#sq-nav" aria-controls="sq-nav" aria-expanded="false"
            aria-label="Toggle navigation">
      <span class="navbar-toggler-icon"></span>
    </button>
    <div class="collapse navbar-collapse" id="sq-nav">
      <ul class="navbar-nav me-auto">${GAME_LINKS.map(linkItem).join("")}</ul>
      <div class="d-flex align-items-center gap-3 py-2 py-lg-0">
        <!-- Shown only when something is wrong (app.js) -->
        <span class="sq-status" data-api-status hidden></span>
        ${LOGOUT_BUTTON}
      </div>
    </div>`;
}

// Public pages offer Log in, or Log out when someone is already logged in
// (for example on the character page, before the game menu makes sense).
function publicNav() {
  // On the login page itself the other way in is offered instead of a link to the same page
  const onLogin = window.location.pathname === "/pages/login.html";
  const action = hasValidSession()
    ? LOGOUT_BUTTON
    : onLogin
      ? '<a class="btn btn-sm btn-outline-light" href="/pages/register.html">Create account</a>'
      : '<a class="btn btn-sm btn-outline-light" href="/pages/login.html">Log in</a>';
  return `
    <div class="d-flex align-items-center gap-3 ms-auto">
      <span class="sq-status" data-api-status hidden></span>
      ${action}
    </div>`;
}

export function renderNavbar(host) {
  const loggedIn = hasValidSession();
  const asked = host.dataset.variant ?? "game";
  const variant = asked === "auto" ? (loggedIn ? "game" : "public") : asked;
  host.classList.add("sq-header");
  // The logo never throws a player out of the game (#118)
  host.innerHTML = `
    <a class="sq-skip-link" href="#main">Skip to content</a>
    <nav class="navbar navbar-expand-lg py-3" aria-label="Main">
      <div class="container">
        <a class="navbar-brand" href="${homeFor(loggedIn)}"><img class="sq-logo" src="/assets/logo.svg" alt="">SpeakQuest</a>
        ${variant === "game" ? gameNav() : publicNav()}
      </div>
    </nav>`;
}
