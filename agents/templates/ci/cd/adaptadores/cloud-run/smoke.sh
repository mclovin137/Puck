#!/usr/bin/env bash
# Adaptador de smoke (referência). /health só prova que o processo subiu: inclua ao menos uma rota autenticada
# que toque o banco, que é onde um deploy costuma falhar. Variável: SERVICE_URL. Argumento: SHA esperado.
set -euo pipefail
sha=${1:?uso: smoke.sh <sha-40>}
: "${SERVICE_URL:?}"
for _ in $(seq 1 10); do
  curl -fsS "${SERVICE_URL}/health" >/dev/null && break
  sleep 3
done
curl -fsS "${SERVICE_URL}/health" >/dev/null
echo "smoke básico OK para ${sha}; acrescente a verificação de uma rota que use o banco antes de adotar"
