#!/usr/bin/env bash
set -euo pipefail
command -v php >/dev/null || { echo "PHP CLI ausente" >&2; exit 1; }
exec php tests/saudacao.php
