#!/usr/bin/env bash
# Adaptador de smoke (referência). Falha se a versão no ar não for o SHA publicado: o app deve expor APP_VERSION
# (ex.: no JSON de /health). Acrescente ao menos uma rota que toque o banco: é onde um deploy costuma falhar.
# Variável: SERVICE_URL. Argumento: SHA esperado.
set -euo pipefail
sha=${1:?uso: smoke.sh <sha-40>}
: "${SERVICE_URL:?}"
for _ in $(seq 1 10); do
  corpo=$(curl -fsS "${SERVICE_URL}/health" 2>/dev/null || true)
  printf '%s' "$corpo" | grep -q "$sha" && { echo "versão ${sha} no ar"; exit 0; }
  sleep 3
done
echo "/health não informou a versão ${sha}: revisão errada no ar ou APP_VERSION não exposta" >&2
exit 1
