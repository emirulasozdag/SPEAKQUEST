// The words of the review deck (#121). Pure functions over GET /learning/review and its answers,
// tested without a browser (tests/review.test.mjs). The deck's rules live in the backend
// (engines/review.py); nothing here decides what is right or when a card comes back.

export const REVIEW_PAGE = "/pages/review.html";

function plural(count, one, many = `${one}s`) {
  return `${count} ${count === 1 ? one : many}`;
}

/** "3 cards today", or "No cards today" (dashboard and review page). */
export function cardsTodayText(count) {
  return count ? `${plural(count, "card")} today` : "No cards today";
}

/** The day a card comes back, said from `today` ("tomorrow", "in 3 days"). Days are "YYYY-MM-DD". */
export function comesBackText(dueOn, today, correct = false) {
  if (!dueOn) return "You have learned this one: it leaves your deck.";
  const days = Math.round((Date.parse(`${dueOn}T00:00:00Z`) - Date.parse(`${today}T00:00:00Z`)) / 86_400_000);
  // A first right answer also comes back the next day: say why, so it does not look like a wrong one
  if (days <= 1 && correct) return "It comes back tomorrow. Get it right again and the wait gets longer.";
  if (days <= 1) return "It comes back tomorrow.";
  return `It comes back in ${days} days.`;
}

/** The player's own day as "YYYY-MM-DD", the way the server counts it (the browser's time zone). */
export function localDay(now = new Date()) {
  const pad = (value) => String(value).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

/** What the page says when today's cards are done or there are none. */
export function doneText(deck) {
  if (deck.answered_today && deck.over_limit) {
    return `That's ${plural(deck.cards_per_day, "card")} for today, the daily limit. More are waiting for tomorrow.`;
  }
  if (deck.answered_today) return "You have done every card for today. Well done!";
  if (deck.learned && !deck.later) return "You have learned every card. New mistakes from your conversations will become new cards.";
  if (deck.later || deck.learned) return "Nothing to review today. Your cards come back when it is time.";
  return "No cards yet. Mistakes from your conversations become cards, so you can write them correctly again.";
}

/** "3 learned · 5 waiting for a later day" under the deck; empty when there is nothing to say. */
export function deckTotalsText(deck) {
  const parts = [];
  if (deck.learned) parts.push(`${deck.learned} learned`);
  const waiting = deck.later + deck.over_limit;
  if (waiting) parts.push(`${waiting} waiting for a later day`);
  return parts.join(" · ");
}
