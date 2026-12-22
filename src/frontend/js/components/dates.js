// One way to write a date for the player: "21 Dec 2026". Used by the journal, the mistake list and the badges.

export function formatDate(value) {
  return new Date(value).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}
