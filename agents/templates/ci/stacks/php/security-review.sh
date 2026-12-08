#!/usr/bin/env bash
set -euo pipefail
command -v composer >/dev/null || { echo "Composer ausente" >&2; exit 1; }
composer --no-plugins --no-scripts validate --strict --no-check-publish
exec composer --no-plugins --no-scripts audit --locked --no-interaction
