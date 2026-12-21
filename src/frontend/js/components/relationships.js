// The people of Linden Street and how much each of them trusts the player (#123). The level comes
// from the backend, the same one the NPC is told in the AI prompt, so the page and the NPC agree.

import { portraitUrl } from "./quests.js";

export const LEVEL_TEXT = {
  new: "Just met",
  acquaintance: "Getting to know you",
  friend: "Friend",
};

function personItem(npc) {
  const item = document.createElement("li");
  item.className = "sq-person";

  const photo = document.createElement("img");
  photo.className = "sq-person-photo";
  photo.src = portraitUrl(npc.slug);
  // The name is written next to it
  photo.alt = "";

  const text = document.createElement("div");
  text.className = "sq-person-text";
  const name = document.createElement("p");
  name.className = "sq-person-name mb-0";
  name.textContent = npc.name;
  const level = document.createElement("p");
  level.className = "small text-secondary mb-1";
  level.textContent = `${LEVEL_TEXT[npc.level] ?? LEVEL_TEXT.new} · trust ${npc.trust}/100`;

  const bar = document.createElement("div");
  bar.className = "progress sq-ink-bar";
  bar.setAttribute("role", "progressbar");
  bar.setAttribute("aria-label", `${npc.name}'s trust`);
  bar.setAttribute("aria-valuemin", "0");
  bar.setAttribute("aria-valuemax", "100");
  bar.setAttribute("aria-valuenow", String(npc.trust));
  const fill = document.createElement("div");
  fill.className = "progress-bar";
  fill.style.width = `${npc.trust}%`;
  bar.append(fill);

  text.append(name, level, bar);
  item.append(photo, text);
  return item;
}

export function showRelationships(list, npcs) {
  list.replaceChildren(...npcs.map(personItem));
}
