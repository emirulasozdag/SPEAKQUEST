// The server status badge in the navbar, worked out from /api/health (#105).
// Pure functions, so the wording is tested without a browser (tests/status.test.mjs).

// AI statuses a retry cannot fix: the server's AI settings are missing or wrong
const AI_OFFLINE = new Set(["not_configured", "auth", "model_not_found"]);

// health is the /api/health answer, or null when the server could not be reached
export function apiStatus(health) {
  if (!health) return { state: "down", label: "Server offline" };
  if (health.database !== "ok") return { state: "down", label: "Server online, database offline" };
  if (health.database_schema === "outdated") return { state: "warn", label: "Server online, database update needed" };
  if (AI_OFFLINE.has(health.ai)) return { state: "warn", label: "Server online, AI offline" };
  return { state: "ok", label: "Server online" };
}

// The line under the reply box when the AI could not answer a message (status "ai_unavailable")
export function aiUnavailableText(problem) {
  if (problem === "setup") {
    return "The AI helper is not set up on this server, so nobody in the city can answer right now. Your text is still in the box. Trying again will not help until the server's AI settings are fixed.";
  }
  return "The AI helper is not available right now, so your message was not sent. Your text is still in the box. Try again in a moment.";
}
