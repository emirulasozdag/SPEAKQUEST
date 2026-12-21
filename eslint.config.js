// ESLint for the frontend (#136): only rules that catch bugs (undefined names, unused variables,
// unreachable code, duplicate keys, ...), no formatting or style rules. The frontend has no build
// step; this runs in CI and locally with `npm run lint` (README, Test section).

import js from "@eslint/js";
import globals from "globals";

export default [
  {
    files: ["src/frontend/**/*.js", "src/frontend/**/*.mjs"],
    ...js.configs.recommended,
    languageOptions: {
      ecmaVersion: "latest",
      sourceType: "module",
      globals: {
        ...globals.browser,
        // Loaded from the CDN in every page before the modules (pages/*.html)
        bootstrap: "readonly",
      },
    },
    rules: {
      ...js.configs.recommended.rules,
      // `const { ai, ...rest } = obj` is how a field is left out of a copy; `ai` is unused on purpose
      "no-unused-vars": ["error", { ignoreRestSiblings: true }],
    },
  },
  {
    // Node's own test runner (node --test), with small fakes for the browser APIs
    files: ["src/frontend/tests/**/*.mjs"],
    languageOptions: {
      globals: { ...globals.node },
    },
  },
];
