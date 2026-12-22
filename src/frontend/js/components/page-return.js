// A page brought back with the browser's Back button can come from memory exactly as it was left
// (Safari does this often): a button still says "Starting…", the XP is old, or it belongs to a
// player who has logged out since. Such a page is loaded again.

/**
 * Whether the returned page should be loaded again. It stays only for its unsent text, and only
 * while the same player is logged in and nothing on it was being sent when it was left.
 */
export function shouldReload({ samePlayer, typed, sending }) {
  return !(samePlayer && typed && !sending);
}

const TYPED_FIELDS = "form textarea, form input:not([type=checkbox], [type=radio], [type=hidden])";
const CHOICES = "form input[type=checkbox], form input[type=radio]";

/** What the player has filled in on the page's forms and not sent. */
export function hasTyped(root) {
  return (
    [...root.querySelectorAll(TYPED_FIELDS)].some((field) => field.value !== field.defaultValue) ||
    [...root.querySelectorAll(CHOICES)].some((field) => field.checked !== field.defaultChecked)
  );
}

/** player(): the id of the player logged in now, or null. */
export function reloadOnReturn(player) {
  const openedBy = player();
  window.addEventListener("pageshow", (event) => {
    if (!event.persisted) return;
    const reload = shouldReload({
      samePlayer: player() === openedBy,
      typed: hasTyped(document),
      sending: Boolean(document.querySelector("form button[type=submit]:disabled")),
    });
    if (reload) window.location.reload();
  });
}

/** Whether another player has logged in since the page was opened. Logging out alone is no change. */
export function isOtherPlayer(openedBy, now) {
  return openedBy != null && now != null && now !== openedBy;
}

/**
 * Another player logs in, in another tab: every page of the first one is opened again, or its
 * buttons would act on the new player's game (#177). The browser sends "storage" to the other tabs.
 */
export function reloadOnOtherPlayer(player) {
  const openedBy = player();
  window.addEventListener("storage", () => {
    if (isOtherPlayer(openedBy, player())) window.location.reload();
  });
}
