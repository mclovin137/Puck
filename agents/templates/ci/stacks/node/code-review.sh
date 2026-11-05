#!/usr/bin/env bash
# code-review (Node): eslint e checagem de tipos. Falha se npm/lockfile ausentes.
set -euo pipefail
test -f package-lock.json || { echo "package-lock.json ausente" >&2; exit 1; }
npm ci --ignore-scripts
npx --no-install eslint .
if [ -f tsconfig.json ]; then npx --no-install tsc --noEmit; fi
