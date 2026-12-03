#!/usr/bin/env bash
# test-review (Python): pytest com cobertura mínima. Falha se pytest/cobertura estiverem ausentes.
set -euo pipefail
command -v pytest >/dev/null || { echo "pytest ausente" >&2; exit 1; }
pytest --cov=. --cov-report=term --cov-report=xml --cov-fail-under="${COBERTURA_MIN:-70}" -q
