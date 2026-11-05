#!/usr/bin/env bash
# security-review (Python): SAST básico e vulnerabilidades de dependências.
set -euo pipefail
for f in bandit pip-audit; do command -v "$f" >/dev/null || { echo "$f ausente" >&2; exit 1; }; done
bandit -q -r . -x ./tests,./.venv
pip-audit
