// What the conversation page shows of the story (#123). Kept free of the DOM and the API so the
// rules can be tested with node.

// The quest's choice appears once the player has done something in the conversation: at least one
// goal met. A choice already made, or a finished quest, keeps it on the page to show what was chosen.
// When the choices could not be loaded the panel shows at once, to say so and offer to try again:
// the quest cannot be completed without them.
export function decisionPanelVisible({ decisions, chosen, goalsMet, finished, failed = false }) {
  if (failed) return true;
  if (!decisions) return false;
  return finished || chosen > 0 || goalsMet > 0;
}

// The small line under the NPC's reply: the reaction the backend wrote ("Alex smiles.") and the
// trust it added, or null when the Story Engine refused the action or nothing happened.
export function reactionParts(storyAction) {
  if (!storyAction?.accepted || !storyAction.reaction) return null;
  const gained = storyAction.trust_change > 0 ? `+${storyAction.trust_change} trust` : "";
  return { text: storyAction.reaction, trust: gained };
}

// The choices already made in one quest, written like the ending page's list
export function chosenOnly(questTitle, decisions) {
  return decisions
    .filter((decision) => decision.chosen)
    .map((decision) => ({
      quest_title: questTitle,
      choice: decision.options.find((option) => option.id === decision.chosen)?.label ?? decision.chosen,
    }));
}
