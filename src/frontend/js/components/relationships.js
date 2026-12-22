// The people of Linden Street and how much each of them trusts the player (#123). The level comes
// from the backend, the same one the NPC is told in the AI prompt, so the page and the NPC agree.

import { portraitUrl } from "./quests.js";

export const LEVEL_TEXT = {
  new: "Just met",
  acquaintance: "Getting to know you",
  friend: "Friend",
};

/** The people the player has talked to: everyone with a started or finished quest (#184). */
export function peopleMet(quests) {
  return new Set(quests.filter((quest) => ["active", "completed"].includes(quest.status)).map((quest) => quest.npc_slug));
}

// Trust counts towards friendship, so it is shown against that and not against 100
export function trustText(npc) {
  return npc.trust >= npc.friend_at ? "you are friends" : `trust ${npc.trust} of ${npc.friend_at} to be friends`;
}

function personItem(npc, met) {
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
  text.append(name, level);
  item.append(photo, text);
  if (!met) {
    level.textContent = "Not met yet";
    return item;
  }
  const friend = npc.trust >= npc.friend_at;
  level.textContent = friend ? LEVEL_TEXT.friend : `${LEVEL_TEXT[npc.level] ?? LEVEL_TEXT.new} · ${trustText(npc)}`;

  const bar = document.createElement("div");
  bar.className = "progress sq-ink-bar";
  bar.setAttribute("role", "progressbar");
  bar.setAttribute("aria-label", `${npc.name}'s trust`);
  bar.setAttribute("aria-valuemin", "0");
  bar.setAttribute("aria-valuemax", String(npc.friend_at));
  bar.setAttribute("aria-valuenow", String(Math.min(npc.trust, npc.friend_at)));
  const fill = document.createElement("div");
  fill.className = "progress-bar";
  fill.style.width = `${(Math.min(npc.trust, npc.friend_at) / npc.friend_at) * 100}%`;
  bar.append(fill);

  text.append(bar);
  return item;
}

export function showRelationships(list, npcs, met) {
  list.replaceChildren(...npcs.map((npc) => personItem(npc, met.has(npc.slug))));
}
