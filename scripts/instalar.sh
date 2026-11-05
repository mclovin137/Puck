#!/usr/bin/env bash
# Restaura a configuração do repositório nesta máquina (repo → máquina), com backup do que existir.
set -euo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"
bkp="$HOME/.config-ia-backup/$(date +%Y%m%d%H%M%S)"; mkdir -p "$bkp"
for alvo in "$HOME/.agents" "$HOME/.claude/agents" "$HOME/.claude/settings.json" "$HOME/.claude/CLAUDE.md" \
            "$HOME/.codex/agents" "$HOME/.codex/hooks.json" "$HOME/.codex/config.toml" "$HOME/.codex/AGENTS.md"; do
  if [ -e "$alvo" ] || [ -L "$alvo" ]; then
    relativo=${alvo#"$HOME"/}
    destino="$bkp/$relativo"
    mkdir -p "$(dirname "$destino")"
    cp -a "$alvo" "$destino"
  fi
done
copiar() { rsync -a "$1" "$2"; { grep -rlF "__HOME__" "$2" 2>/dev/null || true; } | xargs -r sed -i "s|__HOME__|$HOME|g"; }
mkdir -p "$HOME/.agents" "$HOME/.claude/agents" "$HOME/.codex/agents"
copiar "$repo/agents/" "$HOME/.agents/"
copiar "$repo/claude/agents/" "$HOME/.claude/agents/"
copiar "$repo/codex/agents/" "$HOME/.codex/agents/"
sed "s|__HOME__|$HOME|g" "$repo/claude/settings.json" > "$HOME/.claude/settings.json"
sed "s|__HOME__|$HOME|g" "$repo/codex/hooks.json" > "$HOME/.codex/hooks.json"
# config.toml: preserva [projects.*]/[hooks.state] locais e substitui o resto pelo do repositório.
python3 - "$HOME/.codex/config.toml" "$repo/codex/config.toml" "$HOME" <<'PY'
import re, sys, os
local = open(sys.argv[1], encoding="utf-8").read() if os.path.exists(sys.argv[1]) else ""
manter, pegar = [], False
for linha in local.splitlines(True):
    cab = re.match(r"^\[([^\]]+)\]", linha)
    if cab: pegar = re.match(r'(projects\.|hooks\.state|notice|tui)', cab.group(1)) is not None
    if pegar: manter.append(linha)
novo = open(sys.argv[2], encoding="utf-8").read().replace("__HOME__", sys.argv[3])
open(sys.argv[1], "w", encoding="utf-8").write(novo.rstrip() + "\n" + ("\n" + "".join(manter) if manter else ""))
PY
echo "$repo" > "$HOME/.agents/.config-ia-repo"
ln -sfn "$HOME/.agents/AGENTS.md" "$HOME/.claude/CLAUDE.md"
ln -sfn "$HOME/.agents/AGENTS.md" "$HOME/.codex/AGENTS.md"
mkdir -p "$HOME/.claude/skills"
for s in "$HOME/.agents/skills"/*/; do n=$(basename "$s"); case "$n" in ai-memory-*) continue;; esac; ln -sfn "$HOME/.agents/skills/$n" "$HOME/.claude/skills/$n"; done
chmod +x "$HOME/.agents/hooks/"*.sh "$HOME/.agents/skills/diagnosticar-ci/"*.py
# Plugin fluxo: marketplaces fazem cache por versão/commit. Sincronize uma cópia Git
# contendo apenas o plugin e atualize explicitamente os caches dos dois clientes.
p="$HOME/.agents/plugins/fluxo"
rsync -a --delete --exclude='.git' "$repo/agents/plugins/fluxo/" "$p/"
repo_p=$(realpath "$p")
plugin_version=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["version"])' "$p/.codex-plugin/plugin.json")
claude_plugin_version=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["version"])' "$p/.claude-plugin/plugin.json")
if [ "$plugin_version" != "$claude_plugin_version" ]; then
  echo "Erro: versões dos manifestos Claude ($claude_plugin_version) e Codex ($plugin_version) do fluxo divergem" >&2
  exit 1
fi
if ! git -C "$p" rev-parse --is-inside-work-tree >/dev/null 2>&1 || [ "$(git -C "$p" rev-parse --show-toplevel)" != "$repo_p" ]; then
  git -C "$p" init -q -b main
fi
git -C "$p" add -A -- .
if ! git -C "$p" diff --cached --quiet; then
  git -C "$p" -c user.name=config-ia -c user.email=config-ia@local commit -qm "Atualiza plugin fluxo v$plugin_version"
fi

claude_market_path=$(claude plugin marketplace list --json | python3 -c 'import json,os,sys; items=json.load(sys.stdin); item=next((x for x in items if x.get("name")=="pessoal"),None); print(os.path.realpath(item.get("path", "")) if item and item.get("path") else "")')
if [ -z "$claude_market_path" ]; then
  claude plugin marketplace add "$p" --scope user
elif [ "$claude_market_path" != "$repo_p" ]; then
  echo "Erro: marketplace Claude 'pessoal' aponta para $claude_market_path, esperado $repo_p" >&2
  exit 1
fi
claude plugin marketplace update pessoal
claude_installed_version=$(claude plugin list --json | python3 -c 'import json,sys; items=json.load(sys.stdin); item=next((x for x in items if x.get("id")=="fluxo@pessoal"),None); print(item.get("version", "") if item else "")')
if [ -z "$claude_installed_version" ]; then
  claude plugin install fluxo@pessoal --scope user
elif [ "$claude_installed_version" != "$plugin_version" ]; then
  claude plugin update fluxo@pessoal --scope user
fi

codex_market_path=$(codex plugin marketplace list --json | python3 -c 'import json,os,sys; data=json.load(sys.stdin); item=next((x for x in data.get("marketplaces",[]) if x.get("name")=="pessoal"),None); src=(item or {}).get("marketplaceSource",{}); print(os.path.realpath((item or {}).get("root") or src.get("source", "")) if item else "")')
if [ -z "$codex_market_path" ]; then
  codex plugin marketplace add "$p"
elif [ "$codex_market_path" != "$repo_p" ]; then
  echo "Erro: marketplace Codex 'pessoal' aponta para $codex_market_path, esperado $repo_p" >&2
  exit 1
fi
codex_installed_version=$(codex plugin list --json | python3 -c 'import json,sys; data=json.load(sys.stdin); item=next((x for x in data.get("installed",[]) if x.get("pluginId")=="fluxo@pessoal"),None); print(item.get("version", "") if item else "")')
if [ "$codex_installed_version" != "$plugin_version" ]; then
  if [ -n "$codex_installed_version" ]; then codex plugin remove fluxo@pessoal; fi
  codex plugin add fluxo@pessoal
fi
# Servidor ai-memory compartilhado (dados no host, fora do repositório).
if command -v docker >/dev/null 2>&1; then
  docker compose -f "$repo/infra/memoria/compose.yml" up -d --wait >/dev/null 2>&1 || echo "Aviso: não foi possível subir infra/memoria; rode: docker compose -f $repo/infra/memoria/compose.yml up -d" >&2
fi
# Rotina diária de sincronização (timer systemd de usuário), se houver systemd.
if systemctl --user show-environment >/dev/null 2>&1; then
  ud="$HOME/.config/systemd/user"; mkdir -p "$ud"
  for u in config-ia-sincronizar.service config-ia-sincronizar.timer; do
    sed -e "s|__HOME__|$HOME|g" -e "s|__REPO__|$repo|g" "$repo/infra/systemd/$u" > "$ud/$u"
  done
  systemctl --user daemon-reload && systemctl --user enable --now config-ia-sincronizar.timer >/dev/null 2>&1 \
    || echo "Aviso: não foi possível ativar config-ia-sincronizar.timer" >&2
fi
echo "Instalado. Backup anterior em $bkp. Reinicie o Claude Code e o Codex."
