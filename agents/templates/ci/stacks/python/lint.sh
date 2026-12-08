#!/usr/bin/env bash
# Ruff isolado e fixado por hash; o venv fica fora da árvore do projeto e é removido ao sair.
set -euo pipefail
test -s requirements-lint.txt || { echo "requirements-lint.txt ausente" >&2; exit 1; }
venv=$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/venv-lint.XXXXXX")
trap 'rm -rf "$venv"' EXIT
python3 -I -m venv "$venv"
"$venv/bin/python" -I -m pip install -q --disable-pip-version-check --require-hashes --only-binary :all: -r requirements-lint.txt
"$venv/bin/ruff" check .
"$venv/bin/ruff" format --check .
