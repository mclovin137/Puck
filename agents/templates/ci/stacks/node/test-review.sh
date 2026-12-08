#!/usr/bin/env bash
# test-review (Node): testes do projeto; o script `test` deve aplicar a cobertura mínima (ex.: c8/jest --coverage com threshold).
set -euo pipefail
test -f package-lock.json || { echo "package-lock.json ausente" >&2; exit 1; }
if [ "${PUCK_NODE_DEPS_PREINSTALLED:-false}" != "true" ] || [ ! -x node_modules/.bin/eslint ]; then
  npm ci --ignore-scripts
fi
npm test
