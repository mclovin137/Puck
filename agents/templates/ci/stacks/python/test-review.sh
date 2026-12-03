#!/usr/bin/env bash
# test-review (Python): pytest com cobertura mínima. Falha se pytest/cobertura estiverem ausentes.
# ⚠️ DÍVIDA (fatia B): coverage.xml, coverage/ e target/ ainda não estão no gitignore.append do template.
set -euo pipefail
command -v pytest >/dev/null || { echo "pytest ausente" >&2; exit 1; }
pytest --cov=. --cov-report=term --cov-report=xml --cov-fail-under="${COBERTURA_MIN:-70}" -q
