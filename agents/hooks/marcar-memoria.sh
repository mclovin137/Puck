#!/usr/bin/env bash
# SessionStart (Claude Code e Codex): garante o marcador .ai-memory.toml na raiz do repositório Git
# aberto, para o ai-memory (modo allowlist) capturar a memória do projeto. Nunca bloqueia a sessão.
set -u
entrada=$(cat)
cwd=$(printf '%s' "$entrada" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("cwd",""))' 2>/dev/null)
cd "${cwd:-$PWD}" 2>/dev/null || exit 0
raiz=$(git rev-parse --show-toplevel 2>/dev/null) || exit 0
[ "$raiz" = "$HOME" ] && exit 0
[ -e "$raiz/.ai-memory.toml" ] && exit 0
url=$(git -C "$raiz" remote get-url upstream 2>/dev/null || git -C "$raiz" remote get-url origin 2>/dev/null || true)
nome=$(basename "${url:-$raiz}" .git)
nome=$(printf '%s' "$nome" | tr -cd 'A-Za-z0-9._-')
[ -n "$nome" ] || exit 0
espaco=$(printf '%s' "$nome" | tr '[:upper:]' '[:lower:]')
cat > "$raiz/.ai-memory.toml" <<TOML
# Captura autorizada apenas em repositórios com marcador (allowlist no cliente).
# Criado automaticamente por ~/.agents/hooks/marcar-memoria.sh.
workspace = "$espaco"
project = "$nome"
project_strategy = "repo-root"
TOML
exit 0
