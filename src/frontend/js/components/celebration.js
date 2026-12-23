// The moment a quest is finished (#119): a window with the XP earned, a level up, the quests that
// have just opened, new badges and the way on. Every number comes from POST /quests/{id}/complete;
// the browser only shows it. celebrationLines() and nextStep() are pure, so the wording is tested
// without a browser (tests/celebration.test.mjs).

import { ACTION } from "./actions.js";

// How long the XP counter runs, in milliseconds
const COUNT_UP_MS = 900;

// The texts of the window, worked out from the /complete answer
export function celebrationLines(done) {
  const unlocked = (done.unlocked_quests ?? []).map((quest) => quest.title);
  return {
    xp: `+${done.xp_gained} XP`,
    level: done.leveled_up
      ? `Level ${done.level}! You moved up a level.`
      : `${done.xp} XP in total · level ${done.level}`,
    unlocked: unlocked.length ? `Now open: ${unlocked.join(", ")}` : "",
    badges: (done.badges_earned ?? []).map(({ icon, title, description }) => ({ icon, title, description })),
  };
}

// Where the main button leads: the story's ending, the quest the Adaptive Quest Engine suggests
// now, or the dashboard when neither is known
export function nextStep(done, recommended) {
  if (done.ending) return { kind: "ending", label: ACTION.seeEnding };
  if (recommended) return { kind: "quest", label: `Next quest: ${recommended.title}`, questId: recommended.id };
  return { kind: "dashboard", label: ACTION.backToDashboard };
}

// The visible number runs from 0 to the reward; screen readers get the final text at once
function countUp(element, target, reduced) {
  if (reduced || target <= 0) {
    element.textContent = `+${target}`;
    return;
  }
  const start = performance.now();
  const tick = (now) => {
    const share = Math.min(1, (now - start) / COUNT_UP_MS);
    // Ease out: fast at first, slow at the end
    element.textContent = `+${Math.round(target * (1 - (1 - share) ** 3))}`;
    if (share < 1) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

// Fills the <dialog id="celebration"> and opens it. Returns false where the browser cannot show a
// modal dialog, so the caller can fall back to the plain result text and the badge toast.
export function showCelebration(dialog, done, next, { reduced = false, onNext, onRead } = {}) {
  if (!dialog || typeof dialog.showModal !== "function") return false;
  const lines = celebrationLines(done);

  countUp(dialog.querySelector("#celebration-xp-count"), done.xp_gained, reduced);
  dialog.querySelector("#celebration-xp-text").textContent = lines.xp;
  const level = dialog.querySelector("#celebration-level");
  level.textContent = lines.level;
  level.classList.toggle("is-level-up", done.leveled_up);
  const unlocked = dialog.querySelector("#celebration-unlocked");
  unlocked.textContent = lines.unlocked;
  unlocked.hidden = !lines.unlocked;

  const badges = dialog.querySelector("#celebration-badges");
  badges.replaceChildren();
  for (const badge of lines.badges) {
    const item = document.createElement("li");
    item.className = "sq-celebration-badge";
    const icon = document.createElement("span");
    icon.className = "sq-celebration-badge-icon";
    icon.setAttribute("aria-hidden", "true");
    icon.textContent = badge.icon;
    const text = document.createElement("span");
    const title = document.createElement("strong");
    title.textContent = `Badge earned: ${badge.title}`;
    text.append(title, document.createElement("br"), badge.description);
    item.append(icon, text);
    badges.append(item);
  }
  badges.hidden = !lines.badges.length;

  const nextButton = dialog.querySelector("#celebration-next");
  nextButton.textContent = next.label;
  nextButton.disabled = false;
  nextButton.onclick = () => onNext?.(next, nextButton);
  dialog.querySelector("#celebration-close").onclick = () => {
    dialog.close();
    onRead?.();
  };

  dialog.classList.toggle("is-still", reduced);
  dialog.showModal();
  nextButton.focus();
  return true;
}
