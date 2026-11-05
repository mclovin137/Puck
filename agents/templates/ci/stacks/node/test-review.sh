#!/usr/bin/env bash
# test-review (Node): testes do projeto; o script `test` deve aplicar a cobertura mínima (ex.: c8/jest --coverage com threshold).
set -euo pipefail
test -f package-lock.json || { echo "package-lock.json ausente" >&2; exit 1; }
npm ci --ignore-scripts
npm test
