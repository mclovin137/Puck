#!/usr/bin/env bash
# SessionEnd (Claude Code e Codex): coleta metadados locais de uso de tokens, em segundo plano.
# Não exporta, não commita e não faz push: mudança de configuração de IA é crítica
# (rules.md) e é proposta por PR (scripts/sincronizar-diario.sh); instalar o que chega a main é manual.
set -u
cat >/dev/null  # consome a entrada do hook
repo=$(cat "$HOME/.agents/.config-ia-repo" 2>/dev/null) || exit 0
log="$HOME/.local/state/config-ia/sincronizar.log"; mkdir -p "$(dirname "$log")"
(
  {
    echo "== $(date -Is) (fim de sessão)"
    if [ -f "$repo/agents/scripts/monitor-tokens.py" ]; then
      python3 "$repo/agents/scripts/monitor-tokens.py" --dias 7 >/dev/null || echo "AVISO: coleta de uso de tokens falhou; hook continua"
    else
      echo "AVISO: coletor de uso de tokens indisponível"
    fi
  } >>"$log" 2>&1
) </dev/null >/dev/null 2>&1 &
exit 0
