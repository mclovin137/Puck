# CD (opcional): publicar, migrar, smoke e rollback

Nasce da pipeline da Freya (cloud-run) e foi generalizada. **Não vem ligada por padrão**: `aplicar-template-projeto.py <projeto> --com-cd` copia `cd-production.yml`, `rollback.yml` e os stubs `scripts/cd/*.sh`, que falham até serem adaptados.

## Fluxo
Tag `vX.Y.Z` (criada pelo dono, depois de `fechar-versao`) → `verificar-origem` (SHA de 40 caracteres, commit de `main`, scripts existem) → `quality` (reusa `ci.yml` por `workflow_call`, no mesmo SHA) → `migrar` → `publicar` → `smoke`. Cada etapa depende da anterior; falha, cancelamento ou job ignorado não equivalem a sucesso. `rollback.yml` é só manual, só em `main`, sem rebuild.

## Contrato do projeto
- `scripts/cd/publicar.sh <sha>`, `migrar.sh <sha>`, `smoke.sh <sha>`, `rollback.sh [revisão]`: executáveis, idempotentes, sem interação. Sem adaptar, falham.
- Variáveis do repositório: `GCP_WIF_PROVIDER`, `GCP_SA_EMAIL`, `GCP_REGION`, `GCP_PROJECT_ID`, `CD_SERVICO`, `CD_SERVICE_URL`. Sem segredos longos: autenticação por OIDC/WIF.
- Migração: expand-contract e guard anti-destrutivo (ver `../extras/` e o playbook SRE). Aplicar antes do código novo.
- Outra plataforma: troque as etapas de autenticação dos jobs `migrar`, `publicar` e `rollback`; o restante é igual. Referência de scripts em `adaptadores/cloud-run/`.

## Segurança
- Actions por SHA, `permissions` mínimas por job, `persist-credentials: false`, entradas do usuário só por `env` (a versão original do rollback interpolava `inputs` no shell).
- `environment: production` só protege de verdade com revisores obrigatórios. **Em repositório privado no plano gratuito esse recurso e a proteção de branch não existem**: o controle compensatório é disparar só por tag criada pelo dono, `verificar-origem` e as permissões do provider WIF (restringir `assertion.ref` a `main`/tags). Declare isso no `docs/rules.md` do projeto.
- Mudança nestes arquivos é crítica: rodada do Neo, e do Jarvis na parte operacional.
