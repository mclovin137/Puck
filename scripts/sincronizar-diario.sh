#!/usr/bin/env bash
# Sincronização diária (timer systemd), sem push em main:
# 1. coleta metadados locais de tokens;
# 2. integra origin/main na cópia local (só fast-forward); NÃO reinstala sozinho (instalar.sh é manual);
# 3. só se a máquina estiver instalada em origin/main (estado/instalado.sha), exporta a máquina numa worktree isolada e, se houver diferença, passa o gitleaks,
#    commita numa branch sync/<host>-<data> e abre PR para revisão. Merge é sempre manual.
# Conflito, bloqueio ou PR de sincronização pendente abortam sem perder nada; ver o log.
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

# 2. Remoto → cópia local (somente fast-forward). NÃO reinstala automaticamente: main não tem proteção
#    de branch garantida, então instalar o que chegou exige decisão humana (scripts/instalar.sh).
T="timeout 120"
$T git fetch -q origin || falha "fetch"
remoto_novo=$(git rev-list --count HEAD..origin/main)
if [ "$remoto_novo" -gt 0 ]; then
  git merge -q --ff-only origin/main || falha "main local divergiu de origin/main; resolva à mão"
  echo "remoto trouxe $remoto_novo commit(s); revise e rode scripts/instalar.sh para aplicá-los na máquina"
fi
instalado=$(cat "$estado/instalado.sha" 2>/dev/null || true)
if [ "$instalado" != "$(git rev-parse origin/main)" ]; then
  # Máquina não corresponde a origin/main: exportar agora geraria PR revertendo commits não instalados.
  echo "máquina não está instalada em origin/main ($(git rev-parse --short origin/main)); export adiado até rodar instalar.sh"
  exit 0
fi

# 3. Máquina → PR (worktree isolada; a cópia de trabalho de main não é tocada).
host=$(hostname -s 2>/dev/null | tr -cd 'A-Za-z0-9-'); host=${host:-maquina}
command -v gh >/dev/null 2>&1 || falha "gh ausente; sem ele não há checagem de PR pendente nem abertura de PR"
pendente=$($T gh pr list --state open --json headRefName --jq "[.[] | select(.headRefName | startswith(\"sync/$host-\"))] | length" 2>/dev/null) \
  || falha "gh pr list falhou; não gerar PR duplicado às cegas"
if [ "${pendente:-0}" -gt 0 ]; then echo "PR de sincronização pendente para $host; revise antes de gerar outro"; exit 0; fi
wt="$estado/sync-worktree"
git worktree remove --force "$wt" >/dev/null 2>&1 || true
nova="sync/$host-$(date +%Y%m%d-%H%M%S)"  # único por execução: reexecução no dia não exige push forçado
git worktree add -q -B "$nova" "$wt" origin/main || falha "worktree"
limpar() { git -C "$repo" worktree remove --force "$wt" >/dev/null 2>&1 || true; }
trap limpar EXIT
"$wt/scripts/exportar.sh" >/dev/null || falha "exportar.sh"
permitidos=()
for c in agents claude codex infra scripts docs README.md .gitignore; do [ -e "$wt/$c" ] && permitidos+=("$c"); done
[ "${#permitidos[@]}" -gt 0 ] || falha "nenhum caminho gerenciado na worktree"
if [ -z "$(git -C "$wt" status --porcelain -- "${permitidos[@]}")" ]; then
  echo "máquina igual a origin/main"; limpar; git branch -q -D "$nova" 2>/dev/null; exit 0
fi
gitleaks=$(command -v gitleaks || echo "$HOME/.local/bin/gitleaks")
# Configuração do scanner vem de origin/main (revisada), nunca da máquina que está sendo exportada.
cfg="$estado/gitleaks-origin-main.toml"
git show origin/main:agents/hooks/gitleaks.toml > "$cfg" || falha "gitleaks.toml ausente em origin/main"
"$gitleaks" dir --no-banner --redact --config "$cfg" "$wt" >/dev/null 2>&1 \
  || falha "gitleaks encontrou possível segredo; nada commitado"
n=$(git -C "$wt" status --porcelain -- "${permitidos[@]}" | wc -l)
[ "$n" -le 60 ] || falha "$n arquivos alterados (limite 60); revise e commite à mão"
git -C "$wt" add -- "${permitidos[@]}"
git -C "$wt" -c user.name="$(git config user.name || echo config-ia)" -c user.email="$(git config user.email || echo config-ia@local)" \
  commit -qm "Sincroniza configuração de IA ($host)" \
  -m "Commit automático de scripts/sincronizar-diario.sh. Mudança de configuração de IA é crítica: revisar antes do merge." \
  || falha "commit"
$T git -C "$wt" push -q -u origin "$nova" || falha "push da branch $nova"
echo "branch enviada: $nova ($(git -C "$wt" log --oneline -1))"
$T gh pr create --head "$nova" --base main --title "Sincroniza configuração de IA ($host)" \
  --body "Exportado automaticamente da máquina $host. Nível crítico (configuração de agentes/hooks): revisar diff e segurança antes do merge." \
  || falha "PR não aberto; branch $nova ficou no remoto — crie o PR manualmente"
echo "PR aberto para $nova"
