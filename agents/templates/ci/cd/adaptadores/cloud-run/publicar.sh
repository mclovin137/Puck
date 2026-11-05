#!/usr/bin/env bash
# Adaptador Cloud Run (referência) para scripts/cd/publicar.sh: só o deploy da imagem já enviada por construir.sh.
# Variáveis: GCP_REGION, GCP_PROJECT_ID, SERVICO. Recebe só o SHA imutável.
set -euo pipefail
sha=${1:?uso: publicar.sh <sha-40>}
printf '%s' "$sha" | grep -Eq '^[0-9a-f]{40}$' || { echo "SHA inválido" >&2; exit 1; }
: "${GCP_REGION:?}" "${GCP_PROJECT_ID:?}" "${SERVICO:?}"
imagem="${GCP_REGION}-docker.pkg.dev/${GCP_PROJECT_ID}/${SERVICO}/app:${sha}"
anterior=$(gcloud run services describe "$SERVICO" --region "$GCP_REGION" --format='value(status.traffic[0].revisionName)' 2>/dev/null || true)
echo "Revisão ativa antes do deploy (alvo do rollback): ${anterior:-nenhuma}"
if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
  printf '## Revisão anterior (alvo do rollback)\n`%s`\n' "${anterior:-nenhuma}" >> "$GITHUB_STEP_SUMMARY"
fi
# Identidade de runtime explícita e mínima (a padrão do Compute costuma ter papéis amplos).
# --update-env-vars preserva variáveis existentes; --set-env-vars apagaria as demais.
gcloud run deploy "$SERVICO" --image "$imagem" --region "$GCP_REGION" \
  --service-account "${SERVICO}-runtime@${GCP_PROJECT_ID}.iam.gserviceaccount.com" \
  --update-env-vars "APP_VERSION=${sha}"
# Depois de um rollback o tráfego fica fixado numa revisão; sem isto a revisão nova nasce com 0%.
# Confirme esse comportamento na sua versão do gcloud/Cloud Run antes de adotar.
gcloud run services update-traffic "$SERVICO" --region "$GCP_REGION" --to-latest
