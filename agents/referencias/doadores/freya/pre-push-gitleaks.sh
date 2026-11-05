#!/usr/bin/env bash
# PreToolUse(Bash): bloqueia `git push` sem scan de secrets limpo — roles.md §6.4.1/§6.4.6.
# Comandos que não são push passam direto (exit 0). Exit 2 bloqueia a chamada.
set -u

input=$(cat)
cmd=$(printf '%s' "$input" | python3 -c "import json,sys; print(json.load(sys.stdin).get('tool_input',{}).get('command',''))" 2>/dev/null) || exit 0

printf '%s' "$cmd" | grep -qE '(^|[;&|[:space:]])git([[:space:]]+(-C[[:space:]]+[^[:space:]]+|--?[A-Za-z][^[:space:]]*))*[[:space:]]+push([[:space:]]|$)' || exit 0

if ! command -v gitleaks >/dev/null 2>&1 && [ ! -x "$HOME/.local/bin/gitleaks" ]; then
  echo "PUSH BLOQUEADO (roles.md §6.4.1): gitleaks não está instalado. Instale: https://github.com/gitleaks/gitleaks#installing" >&2
  exit 2
fi
GITLEAKS=$(command -v gitleaks || echo "$HOME/.local/bin/gitleaks")

cd "${CLAUDE_PROJECT_DIR:-.}" || exit 2
if ! "$GITLEAKS" git --no-banner --redact . >/dev/null 2>&1; then
  echo "PUSH BLOQUEADO (roles.md §6.4.1): gitleaks encontrou possíveis secrets. Rode 'gitleaks git --redact .' , corrija e tente de novo." >&2
  exit 2
fi
exit 0
