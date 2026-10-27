#!/usr/bin/env bash
# PreToolUse (Claude Code e Codex): bloqueia `git push` quando o gitleaks encontra segredo
# nos commits ainda não enviados. Outros comandos passam (exit 0); exit 2 bloqueia a chamada.
# Adaptado de Freya/.claude/hooks/pre-push-gitleaks.sh.
set -u
entrada=$(cat)
campo() { printf '%s' "$entrada" | python3 -c '
import json, sys
d = json.load(sys.stdin)
v = d.get("tool_input", {}).get("command", "") if sys.argv[1] == "cmd" else d.get(sys.argv[1], "")
print(" ".join(v) if isinstance(v, list) else v)' "$1" 2>/dev/null; }
cmd=$(campo cmd) || exit 0
printf '%s' "$cmd" | grep -qE '(^|[;&|[:space:]])git([[:space:]]+(-[Cc][[:space:]]+[^[:space:]]+|--?[A-Za-z][^[:space:]]*))*[[:space:]]+push([[:space:]]|$)' || exit 0

gitleaks=$(command -v gitleaks || echo "$HOME/.local/bin/gitleaks")
if [ ! -x "$gitleaks" ]; then
  echo "PUSH BLOQUEADO: gitleaks não instalado (https://github.com/gitleaks/gitleaks#installing)." >&2
  exit 2
fi
dir=$(printf '%s' "$cmd" | grep -oE 'git[[:space:]]+-C[[:space:]]+[^[:space:]]+' | head -1 | awk '{print $3}')
# Diretório do comando: -C explícito, depois o cwd informado pelo hook, depois o processo.
cd "${dir:-$(campo cwd)}" 2>/dev/null || cd "$PWD" || exit 0
git rev-parse --git-dir >/dev/null 2>&1 || exit 0
if git rev-parse --verify -q '@{u}' >/dev/null; then faixa='@{u}..HEAD'; else faixa='HEAD --not --remotes'; fi
if ! "$gitleaks" git --no-banner --redact --config "$HOME/.agents/hooks/gitleaks.toml" --log-opts="$faixa" . >/dev/null 2>&1; then
  echo "PUSH BLOQUEADO: gitleaks encontrou possíveis segredos nos commits a enviar. Rode: gitleaks git --redact --log-opts='$faixa' ." >&2
  exit 2
fi
exit 0
