#!/usr/bin/env bash
set -euo pipefail
command -v php >/dev/null || { echo "PHP CLI ausente" >&2; exit 1; }
find src tests -type f -name '*.php' -exec bash -ec '
    for arquivo in "$@"; do
        php -l "$arquivo"
    done
' lint {} +
