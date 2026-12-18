import assert from "node:assert/strict";
import test from "node:test";

import { HELP_KINDS, helpProblemText } from "../js/components/line-help.js";

test("help offers the line more simply and in Turkish, the Turkish one marked as Turkish", () => {
  assert.deepEqual(
    HELP_KINDS.map(({ kind, label, lang }) => [kind, label, lang]),
    [
      ["simpler", "Say it more simply", "en"],
      ["turkish", "Türkçesi", "tr"],
    ],
  );
});

test("a missing AI is explained calmly and the game goes on", () => {
  assert.match(helpProblemText("setup"), /not set up on this server/);
  assert.match(helpProblemText("temporary"), /Try again in a moment/);
  for (const text of [helpProblemText("setup"), helpProblemText("temporary")]) {
    assert.match(text, /ask the character to explain/);
  }
});
