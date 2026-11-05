#!/usr/bin/env bash
# SessionEnd (Claude Code e Codex): exporta a configuração de IA para o repositório config-ia e,
# se houver mudança real, roda o gitleaks, faz commit e push. Roda em segundo plano e nunca bloqueia.
set -u
cat >/dev/null  # consome a entrada do hook
repo=$(cat "$HOME/.agents/.config-ia-repo" 2>/dev/null) || exit 0
log="$HOME/.local/state/config-ia/sincronizar.log"; mkdir -p "$(dirname "$log")"
(
  exec 9>"$HOME/.local/state/config-ia/sincronizar.lock"
  flock -n 9 || exit 0
  {
    echo "== $(date -Is)"
    if [ -f "$repo/agents/scripts/monitor-tokens.py" ]; then
      python3 "$repo/agents/scripts/monitor-tokens.py" --dias 7 >/dev/null || echo "AVISO: coleta de uso de tokens falhou; hook continua"
    else
      echo "AVISO: coletor de uso de tokens indisponível"
    fi
    [ -x "$repo/scripts/exportar.sh" ] || { echo "exportar.sh indisponível; somente coleta executada"; exit 0; }
    cd "$repo" || { echo "repositório indisponível; somente coleta executada"; exit 0; }
    branch=$(git branch --show-current 2>/dev/null || true)
    if [ "$branch" != "main" ]; then
      echo "branch '$branch': somente coleta; export/commit/push automáticos restritos a main"
      exit 0
    fi
    "$repo/scripts/exportar.sh" >/dev/null
    if [ -z "$(git status --porcelain)" ]; then echo "sem mudanças"; exit 0; fi
    gitleaks=$(command -v gitleaks || echo "$HOME/.local/bin/gitleaks")
    if ! "$gitleaks" dir --no-banner --redact --config "$HOME/.agents/hooks/gitleaks.toml" . >/dev/null 2>&1; then
      echo "BLOQUEADO: gitleaks encontrou possível segredo; nada commitado. Rode: gitleaks dir --redact $repo"; exit 1
    fi
    # Só caminhos gerenciados entram; mudança grande demais exige revisão manual.
    permitidos=(agents claude codex infra scripts README.md .gitignore)
    alterados=$(git status --porcelain -- "${permitidos[@]}" | wc -l)
    if [ "$alterados" -gt 60 ]; then echo "ABORTADO: $alterados arquivos alterados (limite 60); revise e faça commit manual"; exit 1; fi
    if git status --porcelain | grep -vqE ' (agents|claude|codex|infra|scripts)/| README\.md$| \.gitignore$'; then echo "Aviso: arquivos fora dos caminhos permitidos ficaram sem commit"; fi
    areas=$(git status --porcelain -- "${permitidos[@]}" | awk '{print $2}' | awk -F/ '{print ($1=="agents" && NF>2) ? $1"/"$2 : $1}' | sort -u | paste -sd, -)
    git add -- "${permitidos[@]}"
    git -c user.name="$(git config user.name || echo config-ia)" -c user.email="$(git config user.email || echo config-ia@local)" \
      commit -qm "Sincroniza configuração de IA ($areas)" -m "Commit automático do hook sincronizar-config ao fim da sessão."
    git push -q && echo "enviado: $(git log --oneline -1)" || echo "push falhou; o commit ficou local"
  } >>"$log" 2>&1
) </dev/null >/dev/null 2>&1 &
exit 0
