# CD (opcional): publicar, migrar, smoke e rollback

Nasce da pipeline da Freya (cloud-run) e foi generalizada. **Não vem ligada por padrão**: `aplicar-template-projeto.py <projeto> --com-cd` copia `cd-production.yml`, `rollback.yml` e os stubs `scripts/cd/*.sh`, que falham até serem adaptados.

## Fluxo
Tag `vX.Y.Z` (criada pelo dono, depois de `fechar-versao`) → `verificar-origem` (SHA de 40 caracteres, commit de `main`, tag mais recente, scripts existem) → `quality` (reusa `ci.yml` por `workflow_call`, no mesmo SHA; inclua e2e no `test-review.sh` se existir) → `construir` (build e push, antes de migrar: falha aqui não toca produção) → `migrar` → `publicar` → `smoke`. Falha depois de `migrar` abre issue (`notificar-falha`). Cada etapa depende da anterior; falha, cancelamento ou job ignorado não equivalem a sucesso. `rollback.yml` é só manual, só em `main`, sem rebuild, e divide o grupo de concorrência do CD.

**Recuperação:** rollback de código **não reverte schema**. Se `migrar` passou e `publicar` falhou, corrija e rode de novo (por isso `migrar.sh` precisa ser idempotente) ou faça rollback; o schema novo tem de servir à revisão antiga (expand-contract). A revisão anterior fica no resumo do job `publicar`. Runs pendentes intermediários da mesma fila são descartados pelo GitHub (`cancel-in-progress: false` só protege o que está rodando).

## Contrato do projeto
- `scripts/cd/construir.sh <sha>`, `publicar.sh <sha>`, `migrar.sh <sha>`, `smoke.sh <sha>` (deve conferir que a versão no ar é o SHA), `rollback.sh [revisão]`: executáveis, idempotentes, sem interação. Sem adaptar, falham.
- Variáveis do repositório: `GCP_WIF_PROVIDER`, `GCP_SA_EMAIL`, `GCP_REGION`, `GCP_PROJECT_ID`, `CD_SERVICO`, `CD_SERVICE_URL`. Sem segredos longos: autenticação por OIDC/WIF.
- Migração: expand-contract e guard anti-destrutivo (ver `../extras/` e, via `consultar-base`, `Engenharia/Guias/Entrega e continuidade operacional.md`, seção “Migração e reversão”). Aplicar antes do código novo.
- Outra plataforma: troque as etapas de autenticação dos jobs `migrar`, `publicar` e `rollback`; o restante é igual. Referência de scripts em `adaptadores/cloud-run/`.

## Segurança
- **Limite do `verificar-origem` (achado M1 do Neo):** no push de tag o GitHub roda o workflow do commit da tag. Quem tem escrita pode criar um commit fora de `main` com um `cd-production.yml` sem as verificações e empurrar uma tag. Controle real, em ordem de força: (1) ruleset de tags `v*` restrito ao dono (não existe em repositório privado no plano gratuito); (2) provider WIF condicionado a `refs/heads/main` e CD disparado a partir de `main`; (3) aceitar o risco formalmente no `docs/rules.md` do projeto. **Sem um destes, não adote o CD em produção.**
- Imagem: ative tags imutáveis no registro e, quando possível, publique pelo digest devolvido no push (o `app:<sha>` é mutável).
- Actions por SHA, `permissions` mínimas por job, `persist-credentials: false`, entradas do usuário só por `env` (a versão original do rollback interpolava `inputs` no shell).
- `environment: production` só protege de verdade com revisores obrigatórios. **Em repositório privado no plano gratuito esse recurso e a proteção de branch não existem**: o controle compensatório é disparar só por tag criada pelo dono, `verificar-origem` e as permissões do provider WIF (restringir `assertion.ref` a `main`/tags). Declare isso no `docs/rules.md` do projeto.
- Mudança nestes arquivos é crítica: rodada do Neo, e do Jarvis na parte operacional.
