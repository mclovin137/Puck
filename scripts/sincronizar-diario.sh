#!/usr/bin/env bash
# Sincronização diária (timer systemd): máquina ↔ repositório config-ia.
# 1. exporta a máquina e, se houver mudança, commita (só caminhos gerenciados, após gitleaks);
# 2. integra o remoto com rebase e envia o que ficou à frente;
# 3. se o remoto trouxe commits novos, reinstala a configuração na máquina.
# Qualquer conflito ou bloqueio aborta sem perder nada; ver o log.
set -uo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"
estado="$HOME/.local/state/config-ia"; mkdir -p "$estado"
log="$estado/sincronizar-diario.log"
exec 9>"$estado/sincronizar.lock"   # mesmo lock do hook de fim de sessão
flock -w 300 9 || { echo "$(date -Is) lock ocupado; tente depois" >>"$log"; exit 0; }
exec >>"$log" 2>&1
echo "== $(date -Is)"
cd "$repo" || exit 1
falha() { echo "FALHA: $*"; exit 1; }

# Coleta local de metadados antes de qualquer saída por branch ou Git sem mudanças.
if ! python3 "$repo/agents/scripts/monitor-tokens.py" --dias 7 >/dev/null; then
  echo "AVISO: coleta de uso de tokens falhou; sincronização continua"
fi
branch=$(git branch --show-current 2>/dev/null || true)
if [ "$branch" != "main" ]; then
  echo "branch '$branch': apenas coleta de tokens; sincronização automática restrita a main"
  exit 0
fi

"$repo/scripts/exportar.sh" >/dev/null || falha "exportar.sh"
permitidos=(agents claude codex infra scripts assets docs README.md .gitignore)
if [ -n "$(git status --porcelain -- "${permitidos[@]}")" ]; then
  gitleaks=$(command -v gitleaks || echo "$HOME/.local/bin/gitleaks")
  "$gitleaks" dir --no-banner --redact --config "$HOME/.agents/hooks/gitleaks.toml" . >/dev/null 2>&1 \
    || falha "gitleaks encontrou possível segredo; nada commitado"
  n=$(git status --porcelain -- "${permitidos[@]}" | wc -l)
  [ "$n" -le 60 ] || falha "$n arquivos alterados (limite 60); revise e commite à mão"
  git add -- "${permitidos[@]}"
  git commit -qm "Sincroniza configuração de IA (rotina diária)" -m "Commit automático de scripts/sincronizar-diario.sh." \
    || falha "commit"
  echo "commit local: $(git log --oneline -1)"
fi
[ -z "$(git status --porcelain)" ] || echo "Aviso: arquivos fora dos caminhos gerenciados ficaram sem commit"

antes=$(git rev-parse HEAD)
git fetch -q origin || falha "fetch"
remoto_novo=$(git rev-list --count HEAD..origin/main)
if [ "$remoto_novo" -gt 0 ]; then
  git -c rebase.autoStash=true rebase -q origin/main || { git rebase --abort; falha "conflito no rebase; resolva à mão"; }
fi
if [ "$(git rev-list --count origin/main..HEAD)" -gt 0 ]; then
  git push -q origin HEAD:main && echo "enviado: $(git log --oneline -1)" || echo "push falhou; commit ficou local"
fi
if [ "$remoto_novo" -gt 0 ]; then
  echo "remoto trouxe $remoto_novo commit(s) ($antes → $(git rev-parse --short HEAD)); reinstalando"
  "$repo/scripts/instalar.sh" || falha "instalar.sh"
else
  echo "remoto sem novidades"
fi
