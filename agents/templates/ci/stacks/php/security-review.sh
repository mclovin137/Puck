#!/usr/bin/env bash
set -euo pipefail
command -v composer >/dev/null || { echo "Composer ausente" >&2; exit 1; }
# O consumidor escolhe a licença. O manifesto inválido ou o lock fora de sincronia reprova.
composer --no-plugins --no-scripts validate --check-lock --no-check-publish
exec composer --no-plugins --no-scripts audit --locked --no-interaction
