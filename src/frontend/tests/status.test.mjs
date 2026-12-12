// The navbar status badge and the "AI unavailable" line under the reply box (#105).

import assert from "node:assert/strict";
import { test } from "node:test";

import { aiUnavailableText, apiStatus } from "../js/components/status.js";

const healthy = { status: "ok", database: "ok", environment: "development", ai: "ok" };

test("a server it cannot reach is offline", () => {
  assert.deepEqual(apiStatus(null), { state: "down", label: "Server offline" });
});

test("a server without its database is down, whatever the AI does", () => {
  assert.deepEqual(apiStatus({ ...healthy, database: "unavailable" }), {
    state: "down",
    label: "Server online, database offline",
  });
});

for (const ai of ["ok", "unknown"]) {
  test(`AI status "${ai}" is simply online`, () => {
    assert.deepEqual(apiStatus({ ...healthy, ai }), { state: "ok", label: "Server online" });
  });
}

for (const ai of ["not_configured", "auth", "model_not_found"]) {
  test(`AI status "${ai}" says the AI is offline`, () => {
    assert.deepEqual(apiStatus({ ...healthy, ai }), { state: "warn", label: "Server online, AI offline" });
  });
}

test("an older server without the ai field is still online", () => {
  const { ai, ...old } = healthy;
  assert.deepEqual(apiStatus(old), { state: "ok", label: "Server online" });
});

test("a temporary AI problem asks the player to try again", () => {
  assert.match(aiUnavailableText("temporary"), /Try again in a moment\./);
  assert.match(aiUnavailableText(undefined), /Try again in a moment\./);
});

test("an AI setup problem does not promise that trying again helps", () => {
  const text = aiUnavailableText("setup");
  assert.match(text, /not set up on this server/);
  assert.match(text, /Your text is still in the box\./);
  assert.doesNotMatch(text, /Try again in a moment/);
});

test("an outdated database asks for an update, even when the AI is offline too", () => {
  for (const ai of ["ok", "auth"]) {
    assert.deepEqual(apiStatus({ ...healthy, database_schema: "outdated", ai }), {
      state: "warn",
      label: "Server online, database update needed",
    });
  }
});

test("a schema that is current or cannot be told is not a problem", () => {
  for (const database_schema of ["ok", "unknown"]) {
    assert.deepEqual(apiStatus({ ...healthy, database_schema }), { state: "ok", label: "Server online" });
  }
});

test("a database that is offline comes before its schema", () => {
  const health = { ...healthy, database: "unavailable", database_schema: "outdated" };
  assert.equal(apiStatus(health).label, "Server online, database offline");
});
