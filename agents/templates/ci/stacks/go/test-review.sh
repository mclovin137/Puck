#!/usr/bin/env bash
set -euo pipefail
command -v go >/dev/null || { echo "Go ausente" >&2; exit 1; }
exec go test -cover ./...
