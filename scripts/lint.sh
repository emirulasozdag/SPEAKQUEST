#!/usr/bin/env sh
# The CI code checks in one command (#136), run from anywhere in the repo:
#   ruff (backend), ESLint (frontend) and pip-audit (known vulnerabilities, only a warning).
# Needs the backend's dev requirements (`pip install -r src/api/requirements-dev.txt`, in the active
# Python environment) and Node 22.13+ (`npm ci` once in the repo root for ESLint).
set -eu
cd "$(dirname "$0")/.."

echo "== ruff (src/api)"
(cd src/api && ruff check .)

echo "== ESLint (src/frontend)"
npm run --silent lint

echo "== pip-audit (src/api/requirements-dev.txt)"
if ! (cd src/api && pip-audit -r requirements-dev.txt --progress-spinner off); then
  echo "pip-audit: known vulnerabilities above; this is a warning, not a failure (README, Test section)."
fi
