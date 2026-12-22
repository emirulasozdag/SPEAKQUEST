// A short guide for the first conversation (#119): goals, hints, the red pen and the choice, one
// step at a time. It opens by itself once per player and can be opened again with "How to play".
// The steps and the "seen" flag are plain functions, tested without a browser (tests/guide.test.mjs).

export const GUIDE_STEPS = [
  {
    title: "Your goals",
    text: "Every quest has a few goals, listed under its name. Talk naturally: a goal ticks itself off when you have done it in the conversation.",
  },
  {
    title: "Stuck? Get a hint",
    text: "The hint above the reply box tells you which goal is next and gives you a few ways to start your sentence.",
  },
  {
    title: "The red pen",
    text: "Mistakes are crossed out and corrected in red, with a short explanation. \"Write it correctly\" lets you try the sentence again.",
  },
  {
    title: "Your choice",
    text: "Some quests ask you to decide something. Your choice changes how people in the city feel about you, and how the story goes on.",
  },
];

// One flag per player, so a second account on the same computer still sees the guide
export function guideKey(playerId) {
  return `speakquest.guide.seen.${playerId}`;
}

// Storage can be missing or refuse access (private windows): the guide then shows each time
export function hasSeenGuide(playerId, storage = globalThis.localStorage) {
  try {
    return storage?.getItem(guideKey(playerId)) === "1";
  } catch {
    return false;
  }
}

export function markGuideSeen(playerId, storage = globalThis.localStorage) {
  try {
    storage?.setItem(guideKey(playerId), "1");
  } catch {
    // Nothing to do: it shows again next time
  }
}

// The text of one step, e.g. "Step 2 of 4"
export function stepLabel(index, total = GUIDE_STEPS.length) {
  return `Step ${index + 1} of ${total}`;
}

// Fills <section id="guide"> and shows step one. onClose runs when the player finishes or skips.
export function openGuide(panel, { onClose, focus = true } = {}) {
  let index = 0;
  const title = panel.querySelector("#guide-step-title");
  const text = panel.querySelector("#guide-step-text");
  const label = panel.querySelector("#guide-step-label");
  const back = panel.querySelector("#guide-back");
  const next = panel.querySelector("#guide-next");

  const show = () => {
    const step = GUIDE_STEPS[index];
    title.textContent = step.title;
    text.textContent = step.text;
    label.textContent = stepLabel(index);
    back.hidden = index === 0;
    next.textContent = index === GUIDE_STEPS.length - 1 ? "Start talking" : "Next";
  };
  const close = () => {
    panel.hidden = true;
    onClose?.();
  };

  back.onclick = () => {
    index = Math.max(0, index - 1);
    show();
  };
  next.onclick = () => {
    if (index === GUIDE_STEPS.length - 1) close();
    else {
      index += 1;
      show();
    }
  };
  panel.querySelector("#guide-skip").onclick = close;

  show();
  panel.hidden = false;
  // Opened by the player: move to it. Opened by itself: leave the focus where it is.
  if (focus) title.focus();
}
