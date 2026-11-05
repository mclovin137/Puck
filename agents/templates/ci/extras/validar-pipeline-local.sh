#!/usr/bin/env bash
# Gates reproduzíveis antes do push, sem disparar workflows remotos (modelo; adapte ao projeto).
set -euo pipefail

mapfile -t workflows < <(find .github/workflows -maxdepth 1 -type f \( -name '*.yml' -o -name '*.yaml' \) | LC_ALL=C sort)
[ "${#workflows[@]}" -gt 0 ] || { echo "nenhum workflow em .github/workflows" >&2; exit 1; }

while IFS= read -r -d '' arquivo; do
  bash -n "$arquivo"
done < <(find . -path ./.git -prune -o -type f -name '*.sh' -print0)

git diff --check

if command -v actionlint >/dev/null 2>&1; then
  actionlint "${workflows[@]}"
elif command -v docker >/dev/null 2>&1; then
  docker run --rm -v "$PWD":/repo -w /repo rhysd/actionlint:1.7.7
else
  echo "actionlint ou Docker é necessário para validar os workflows" >&2
  exit 1
fi
