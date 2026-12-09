#!/usr/bin/env bash
set -euo pipefail
command -v govulncheck >/dev/null || { echo "govulncheck ausente" >&2; exit 1; }
exec govulncheck ./...
