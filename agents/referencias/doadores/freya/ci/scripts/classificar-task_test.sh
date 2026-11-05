#!/usr/bin/env bash
#
# Testes do classificar-task.sh (docs/roles.md §6.3.5).
#
# O valor do script está em REPROVAR a autodeclaração: uma task que se diz pontual e escreve
# migration, dependência, contrato ou toca segurança tem que cair como ÉPICO. Um classificador
# que só sabe dizer "pontual" não classifica nada.
set -uo pipefail

SCRIPT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/classificar-task.sh"
falhas=0

# Monta um repositório git de mentira com um commit na base e outro na branch,
# tocando exatamente os arquivos pedidos.
montar_repo() {
  local dir="$1"; shift
  mkdir -p "$dir"
  git -C "$dir" init -q -b main
  git -C "$dir" config user.email t@t; git -C "$dir" config user.name t
  mkdir -p "$dir/backend/internal/health"
  echo "package health" > "$dir/backend/internal/health/health.go"
  git -C "$dir" add -A && git -C "$dir" commit -qm base

  git -C "$dir" checkout -qb tarefa
  for arquivo in "$@"; do
    mkdir -p "$dir/$(dirname "$arquivo")"
    echo "conteudo" >> "$dir/$arquivo"
  done
  git -C "$dir" add -A && git -C "$dir" commit -qm trabalho
}

verificar() {
  local nome="$1" esperado="$2" dir="$3"
  local real
  real=$(cd "$dir" && bash "$SCRIPT" main 2>/dev/null)
  if [ "$real" = "$esperado" ]; then
    echo "  ✓ $nome"
  else
    echo "  ✗ $nome — esperado '$esperado', veio '$real'"
    falhas=$((falhas + 1))
  fi
}

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

echo "Testando classificar-task.sh"

# ── Caso 1: ajuste isolado de código → PONTUAL ────────────────────────
montar_repo "$TMP/pontual" "backend/internal/health/health_test.go"
verificar "ajuste isolado é pontual" "PONTUAL" "$TMP/pontual"

# ── Caso 2: migration → ÉPICO (gatilho 1) ─────────────────────────────
montar_repo "$TMP/migration" "backend/migrations/000011_x.up.sql"
verificar "migration força épico" "EPICO" "$TMP/migration"

# ── Caso 3: dependência nova → ÉPICO (gatilho 2) ──────────────────────
montar_repo "$TMP/dep" "backend/go.mod"
verificar "dependência força épico" "EPICO" "$TMP/dep"

# ── Caso 4: contrato de API → ÉPICO (gatilho 3) ───────────────────────
montar_repo "$TMP/api" "backend/internal/caso/api/dto/resposta.go"
verificar "contrato de API força épico" "EPICO" "$TMP/api"

# ── Caso 5: superfície de segurança → ÉPICO (gatilho 4) ───────────────
montar_repo "$TMP/seg" "backend/internal/platform/appkey/appkey.go"
verificar "appkey força épico" "EPICO" "$TMP/seg"

# ── Caso 6: workflow de CI → ÉPICO (gatilho 4) ────────────────────────
montar_repo "$TMP/ci" ".github/workflows/backend-ci.yml"
verificar "workflow força épico" "EPICO" "$TMP/ci"

# ── Caso 7: motor clínico → ÉPICO (gatilho 5) ─────────────────────────
montar_repo "$TMP/motor" "backend/internal/pontuacao/service/calculo.go"
verificar "motor clínico força épico" "EPICO" "$TMP/motor"

# ── Caso 8: volume → ÉPICO (gatilho 6) ────────────────────────────────
# 11 arquivos comuns: acima do teto de 10.
arquivos=()
for i in $(seq 1 11); do arquivos+=("docs/nota-$i.md"); done
montar_repo "$TMP/volume" "${arquivos[@]}"
verificar "11 arquivos à mão forçam épico" "EPICO" "$TMP/volume"

# ── Caso 9: gerados não contam no volume (§6.3.2) ─────────────────────
# 11 arquivos, mas todos gerados por ferramenta → segue pontual.
gerados=()
for i in $(seq 1 11); do gerados+=("app/lib/modelo_$i.g.dart"); done
montar_repo "$TMP/gerados" "${gerados[@]}"
verificar "gerados não contam no teto" "PONTUAL" "$TMP/gerados"

# ── Caso 10: --exigir-registro reprova task de épico sem PRD ──────────────
montar_repo "$TMP/sem-prd" "backend/migrations/000012_y.up.sql"
if (cd "$TMP/sem-prd" && bash "$SCRIPT" main --exigir-registro >/dev/null 2>&1); then
  echo "  ✗ épico sem registro nenhum deveria reprovar"
  falhas=$((falhas + 1))
else
  echo "  ✓ épico sem registro nenhum reprova"
fi

# ── Caso 11: registro por PRD de épico → aprova ───────────────────────
montar_repo "$TMP/com-prd" "backend/migrations/000013_z.up.sql"
mkdir -p "$TMP/com-prd/docs/prd"
echo "# PRD do épico" > "$TMP/com-prd/docs/prd/E07-curadoria.md"
echo "PRD: docs/prd/E07-curadoria.md" > "$TMP/com-prd/plan.md"
git -C "$TMP/com-prd" add -A && git -C "$TMP/com-prd" commit -qm prd
if (cd "$TMP/com-prd" && bash "$SCRIPT" main --exigir-registro >/dev/null 2>&1); then
  echo "  ✓ registro por PRD de épico aprova"
else
  echo "  ✗ registro por PRD de épico deveria aprovar"
  falhas=$((falhas + 1))
fi

# ── Caso 12: registro por task com PRD-lite → aprova (§6.2.6) ─────────
# O caso do meio: muda processo/CI, não o domínio do produto. Decisão do PO.
montar_repo "$TMP/com-lite" ".github/workflows/x.yml"
mkdir -p "$TMP/com-lite/docs/tasks"
echo "# Task 0078 — PRD-lite" > "$TMP/com-lite/docs/tasks/0078-processo.md"
echo "Task: docs/tasks/0078-processo.md" > "$TMP/com-lite/plan.md"
git -C "$TMP/com-lite" add -A && git -C "$TMP/com-lite" commit -qm lite
if (cd "$TMP/com-lite" && bash "$SCRIPT" main --exigir-registro >/dev/null 2>&1); then
  echo "  ✓ registro por task com PRD-lite aprova"
else
  echo "  ✗ registro por task com PRD-lite deveria aprovar"
  falhas=$((falhas + 1))
fi

# ── Caso 13: arquivo de registro existe mas NÃO é citado → reprova ────
# Sem esta, bastaria ter qualquer task antiga no repo para o gate passar.
montar_repo "$TMP/nao-citado" "backend/migrations/000014_w.up.sql"
mkdir -p "$TMP/nao-citado/docs/tasks"
echo "# Task 0001" > "$TMP/nao-citado/docs/tasks/0001-antiga.md"
echo "sem referencia nenhuma" > "$TMP/nao-citado/plan.md"
git -C "$TMP/nao-citado" add -A && git -C "$TMP/nao-citado" commit -qm nc
if (cd "$TMP/nao-citado" && bash "$SCRIPT" main --exigir-registro >/dev/null 2>&1); then
  echo "  ✗ registro existente mas NÃO citado deveria reprovar"
  falhas=$((falhas + 1))
else
  echo "  ✓ registro existente mas não citado reprova"
fi

echo
if [ "$falhas" -gt 0 ]; then
  echo "REPROVADO — $falhas caso(s) falharam."
  exit 1
fi
echo "APROVADO — 13 casos."
