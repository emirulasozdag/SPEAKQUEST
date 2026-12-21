// The full list of a player's mistakes (#134): the address of the page, the filter kept in it and
// the wording around paging. Pure functions, tested in tests/error-list.test.mjs.

import { SKILLS } from "./skills.js";

export const ERRORS_PAGE = "/pages/errors.html";
// Mistakes loaded at once; "Load more" fetches the next ones
export const ERRORS_PAGE_SIZE = 20;

/** The skill named in a page's query string ("?category=past_simple"), or null for all skills. */
export function categoryFromSearch(search) {
  const value = new URLSearchParams(typeof search === "string" ? search : "").get("category");
  return SKILLS.some((skill) => skill.id === value) ? value : null;
}

/** The query string that keeps `category` in the address: "" for all skills or an unknown skill. */
export function searchFor(category) {
  return SKILLS.some((skill) => skill.id === category) ? `?category=${encodeURIComponent(category)}` : "";
}

/** The page listing every mistake, of one skill when `category` is given. */
export function errorsUrl(category = null) {
  return ERRORS_PAGE + searchFor(category);
}

/** "Showing 20 of 57 mistakes" */
export function countText(shown, total) {
  return `Showing ${shown} of ${total} ${total === 1 ? "mistake" : "mistakes"}`;
}

/** Whether the API still has mistakes after the `shown` ones loaded so far. */
export function hasMore(shown, total) {
  return shown < total;
}
