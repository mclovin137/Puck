#!/usr/bin/env bash
# Adaptador Cloud Run (referência) para scripts/cd/rollback.sh. Move 100% do tráfego para uma revisão já existente.
# Argumento: revisão alvo; vazio = a imediatamente anterior à ativa. Variáveis: GCP_REGION, SERVICO, SERVICE_URL.
set -euo pipefail
alvo=${1:-}
: "${GCP_REGION:?}" "${SERVICO:?}" "${SERVICE_URL:?}"
if [ -z "$alvo" ]; then
  ativa=$(gcloud run services describe "$SERVICO" --region "$GCP_REGION" --format='value(status.traffic[0].revisionName)')
  mapfile -t revs < <(gcloud run revisions list --service "$SERVICO" --region "$GCP_REGION" --sort-by='~metadata.creationTimestamp' --format='value(metadata.name)')
  for r in "${revs[@]}"; do [ "$r" != "$ativa" ] && { alvo=$r; break; }; done
  [ -n "$alvo" ] || { echo "sem revisão diferente da ativa; informe a revisão" >&2; exit 1; }
  echo "ativa: ${ativa}; alvo: ${alvo} (confira no console antes de confiar na mais nova diferente da ativa)"
fi
gcloud run services update-traffic "$SERVICO" --region "$GCP_REGION" --to-revisions "${alvo}=100"
for _ in $(seq 1 10); do
  curl -fsS "${SERVICE_URL}/health" >/dev/null && { echo "produção respondendo após rollback para ${alvo}"; exit 0; }
  sleep 3
done
echo "rollback aplicado, mas /health não respondeu em 30s" >&2
exit 1
