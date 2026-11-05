#!/usr/bin/env bash
# Adaptador Cloud Run (referência) para scripts/cd/construir.sh: build e push da imagem do SHA, ANTES de migrar.
# Se isto falhar, nada mudou em produção (nem schema). Variáveis: GCP_REGION, GCP_PROJECT_ID, SERVICO.
set -euo pipefail
sha=${1:?uso: construir.sh <sha-40>}
printf '%s' "$sha" | grep -Eq '^[0-9a-f]{40}$' || { echo "SHA inválido" >&2; exit 1; }
: "${GCP_REGION:?}" "${GCP_PROJECT_ID:?}" "${SERVICO:?}"
imagem="${GCP_REGION}-docker.pkg.dev/${GCP_PROJECT_ID}/${SERVICO}/app:${sha}"
gcloud auth configure-docker "${GCP_REGION}-docker.pkg.dev" --quiet
docker build -t "$imagem" .
docker push "$imagem"
