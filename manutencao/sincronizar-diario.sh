#!/usr/bin/env bash
# Sincronização diária (timer systemd), sem push em main e sem executar código do repositório:
# roda da cópia INSTALADA (~/.local/lib/config-ia/, gravada por instalar.sh) e usa o repositório só como dados Git.
# 1. coleta metadados locais de tokens com o coletor instalado (~/.agents/scripts);
# 2. só faz fetch de origin/main e avisa se há commits a instalar; nunca avança a cópia de trabalho nem reinstala;
# 3. só se a máquina estiver instalada em origin/main (estado/instalado.sha), exporta a máquina numa worktree isolada e, se houver diferença, passa o gitleaks,
#    commita numa branch sync/<host>-<data> e abre PR para revisão. Merge é sempre manual.
# Conflito, bloqueio ou PR de sincronização pendente abortam sem perder nada; ver o log.
set -uo pipefail
lib="$(cd "$(dirname "$0")" && pwd)"   # exportar.sh instalado ao lado deste script
repo=$(cat "$HOME/.agents/.config-ia-repo" 2>/dev/null) || { echo "repositório config-ia não registrado" >&2; exit 0; }
estado="$HOME/.local/state/config-ia"; mkdir -p "$estado"
log="$estado/sincronizar-diario.log"
exec 9>"$estado/sincronizar.lock"   # evita execuções simultâneas da rotina
flock -w 300 9 || { echo "$(date -Is) lock ocupado; tente depois" >>"$log"; exit 0; }
exec >>"$log" 2>&1
echo "== $(date -Is)"
cd "$repo" || exit 1
falha() { echo "FALHA: $*"; exit 1; }

# Coleta local de metadados antes de qualquer saída por branch ou Git sem mudanças.
if ! python3 "$HOME/.agents/scripts/monitor-tokens.py" --dias 7 >/dev/null; then
  echo "AVISO: coleta de uso de tokens falhou; sincronização continua"
fi
branch=$(git branch --show-current 2>/dev/null || true)
if [ "$branch" != "main" ]; then
  echo "branch '$branch': apenas coleta de tokens; sincronização automática restrita a main"
  exit 0
fi

# 2. Só fetch: main não tem proteção de branch garantida, então nada de origin/main é executado
#    nem instalado sem decisão humana (git pull --ff-only + manutencao/instalar.sh, depois de revisar).
T="timeout 120"
$T git fetch -q origin || falha "fetch"
remoto_novo=$(git rev-list --count HEAD..origin/main) || falha "rev-list"
if [ "$remoto_novo" -gt 0 ]; then
  echo "origin/main tem $remoto_novo commit(s) não integrados; revise, faça pull --ff-only e rode manutencao/instalar.sh"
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
pendente=$($T gh pr list --state open --json headRefName --jq "[.[] | select(.headRefName | test(\"^sync/$host-[0-9]{8}-[0-9]{6}$\"))] | length" 2>/dev/null) \
  || falha "gh pr list falhou; não gerar PR duplicado às cegas"
if [ "${pendente:-0}" -gt 0 ]; then echo "PR de sincronização pendente para $host; revise antes de gerar outro"; exit 0; fi
wt="$estado/sync-worktree"
git worktree remove --force "$wt" >/dev/null 2>&1 || true
nova="sync/$host-$(date +%Y%m%d-%H%M%S)"  # único por execução: reexecução no dia não exige push forçado
git worktree add -q -B "$nova" "$wt" origin/main || falha "worktree"
limpar() { git -C "$repo" worktree remove --force "$wt" >/dev/null 2>&1 || true; }
trap limpar EXIT
"$lib/exportar.sh" "$wt" >/dev/null || falha "exportar.sh"  # exportador instalado, nunca o da worktree
permitidos=()
for c in agents clientes infra manutencao docs README.md .gitignore; do [ -e "$wt/$c" ] && permitidos+=("$c"); done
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
git -C "$wt" -c core.hooksPath=/dev/null -c user.name="$(git config user.name || echo config-ia)" -c user.email="$(git config user.email || echo config-ia@local)" \
  commit -qm "Sincroniza configuração de IA ($host)" \
  -m "Commit automático de manutencao/sincronizar-diario.sh. Mudança de configuração de IA é crítica: revisar antes do merge." \
  || falha "commit"
$T git -C "$wt" -c core.hooksPath=/dev/null push -q -u origin "$nova" || falha "push da branch $nova"
echo "branch enviada: $nova ($(git -C "$wt" log --oneline -1))"
base_pr=main; git ls-remote --exit-code --heads origin dev >/dev/null 2>&1 && base_pr=dev  # integração da sprint
$T gh pr create --head "$nova" --base "$base_pr" --title "Sincroniza configuração de IA ($host)" \
  --body "Exportado automaticamente da máquina $host. Nível crítico (configuração de agentes/hooks): revisar diff e segurança antes do merge." \
  || falha "PR não aberto; branch $nova ficou no remoto — crie o PR manualmente"
echo "PR aberto para $nova"
