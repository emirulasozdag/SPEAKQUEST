// A word card (#27): a phrase on the front, its meaning on the back, turned with a click or a key.
// Used for the London notes of the quest being played (dialogue) and for My words in the journal (#121).

export function reducedMotion() {
  return window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
}

/** A list item with the card of one note ({ phrase, note }). */
export function wordCard(note) {
  const item = document.createElement("li");
  const card = document.createElement("button");
  card.type = "button";
  card.className = "sq-word-card";
  card.setAttribute("aria-expanded", "false");
  const phrase = document.createElement("span");
  phrase.className = "sq-word-phrase";
  phrase.textContent = note.phrase;
  const turn = document.createElement("span");
  turn.className = "sq-word-turn";
  turn.textContent = "Turn to read";
  const meaning = document.createElement("span");
  meaning.className = "sq-word-meaning";
  meaning.textContent = note.note;
  meaning.hidden = true;
  card.append(phrase, turn, meaning);
  card.addEventListener("click", () => {
    const open = card.getAttribute("aria-expanded") !== "true";
    card.classList.remove("is-turning");
    // Restart the half-turn, then swap the sides in its middle
    void card.offsetWidth;
    card.classList.add("is-turning");
    window.setTimeout(() => {
      // The back keeps the phrase as its title, so word and meaning are learned together
      card.setAttribute("aria-expanded", String(open));
      turn.hidden = open;
      meaning.hidden = !open;
    }, reducedMotion() ? 0 : 130);
  });
  card.addEventListener("animationend", () => card.classList.remove("is-turning"));
  item.append(card);
  return item;
}
