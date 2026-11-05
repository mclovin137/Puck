#!/usr/bin/env bash
# security-review (Node): vulnerabilidades altas ou críticas nas dependências.
set -euo pipefail
test -f package-lock.json || { echo "package-lock.json ausente" >&2; exit 1; }
npm audit --audit-level=high
