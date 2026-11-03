#!/usr/bin/env bash
# Copia a configuração atual de IA desta máquina para o repositório (máquina → repo).
# Exclui credenciais, históricos, caches, arquivo morto e dados específicos da máquina.
set -euo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"
rsync -a --delete --exclude '_arquivo/' --exclude '.git/' --exclude '.config-ia-repo' "$HOME/.agents/" "$repo/agents/"
mkdir -p "$repo/claude/agents" "$repo/codex/agents"
rsync -a --delete "$HOME/.claude/agents/" "$repo/claude/agents/"
jq 'del(.skipDangerousModePermissionPrompt, .model, .effortLevel, .theme, .agentPushNotifEnabled)' "$HOME/.claude/settings.json" > "$repo/claude/settings.json"
rsync -a --delete "$HOME/.codex/agents/" "$repo/codex/agents/"
cp "$HOME/.codex/hooks.json" "$repo/codex/hooks.json"
# config.toml sem confiança de projetos, estado de hooks, avisos e preferências de TUI (específicos da máquina).
python3 - "$HOME/.codex/config.toml" "$repo/codex/config.toml" <<'PY'
import re, sys
saida, pular = [], False
for linha in open(sys.argv[1], encoding="utf-8"):
    cab = re.match(r"^\[([^\]]+)\]", linha)
    if cab:
        pular = re.match(r'(projects\.|hooks\.state|notice|tui)', cab.group(1)) is not None
    if not pular:
        saida.append(linha)
open(sys.argv[2], "w", encoding="utf-8").write("".join(saida))
PY
# Caminho do usuário vira marcador portável.
grep -rlF "$HOME" "$repo/agents" "$repo/claude" "$repo/codex" 2>/dev/null | xargs -r -d '\n' sed -i "s|$HOME|__HOME__|g"
echo "Exportado para $repo. Revise com: git -C $repo status && git -C $repo diff"
