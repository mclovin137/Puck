#!/usr/bin/env bash
# Classifica a task corrente como PONTUAL ou ÉPICO — docs/roles.md §6.3.5.
#
# Existe porque "task pontual" não pode ser autodeclaração: sem verificação, a distinção
# vira julgamento caso a caso, que é exatamente o que a regra elimina. O critério é o diff.
#
# Uso:  ./classificar-task.sh [base]            classifica (default base: origin/main)
#       ./classificar-task.sh [base] --exigir-registro
#           reprova (exit 1) se a task for de ÉPICO e não houver registro escrito referenciado.
#           Registro = PRD de épico (docs/prd/ENN-*.md) OU task com PRD-lite (docs/tasks/NNNN-*.md).
#           QUAL das duas usar é decisão do PO (§6.2.6); o CI só exige que exista e seja citado.
#
# Saída: PONTUAL ou EPICO na stdout; motivos no stderr.

set -uo pipefail

BASE="${1:-origin/main}"
[ "${1:-}" = "--exigir-registro" ] && BASE="origin/main"
EXIGIR=0
for arg in "$@"; do [ "$arg" = "--exigir-registro" ] && EXIGIR=1; done

git rev-parse --verify "$BASE" >/dev/null 2>&1 || BASE=main
git rev-parse --verify "$BASE" >/dev/null 2>&1 || {
  echo "base '$BASE' não existe" >&2; exit 2;
}

ARQUIVOS=$(git diff --name-only "$BASE"...HEAD)
[ -z "$ARQUIVOS" ] && { echo "PONTUAL"; echo "diff vazio" >&2; exit 0; }

motivos=()
casa() { printf '%s\n' "$ARQUIVOS" | grep -qE "$1"; }

# 1. schema de banco
casa '^backend/migrations/' && motivos+=("1. altera schema (backend/migrations/)")

# 2. dependências
casa '^(backend/go\.(mod|sum)|app/pubspec\.(yaml|lock)|e2e/package(-lock)?\.json)$' \
  && motivos+=("2. mexe em dependência (manifesto alterado)")

# 3. contrato de API
casa '^backend/internal/.*/(api|dto)/' && motivos+=("3. altera contrato de API (api/ ou dto/)")

# 4. segurança / infraestrutura
casa '^(backend/internal/platform/(appkey|ratelimit|secureheaders|logger)/|deploy/|\.github/workflows/)' \
  && motivos+=("4. toca superfície de segurança/infra")

# 5. motor de decisão clínica
casa '^backend/internal/(busca|pontuacao|tentativa|caso)/.*service/' \
  && motivos+=("5. toca o motor de decisão clínica (service/)")

# 6. volume escrito à mão
#    Gerados por ferramenta não contam (§6.3.2): build, lock, .g.dart, ícones do Flutter.
MANUAIS=$(printf '%s\n' "$ARQUIVOS" | grep -vcE '(^|/)(build|\.dart_tool)/|\.(g|freezed)\.dart$|(^|/)(package-lock\.json|pubspec\.lock|go\.sum)$' || true)
[ "$MANUAIS" -gt 10 ] && motivos+=("6. $MANUAIS arquivos escritos à mão (teto pontual: 10)")

if [ ${#motivos[@]} -eq 0 ]; then
  echo "PONTUAL"
  echo "nenhum gatilho de épico no diff ($MANUAIS arquivo(s) à mão)" >&2
  exit 0
fi

echo "EPICO"
{
  echo "task de ÉPICO — gatilhos (docs/roles.md §6.3.5):"
  printf '  ✗ %s\n' "${motivos[@]}"
} >&2

if [ "$EXIGIR" = 1 ]; then
  # O registro precisa EXISTIR e estar CITADO (corpo do PR ou plan.md). Duas formas valem:
  #   docs/prd/ENN-*.md    PRD do épico  — muda o domínio do produto
  #   docs/tasks/NNNN-*.md task c/ PRD-lite — muda processo/tooling/CI/governança (§6.2.6)
  # Qual usar é decisão do PO. O CI não opina nisso; só recusa trabalho sem registro.
  CORPO="${PR_BODY:-}"
  citado() {
    printf '%s' "$CORPO" | grep -qE "$1" || grep -qE "$1" plan.md 2>/dev/null
  }

  if ls docs/prd/E[0-9]*.md >/dev/null 2>&1 && citado 'docs/prd/E[0-9]+'; then
    echo "registro: PRD de épico referenciado — ok" >&2
    exit 0
  fi

  if ls docs/tasks/[0-9]*.md >/dev/null 2>&1 && citado 'docs/tasks/[0-9]{4}'; then
    echo "registro: task com PRD-lite referenciada — ok" >&2
    exit 0
  fi

  {
    echo "REPROVADO: task de ÉPICO sem registro escrito (docs/roles.md §6.2)."
    echo "Escolha uma forma e cite-a no corpo do PR ou no plan.md:"
    echo "  · PRD do épico       docs/prd/ENN-*.md      — muda o domínio do produto"
    echo "  · Task com PRD-lite  docs/tasks/NNNN-*.md   — muda processo/tooling/CI (§6.2.6)"
    echo "Ou quebre a task até ela ficar pontual."
  } >&2
  exit 1
fi
exit 0
