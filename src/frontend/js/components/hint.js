// "Stuck? Get a hint" above the reply box, the same in a quest and in a free chat.

import { sentenceStarters, starterText } from "./notebook.js";

/** Fills `box` with ways to start a sentence for these skills; a click puts one into the reply box. */
export function showStarters(box, skills, input, onChange) {
  box.replaceChildren(
    ...sentenceStarters(skills).map((starter) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "sq-starter";
      button.textContent = starter;
      button.addEventListener("click", () => {
        // Start the reply with it, keeping what the player already wrote after it
        const start = starterText(starter);
        input.value = input.value.trim() ? `${input.value.trimEnd()} ${start}` : start;
        onChange();
        input.focus();
        input.setSelectionRange(input.value.length, input.value.length);
      });
      return button;
    }),
  );
}

/** Opens and closes the hint. Returns { set, afterMessage }. */
export function hintToggle(button, panel) {
  let openedByGame = false;

  function set(open) {
    button.setAttribute("aria-expanded", String(open));
    panel.hidden = !open;
    button.textContent = open ? "Hide the hint" : "Stuck? Get a hint";
    openedByGame = false;
  }

  button.addEventListener("click", () => set(panel.hidden));
  return {
    set,
    /** A message the NPC did not understand opens the hint by itself (#120); the next one that is
     * understood closes it again, unless the player opened it. */
    afterMessage(understood) {
      if (!understood && panel.hidden) {
        set(true);
        openedByGame = true;
      } else if (understood && openedByGame) {
        set(false);
      }
    },
  };
}
