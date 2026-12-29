#!/usr/bin/env bash
# Restaura a configuração do repositório nesta máquina (repo → máquina), com backup do que existir.
set -euo pipefail
: "${HOME:?HOME vazio ou indefinido}"
repo="$(cd "$(dirname "$0")/.." && pwd)"
if ! codex_bin=$(command -v codex); then
  echo "Erro: codex não está no PATH; timers de análise semanal não podem ser instalados." >&2
  exit 1
fi
codex_bin_dir=$(dirname "$codex_bin")
bkp="$HOME/.puck-backup/$(date +%Y%m%d%H%M%S)"; mkdir -p "$bkp"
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
# Reorganização de pastas: remover caminhos antigos para o export (rsync --delete) não os trazer de volta.
rm -rf -- "$HOME/.agents/agentes/apoio" "$HOME/.agents/agentes/prompts" \
  "$HOME/.agents/referencias" "$HOME/.agents/agentes/ultron"
# >>> retirada-playbooks
# Retirada de agents/playbooks/ (v1.12.0, ADR 004): remove só os arquivos gerenciados e a pasta se ficar vazia,
# preservando arquivos extras locais do operador e mantendo o anexo playbook-redes.md do Jarvis.
rm -f -- \
  "$HOME/.agents/playbooks/README.md" \
  "$HOME/.agents/playbooks/playbook-backend.md" \
  "$HOME/.agents/playbooks/playbook-coesao-acoplamento.md" \
  "$HOME/.agents/playbooks/playbook-database.md" \
  "$HOME/.agents/playbooks/playbook-documentacao.md" \
  "$HOME/.agents/playbooks/playbook-security.md" \
  "$HOME/.agents/playbooks/playbook-sre.md"
rmdir -- "$HOME/.agents/playbooks" 2>/dev/null || true
# <<< retirada-playbooks
rm -f -- "$HOME/.agents/scripts/gateway-config.py" "$HOME/.agents/scripts/tests/test_gateway_config.py"
copiar "$repo/clientes/claude/agents/" "$HOME/.claude/agents/"
copiar "$repo/clientes/codex/agents/" "$HOME/.codex/agents/"
# >>> migracao-nomes
# Migração de nomes: o backup acima preserva os arquivos gerenciados antigos.
# Remover só os nomes substituídos; outros agentes locais são preservados.
rm -f -- "$HOME/.agents/agentes/produto.md" "$HOME/.agents/agentes/c4-diagram-generator.md" \
  "$HOME/.claude/agents/produto.md" "$HOME/.claude/agents/c4-diagram-generator.md" \
  "$HOME/.codex/agents/produto.toml" "$HOME/.codex/agents/c4_diagram_generator.toml" \
  "$HOME/.agents/agentes/leonardo-da-vinci.md" "$HOME/.claude/agents/leonardo-da-vinci.md" \
  "$HOME/.codex/agents/leonardo_da_vinci.toml" \
  "$HOME/.agents/agentes/ultron.md" "$HOME/.claude/agents/ultron.md" "$HOME/.codex/agents/ultron.toml" \
  "$HOME/.agents/agentes/atlas.md" "$HOME/.claude/agents/atlas.md" "$HOME/.codex/agents/atlas.toml" \
  "$HOME/.agents/agentes/horus.md" "$HOME/.claude/agents/horus.md" "$HOME/.codex/agents/horus.toml"
rm -f -- "$HOME/.agents/agentes/neo/system-prompt.md" "$HOME/.agents/agentes/neo/metodo-investigacao.md" \
  "$HOME/.agents/agentes/neo/playbook-redes.md"
# Atlas e Hórus deixaram de existir (v1.3.0) e o hook os trata como papel desconhecido (somente leitura):
# nenhum adaptador antigo pode sobrar depois da instalação.
for resto in "$HOME/.agents/agentes/atlas.md" "$HOME/.claude/agents/atlas.md" "$HOME/.codex/agents/atlas.toml" \
             "$HOME/.agents/agentes/horus.md" "$HOME/.claude/agents/horus.md" "$HOME/.codex/agents/horus.toml"; do
  if [ -e "$resto" ] || [ -L "$resto" ]; then
    echo "Erro: adaptador extinto não removido: $resto" >&2
    exit 1
  fi
done
# <<< migracao-nomes
# settings.json e hooks.json: merge por comando; hooks de terceiros são preservados (backup + escrita atômica;
# JSON inválido aborta sem gravar).
python3 "$repo/manutencao/mesclar-hooks.py" "$HOME/.claude/settings.json" "$repo/clientes/claude/settings.json" "$HOME" "$bkp/mesclagem"
python3 "$repo/manutencao/mesclar-hooks.py" "$HOME/.codex/hooks.json" "$repo/clientes/codex/hooks.json" "$HOME" "$bkp/mesclagem"
# config.toml: preserva [projects.*]/[hooks.state] locais e substitui o resto pelo do repositório.
python3 - "$HOME/.codex/config.toml" "$repo/clientes/codex/config.toml" "$HOME" <<'PY'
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
echo "$repo" > "$HOME/.agents/.puck-repo"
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
  git -C "$p" -c user.name=puck -c user.email=puck@local commit -qm "Atualiza plugin fluxo v$plugin_version"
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
# Migração de nome do diretório de dados do ai-memory (prospero-ai-memory → ai-memory): sem mover nem
# apagar nada; o nome novo vira link para o antigo, preservando a memória existente (reversível: rm do link).
dados_antigo="$HOME/.local/share/prospero-ai-memory"; dados_novo="$HOME/.local/share/ai-memory"
if [ -d "$dados_antigo" ] && [ ! -e "$dados_novo" ] && [ ! -L "$dados_novo" ]; then
  mkdir -p "$(dirname "$dados_novo")" && ln -s "$dados_antigo" "$dados_novo" \
    && echo "ai-memory: $dados_novo agora aponta para os dados existentes em $dados_antigo"
fi
# Servidor ai-memory compartilhado (dados no host, fora do repositório).
if command -v docker >/dev/null 2>&1; then
  docker compose -f "$repo/infra/memoria/compose.yml" up -d --wait >/dev/null 2>&1 || echo "Aviso: não foi possível subir infra/memoria; rode: docker compose -f $repo/infra/memoria/compose.yml up -d" >&2
fi
# Rotina diária de sincronização (timer systemd de usuário), se houver systemd.
if systemctl --user show-environment >/dev/null 2>&1; then
  ud="$HOME/.config/systemd/user"; mkdir -p "$ud"
  python3 - "$repo" "$HOME" "$codex_bin" "$codex_bin_dir" "$ud" <<'PY'
import pathlib, sys
repo, home, codex_bin, bin_dir, dest = sys.argv[1:]
def escape(value):
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$")
values = {"__REPO__": escape(repo), "__HOME__": escape(home),
          "__CODEX_BIN__": escape(codex_bin), "__BIN_DIR__": escape(bin_dir)}
units = ("puck-sincronizar.service", "puck-sincronizar.timer",
         "puck-tokens-semanal.service", "puck-tokens-semanal.timer")
for name in units:
    text = (pathlib.Path(repo) / "infra/systemd" / name).read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace(key, value)
    (pathlib.Path(dest) / name).write_text(text, encoding="utf-8")
PY
  if command -v systemd-analyze >/dev/null 2>&1; then
    if ! systemd-analyze --user verify "$ud/puck-tokens-semanal.service" "$ud/puck-tokens-semanal.timer"; then
      echo "Erro: unidades semanais rejeitadas pelo parser systemd; timer não foi ativado." >&2
      exit 1
    fi
  fi
  if ! systemctl --user daemon-reload; then
    echo "Erro: systemd de usuário não recarregou os timers; semanal não foi ativado." >&2
    exit 1
  fi
  if ! systemctl --user enable --now puck-sincronizar.timer puck-tokens-semanal.timer; then
    echo "Erro: não foi possível ativar ambos os timers de usuário; verifique systemctl --user status." >&2
    exit 1
  fi
  if ! systemctl --user is-enabled puck-tokens-semanal.timer; then
    echo "Erro: timer semanal não está habilitado após a instalação." >&2
    exit 1
  fi
  if ! systemctl --user is-active --quiet puck-tokens-semanal.timer; then
    echo "Erro: timer semanal habilitado mas inativo; verifique a unidade e os logs systemd." >&2
    exit 1
  fi
  systemctl --user list-timers puck-sincronizar.timer puck-tokens-semanal.timer --no-pager
else
  echo "Aviso: systemd de usuário indisponível; arquivos foram copiados, mas timers diário e semanal NÃO estão ativos. Ative-os quando systemd estiver disponível." >&2
fi
# Rotina diária roda de cópia instalada (revisada ao instalar), nunca direto do repositório.
mkdir -p "$HOME/.local/lib/puck"
install -m 0755 "$repo/manutencao/sincronizar-diario.sh" "$repo/manutencao/exportar.sh" \
  "$repo/manutencao/filtrar-hooks.py" "$HOME/.local/lib/puck/"
mkdir -p "$HOME/.local/state/puck"
git -C "$repo" rev-parse HEAD > "$HOME/.local/state/puck/instalado.sha" 2>/dev/null || true
echo "Instalado. Backup anterior em $bkp. Reinicie o Claude Code e o Codex."
