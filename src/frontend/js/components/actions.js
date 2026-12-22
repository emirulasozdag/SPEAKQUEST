// One name for every action, on every page (#122). The list is in docs/design-system.md,
// "Eylem sözlüğü"; tests/actions.test.mjs keeps the old names from coming back.

export const ACTION = Object.freeze({
  // An available quest: start it (dashboard, map)
  startQuest: "Start quest",
  // The active quest: back to its conversation (dashboard, journal, map, chat, reminder)
  continueQuest: "Continue quest",
  // A mistake in the list of all mistakes: read the conversation it was made in (errors)
  viewConversation: "View conversation",
  // Short exercises on one skill (progress)
  practise: "Practise with exercises",
  // All goals done: the two last steps of a quest (dialogue)
  makeChoice: "Make your choice",
  completeQuest: "Complete quest",
  // Going somewhere
  openMap: "Open the city map",
  openJournal: "Open the quest journal",
  backToDashboard: "Back to dashboard",
  seeEnding: "See how your story ended",
  // Free chat, once there is no quest left to play (dashboard, ending)
  chatWithPeople: "Chat with the people you met",
});
