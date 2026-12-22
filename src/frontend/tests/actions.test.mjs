// One name for every action (#122): the old names do not come back on any page.

import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import { ACTION } from "../js/components/actions.js";

const ROOT = fileURLToPath(new URL("..", import.meta.url));
const files = (dir, ext) => readdirSync(join(ROOT, dir)).filter((name) => name.endsWith(ext)).map((name) => join(dir, name));
const SOURCES = [...files("pages", ".html"), ...files("js/pages", ".js"), ...files("js/components", ".js"), "index.html"];

// Each was a second name for one of ACTION's
const OLD_NAMES = [
  "Continue adventure",
  "Open conversation",
  "Continue conversation",
  "Find it on the city map",
  "Back to map",
];

for (const name of OLD_NAMES) {
  test(`"${name}" is gone from every page`, () => {
    const found = SOURCES.filter((path) => readFileSync(join(ROOT, path), "utf-8").includes(name));
    assert.deepEqual(found, []);
  });
}

test("every action has its own name", () => {
  const names = Object.values(ACTION);
  assert.equal(new Set(names).size, names.length);
});
