#!/usr/bin/env bash
# Copia a configuração atual de IA desta máquina para o repositório (máquina → repo).
# Exclui credenciais, históricos, caches, arquivo morto e dados específicos da máquina.
set -euo pipefail
repo="${1:-$(cd "$(dirname "$0")/.." && pwd)}"  # alvo opcional: worktree da sincronização
# Skills clonadas de upstream (ex.: humanizer) mantêm só o que o agente usa; empacotamento do upstream fica fora.
aqui="$(cd "$(dirname "$0")" && pwd)"  # filtro ao lado do exportador (cópia instalada na sincronização)
rsync -a --delete --exclude '_arquivo/' --exclude 'agentes/ultron/' --exclude '.git/' --exclude '.puck-repo' --exclude '__pycache__/' \
  --exclude 'skills/humanizer/.github/' --exclude 'skills/humanizer/.cursor-plugin/' --exclude 'skills/humanizer/.claude-plugin/' \
  --exclude 'skills/humanizer/scripts/' --exclude 'skills/humanizer/CHANGELOG.md' --exclude 'skills/humanizer/README.md' \
  --exclude 'skills/humanizer/AGENTS.md' \
  "$HOME/.agents/" "$repo/agents/"
mkdir -p "$repo/clientes/claude/agents" "$repo/clientes/codex/agents"
rsync -a --delete "$HOME/.claude/agents/" "$repo/clientes/claude/agents/"
jq 'del(.skipDangerousModePermissionPrompt, .theme, .agentPushNotifEnabled)' "$HOME/.claude/settings.json" > "$repo/clientes/claude/settings.json"
rsync -a --delete "$HOME/.codex/agents/" "$repo/clientes/codex/agents/"
cp "$HOME/.codex/hooks.json" "$repo/clientes/codex/hooks.json"
# Hooks: só os do Puck vão para o template (hooks de outros projetos ficam na máquina).
for f in "$repo/clientes/claude/settings.json" "$repo/clientes/codex/hooks.json"; do
  python3 -I "$aqui/filtrar-hooks.py" "$f" "$HOME"
done
# config.toml sem confiança de projetos, estado de hooks, avisos e preferências de TUI (específicos da máquina).
python3 - "$HOME/.codex/config.toml" "$repo/clientes/codex/config.toml" <<'PY'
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
grep -rlF "$HOME" "$repo/agents" "$repo/clientes/claude" "$repo/clientes/codex" 2>/dev/null | xargs -r -d '\n' sed -i "s|$HOME|__HOME__|g"
echo "Exportado para $repo. Revise com: git -C $repo status && git -C $repo diff"
