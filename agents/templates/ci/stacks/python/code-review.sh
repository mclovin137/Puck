#!/usr/bin/env bash
# code-review (Python): lint e formato. Falha se ruff estiver ausente.
set -euo pipefail
command -v ruff >/dev/null || { echo "ruff ausente (pip install ruff)" >&2; exit 1; }
ruff check .
ruff format --check .
