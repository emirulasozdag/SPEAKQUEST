// Who counts as someone the player knows on the dashboard (#184).

import assert from "node:assert/strict";
import { test } from "node:test";

import { peopleMet } from "../js/components/relationships.js";

test("the player has met the people of started and finished quests only", () => {
  const met = peopleMet([
    { npc_slug: "alex", status: "completed" },
    { npc_slug: "alex", status: "locked" },
    { npc_slug: "mia", status: "active" },
    { npc_slug: "olivia", status: "available" },
    { npc_slug: "rosa", status: "locked" },
  ]);
  assert.deepEqual([...met], ["alex", "mia"]);
});
