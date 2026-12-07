#!/usr/bin/env bash
# test-review (Python): pytest com cobertura mínima. Falha se pytest/cobertura estiverem ausentes.
# Com requirements-dev.txt: instala num venv fora da árvore só com pacotes fixados por hash e binários (sem sdist).
# Sem ele: usa o pytest do PATH. A fonte da cobertura vem do pyproject ([tool.coverage.run] source).
set -euo pipefail
pytest=pytest
if [ -f requirements-dev.txt ]; then
  venv=$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/venv-testes.XXXXXX")
  trap 'rm -rf "$venv"' EXIT
  python3 -I -m venv "$venv"
  "$venv/bin/python" -I -m pip install -q --disable-pip-version-check --require-hashes --only-binary :all: -r requirements-dev.txt
  pytest="$venv/bin/pytest"
fi
command -v "$pytest" >/dev/null || { echo "pytest ausente" >&2; exit 1; }
"$pytest" --cov --cov-report=term --cov-report=xml --cov-fail-under="${COBERTURA_MIN:-70}" -q
