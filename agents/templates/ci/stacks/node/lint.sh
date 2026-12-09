#!/usr/bin/env bash
# ESLint vem exclusivamente do package-lock.json do projeto; não usa npx nem baixa versões implícitas.
set -euo pipefail
test -s package-lock.json || { echo "package-lock.json ausente" >&2; exit 1; }
test -s eslint.config.js || { echo "eslint.config.js ausente" >&2; exit 1; }
command -v npm >/dev/null || { echo "npm ausente" >&2; exit 1; }
npm ci --ignore-scripts --no-audit --no-fund
test -x node_modules/.bin/eslint || { echo "ESLint não foi instalado pelo lockfile" >&2; exit 1; }
./node_modules/.bin/eslint .
