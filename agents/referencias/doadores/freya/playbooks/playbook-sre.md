# Playbook SRE — pipeline de deploy contínuo para produção

> **Como usar**: referência do agente `sre-devops` e de quem for operar/depurar a pipeline de
> deploy. Descreve o pipeline implementado em `.github/workflows/{backend-ci,cd-production,rollback}.yml`
> — o que cada etapa verifica, por que ela bloqueia o deploy, como ler uma falha e como reverter
> um deploy ruim já em produção. Escrito 2026-07-15 como decisão de infra pontual (fast-path,
> roles.md invariante 5 — registrado aqui e em `plan.md`/`state.md`, sem task/PRD formal dado o
> modo "trabalho direto na main" do MVP).

| # | Seção | Consultar quando… |
|---|-------|--------------------|
| 1 | [Definição da pipeline](#1-definição-da-pipeline) | entender gatilho, etapas e ordem de execução |
| 2 | [Verificações de qualidade (o gate rigoroso)](#2-verificações-de-qualidade-o-gate-rigoroso) | saber exatamente o que bloqueia um deploy |
| 3 | [Testes E2E (Playwright)](#3-testes-e2e-playwright) | entender o que a suíte cobre hoje e como estender |
| 4 | [Logging e alertas em caso de falha](#4-logging-e-alertas-em-caso-de-falha) | uma etapa falhou e é preciso descobrir por quê / quem é avisado |
| 5 | [Plano de rollback](#5-plano-de-rollback) | um deploy já em produção precisa ser revertido |
| 6 | [Limitações conhecidas / próximos passos](#6-limitações-conhecidas--próximos-passos) | avaliar o que fica pra depois do MVP |

---

## 1. Definição da pipeline

**Gatilho**: `push` na branch `main` tocando `backend/**`, `e2e/**` ou os próprios arquivos de
workflow — ou seja, todo merge/push direto na main que muda o backend ou a suíte E2E. Também
aceita `workflow_dispatch` (re-run manual pela aba Actions).

**Arquivo**: `.github/workflows/cd-production.yml`. Um único workflow, **cinco** jobs encadeados por
`needs:` — o encadeamento **é** o mecanismo de bloqueio: o GitHub Actions só inicia um job quando
todos os jobs em `needs` terminaram com sucesso. Se um job falha, os jobs seguintes ficam com
status `skipped`, nunca rodam, e o deploy real nunca é disparado.

```
push main (backend/** | e2e/**)
        │
        ▼
┌───────────────┐   ┌──────────────┐   ┌────────────────┐   ┌─────────────────┐   ┌────────────────────┐
│ 1. quality     │──▶│ 2. e2e        │──▶│ 3. migrate      │──▶│ 4. deploy        │──▶│ 5. smoke-pos-deploy │
│ (backend-ci)   │ok │ (Playwright)  │ok │ (schema no Neon)│ok │ (Cloud Run)      │ok │ (curl /health prod) │
└───────┬────────┘   └──────┬────────┘   └────────┬───────┘   └────────┬─────────┘   └──────────┬──────────┘
        │ falha              │ falha               │ falha              │ falha                  │ falha
        ▼                      ▼                       ▼                          ▼
                    5. notify-failure (sempre que qualquer etapa acima falha)
                       → abre issue no GitHub com a etapa, o commit e o link do run
```

1. **`quality`** — chama `.github/workflows/backend-ci.yml` como *reusable workflow*
   (`uses: ./.github/workflows/backend-ci.yml`). É o mesmo CI que já roda em PR/push, reaproveitado
   como gate — sem duplicar a definição dos checks (§2).
2. **`e2e`** — builda a mesma imagem Docker que vai pro Cloud Run, sobe um container local no
   runner, roda a suíte Playwright contra ele (§3).
3. **`deploy`** — autentica via Workload Identity Federation (zero chave estática, decisão
   original do E01), builda e publica a imagem no Artifact Registry, faz o deploy no Cloud Run.
   Antes de deployar, registra qual revisão está ativa **agora** (referência para rollback, §5).
4. **`smoke-pos-deploy`** — confirma que a produção real está respondendo `GET /health` depois do
   deploy. Isso roda **depois** do tráfego já ter migrado — ver a ressalva em §5 sobre por que
   isso não é a mesma coisa que "testado antes de ir ao ar".
5. **`notify-failure`** — roda sempre (`if: always()`), mas só age se alguma das quatro etapas
   acima falhou (§4).

## 2. Verificações de qualidade (o gate rigoroso)

Tudo isto já existe em `backend-ci.yml` (job `quality`) e agora **bloqueia o deploy**, não só o
merge — antes, `deploy.yml` disparava em paralelo ao CI, sem esperar ele passar (a lacuna que
motivou esta pipeline). Composição do gate (roles.md §6.4.2):

| Check | Ferramenta | O que pega |
|---|---|---|
| Build | `go build ./...` | código que nem compila |
| Vet | `go vet ./...` | erros estáticos comuns (format strings, locks copiados, etc.) |
| Testes + race detector | `go test -race ./...` | regressão funcional + data races |
| **Todo pacote de domínio tem teste** | `go list ./internal/...` + presença de `*_test.go` | pacote de domínio sem **nenhum** teste. **Substituiu o piso percentual em 2026-08-01** (decisão do PO): número mágico é satisfeito testando o que é fácil — DTO, getter, mapeamento — enquanto a regra difícil fica descoberta e a métrica segue verde; e cai quando você apaga código trivial testado. A cobertura continua **medida e impressa**, como sinal de leitura humana, mas não decide mais nada. Exceções: `*/api/dto` e `platform/testdb`, que não carregam comportamento a provar |
| CVEs de dependências Go | `govulncheck` | vulnerabilidade **alcançável** pelo código (não só presente no grafo de deps) |
| Lint | `golangci-lint` | estilo, bugs comuns, código morto |
| Secrets no diff/histórico | `gitleaks` | chave/token commitado — já é a segunda barreira (a primeira é o hook pré-push local) |
| Docker smoke test | build + run + `curl /health` | imagem que não builda ou não sobe |

Todos rodam em paralelo dentro do job `quality` (jobs independentes do `backend-ci.yml`); o job só
é considerado bem-sucedido se **todos** passarem.

## 3. Testes E2E (Playwright)

> **Reconciliação com `docs/qa/0007-matriz-cobertura-e2e-motor-busca.md`**: aquele documento (QA +
> SRE, mesmo dia) recomendou **não** criar ainda o workflow de E2E do **motor de busca**
> (`/diagnosticos/busca`, `/sinais`, `/doencas/{id}`) — endpoint que só nasce na task 0007 — porque
> testar contrato inexistente falha por design. Essa recomendação continua de pé e **não foi
> violada aqui**: a suíte descrita nesta seção testa só o contrato que já existe hoje (`/health` +
> gate `X-App-Key`), como gate genérico de "não deployar um build quebrado" — não antecipa nenhum
> cenário da matriz de 13 casos do motor de busca. Quando a task 0007 abrir PRD, os specs do motor
> (`busca-ranking.spec.ts`, `busca-sinonimo.spec.ts`, etc., ADR-0006) entram como novos arquivos
> dentro deste mesmo `e2e/tests/` — **não** como o segundo projeto Playwright separado
> (`backend/tests/e2e-api/`) esboçado naquele documento: manter um único projeto/config evita
> duplicar toolchain Node no CI. A infra de Postgres efêmero (§7.2 daquele documento) e o
> `workflow_call` dedicado por path (§7.1) continuam válidos e devem ser incorporados nesse momento.

**Stack do projeto**: Flutter (mobile) + API Go — não existe frontend web. Por isso a suíte usa o
modo **API/request** do Playwright (`request` fixture, sem browser — não precisa de
`playwright install`, roda mais rápido no CI). Vive em `e2e/`, é chamada como um job próprio
porque testa a **imagem real** (a mesma que vai pro Cloud Run), não o processo Go direto — cobre
também problemas de empacotamento (Dockerfile, variáveis de ambiente, distroless).

**Como roda no CI** (job `e2e` de `cd-production.yml`):
1. `docker build` da imagem de `backend/` (mesma usada no deploy).
2. Sobe o container com uma `APP_KEY` efêmera gerada por run (`e2e-${{ github.run_id }}-${{ github.run_attempt }}`) — nunca a chave real de produção.
3. Aguarda `/health` responder (até 10s).
4. `npm ci` + `npx playwright test` em `e2e/`, contra `http://localhost:8080`.
5. Publica o relatório (`playwright-report/` HTML + `playwright-results.xml` JUnit) como artifact do run, **mesmo se falhar** — é o material de investigação.

**O que a suíte cobre hoje** (`e2e/tests/`):
- `health.spec.ts` — `GET /health` responde 200, `{status: "ok"}`, sem exigir `X-App-Key`.
- `appkey-gate.spec.ts` — o middleware `appkey` (`backend/internal/platform/appkey`) rejeita com
  401 requisição sem a chave e com chave errada em qualquer rota fora de `/health`; aceita
  (não-401) com a chave certa.

**Limitação atual, por design**: a API só expõe `/health` — a primeira rota de negócio
(`POST /diagnosticos/busca`, `GET /sinais`) nasce na task 0007 (`docs/roadmap.md`). Quando essa
rota existir, adicionar `e2e/tests/diagnosticos.spec.ts` cobrindo pelo menos: busca com sinais
válidos retorna doenças ranqueadas; busca sem sinais retorna 400; **as exigências de minimização
de dados já registradas em `playbook-security.md §19.1`** (POST com body, nunca sinais em query
string) — o teste E2E é o lugar certo para travar isso por regressão, não só revisão de código.

## 4. Logging e alertas em caso de falha

**Onde o log vive**: nativamente no GitHub Actions — cada job/step tem log completo, retido pelo
padrão do plano do repositório. Nada é enviado a um serviço externo (consistente com o custo zero
do ADR-0003 — nenhum serviço pago de log/alerta foi introduzido).

**Como a pipeline deixa a causa óbvia**:
- **Falha bloqueia no ponto exato**: como as etapas são jobs encadeados (não um script monolítico),
  o próprio nome do job que ficou vermelho na aba Actions já diz a etapa (`1. Quality gate`,
  `2. Testes E2E`, `3. Deploy Cloud Run`, `4. Smoke test pós-deploy`).
- **Cada etapa registra o motivo específico**, não só "falhou":
  - `quality`: o sub-job específico (build/vet/test/cobertura/govulncheck/lint/secrets/docker) e o
    output da ferramenta (ex.: `cobertura total: 54%` quando fica abaixo do piso).
  - `e2e`: se o container não sobe, `docker logs freya-api-e2e` é impresso antes de falhar; se um
    teste falha, o relatório Playwright (artifact) tem request/response, stack trace e trace de
    execução.
  - `deploy`: erro do `gcloud`/`docker push` aparece direto (autenticação, quota, imagem inválida).
  - `smoke-pos-deploy`: erro explícito via `::error::` incluindo a **revisão anterior** para
    rollback imediato (§5).
- **`$GITHUB_STEP_SUMMARY`**: passos-chave (URL do serviço, revisão anterior ao deploy, resultado
  do rollback) escrevem um resumo em Markdown visível direto na tela do run, sem precisar abrir
  logs.

**Quem é notificado / onde fica registrado**: o job `notify-failure` roda sempre que `quality`,
`e2e`, `migrate`, `deploy` ou `smoke-pos-deploy` falha e **abre uma issue no GitHub** (`actions/github-script`,
usa o `GITHUB_TOKEN` padrão — zero configuração, zero custo) com:
- título indicando a etapa que falhou e o commit (`Pipeline de deploy falhou na etapa "X" — abc1234`);
- link direto pro run;
- aviso extra se o `deploy` já tinha rodado com sucesso antes de uma etapa posterior falhar
  (`smoke-pos-deploy`) — sinalizando que produção pode estar servindo uma versão ruim e apontando
  pro workflow `rollback`.

Isso substitui e-mail/Slack/PagerDuty: time de um único desenvolvedor, MVP de custo zero — a issue
é o canal de notificação e também o registro histórico (fica pesquisável, diferente de um e-mail).
Se o time crescer, o próximo passo natural é um step de webhook pro canal de chat do time (ver §6).

## 5. Plano de rollback

**Por que não é automático**: a etapa `smoke-pos-deploy` só roda **depois** que o Cloud Run já
migrou 100% do tráfego pra revisão nova (o `deploy-cloudrun` action não suporta canário/blue-green
nativamente sem trabalho extra de infra, fora de escopo do MVP — ver §6). Ou seja: se o
`smoke-pos-deploy` falha, a versão ruim **já está servindo usuários**. Reverter automaticamente
nesse ponto é uma ação de infraestrutura de alto impacto — decisão que fica com uma pessoa
apertando o botão, não com a pipeline.

> ⚠️ **Dispare o rollback a partir da `main`.** Desde a task 0065 o provider WIF exige
> `assertion.ref == 'refs/heads/main'`. Escolher outra branch no seletor do `workflow_dispatch` faz
> o job falhar na **troca de token**, antes de qualquer passo, com erro do STS do Google — e não com
> uma mensagem sobre rollback. A UI já vem com `main` selecionada; o cuidado é não trocar. Para
> afrouxar a condição numa emergência, o comando está em
> [`docs/prd/0065-menor-privilegio-infra-gcp.md`](prd/0065-menor-privilegio-infra-gcp.md).

**Como reverter — `.github/workflows/rollback.yml`** (`workflow_dispatch`, aba Actions → `rollback`
→ Run workflow):
1. Input opcional `revision` — nome da revisão do Cloud Run para a qual voltar. Em branco, o
   workflow detecta sozinho a revisão imediatamente anterior à ativa (`gcloud run revisions list
   --sort-by="~metadata.creationTimestamp"`, pega a segunda mais recente).
2. Input obrigatório `motivo` — texto livre, fica registrado no step summary do run (rastreabilidade
   de por que o rollback aconteceu).
3. O workflow move **100% do tráfego** pra revisão alvo via
   `gcloud run services update-traffic freya-api --to-revisions=REVISÃO=100` — **não** rebuilda
   nem republica imagem, a revisão antiga já existe no Cloud Run. Reversão é questão de segundos,
   não de rodar a pipeline inteira de novo.
4. Valida `/health` pós-rollback (até 30s) e falha alto (`::error::`) se a revisão alvo também não
   responder — sinal de que o problema não é só a versão do código (config/secret/infra).

**Fallback manual** (se a aba Actions estiver inacessível ou o workflow falhar): mesmo comando via
`gcloud` local, com a Service Account de deploy autenticada:
```
gcloud run services update-traffic freya-api --region <GCP_REGION> --to-revisions=<REVISAO>=100
```
Listar revisões disponíveis: `gcloud run revisions list --service freya-api --region <GCP_REGION>`.

**O que o rollback não cobre**: mudanças de schema de banco (migrations) não são revertidas
automaticamente — nenhuma migration foi ainda aplicada em produção (task 0006 é quem leva o schema
ao Postgres de produção). Quando isso existir, toda migration segue a regra de reversibilidade de
`roles.md §6.10`/skill `criar-migration`: rollback de código sem rollback de schema compatível é um
plano de rollback incompleto — revisar isso explicitamente na task 0006.

## 5.1. Migrations em produção (estágio 3 — task 0016)

> Antes da task 0016 **nada aplicava migrations em produção** — nem a pipeline, nem a API no
> boot. A falha era silenciosa no deploy e barulhenta em produção: na task 0015 o
> `cd-production` ficou verde e `GET /racas` passou a servir **500**, porque a tabela `raca` não
> existia no Neon. Este estágio existe por causa disso.

**O que faz**: autentica por WIF, lê `freya-database-url` do Secret Manager (mascarando a string
imediatamente), consulta a versão atual do schema, roda o guard anti-destrutivo sobre as
migrations **pendentes** e aplica `cmd/migrate up`. Registra a versão antes e depois — o log do
job é a trilha de auditoria do que mudou no banco de produção.

**Por que antes do deploy**: se rodasse depois, o código novo subiria contra um schema velho e
quebraria enquanto a migration não terminasse — exatamente o 500 da 0015. Rodando antes, o
schema já está pronto quando a revisão nova entra.

### A regra que decorre disso: expand-contract (obrigatória)

Entre o `migrate` e o `deploy` existe uma janela em que a **revisão antiga** serve tráfego contra
o **schema novo**. Logo:

| Operação | Seguro? | Observação |
|---|---|---|
| `CREATE TABLE`, `ADD COLUMN` (nulável ou com default) | ✅ | O código antigo ignora o que não conhece |
| `CREATE INDEX`, `CREATE VIEW` | ✅ | — |
| `DROP COLUMN`, `DROP TABLE`, `RENAME` | ❌ | O código antigo ainda referencia. Exige **duas tasks**: expand (adiciona o novo, mantém o velho) e, depois que o código parar de usar, contract (remove) |
| `ALTER COLUMN ... TYPE` | ⚠️ | Só se o tipo for compatível de leitura para o código antigo |

**O guard barra o que é destrutivo, mas não sabe se sua migration é compatível com o código
antigo.** Isso é responsabilidade de quem escreve a migration — o guard é rede, não paraquedas.

### Guard anti-destrutivo

`.github/scripts/guard-migrations-destrutivas.sh` falha se alguma migration pendente contiver
`DROP TABLE/COLUMN/SCHEMA/DATABASE/VIEW/CONSTRAINT`, `TRUNCATE`, `DELETE FROM` ou
`ALTER COLUMN ... TYPE`. Ignora comentários SQL e arquivos `.down.sql`.

O SQL é **normalizado antes da busca** — comentários removidos e todo espaço em branco colapsado,
inclusive quebras de linha. Isso não é cosmético: numa primeira versão do guard, um
`DROP` seguido de `TABLE` na linha de baixo **passava batido**, porque o `grep` casa linha a
linha. Foi encontrado atacando o próprio guard antes do merge, e virou teste de regressão.

`DROP NOT NULL` e `DROP DEFAULT` **não** são barrados de propósito: afrouxam uma restrição, não
apagam dado. Guard que grita à toa é guard que as pessoas aprendem a ignorar.

**Não há bypass por variável de ambiente.** Migration destrutiva legítima exige: justificativa no
PRD da task, verificação de expand-contract e aplicação deliberada com autorização explícita.

### Recuperação de `dirty`

Se o `golang-migrate` falhar no meio, ele marca `dirty=true` e **trava todas as execuções
seguintes** — inclusive `cmd/migrate version`, que aborta. É o comportamento desejado: schema em
estado incerto não recebe deploy automático.

Para sair disso:

1. **Descobrir o que sobrou pela metade** — conectar ao banco e inspecionar o estado real do
   schema na versão apontada por `SELECT * FROM schema_migrations`.
2. **Completar ou desfazer à mão** o que a migration deixou incompleto.
3. **Limpar a flag**: `UPDATE schema_migrations SET dirty = false;` — só depois de o schema
   estar comprovadamente consistente com a versão registrada.
4. Rodar a pipeline de novo.

Nunca limpe a flag antes de conferir o schema: `dirty=false` com schema inconsistente é pior do
que a esteira travada.

### Fronteira com o rollback

O `rollback.yml` reverte **tráfego**, nunca **schema** (§5). Reverter a revisão do Cloud Run não
desfaz uma migration aplicada — e é por isso que expand-contract importa: com migration aditiva,
a revisão antiga volta a funcionar sozinha. Reverter schema é passo manual e deliberado; o
`cmd/migrate` sequer aceita `down`.

## 5.2. Identidade e privilégio na infraestrutura (task 0065 — achados F-02, F-04, F-07)

Desenho vigente desde 2026-07-31. **Três** service accounts, cada uma com o mínimo:

| Identidade | Quem é | Papéis no PROJETO | Acesso por recurso |
|---|---|---|---|
| `freya-runtime@` | o container em produção (Cloud Run) | **nenhum** | `secretmanager.secretAccessor` nos 2 segredos |
| `freya-deploy@` | o CI, via WIF (sem chave estática) | `run.admin`, `artifactregistry.writer` | `iam.serviceAccountUser` **apenas** sobre `freya-runtime@`; `secretAccessor` nos 2 segredos |
| `…-compute@developer` | SA padrão do Compute | **nenhum** — `roles/editor` removido | — |

**Por que cada peça existe:**

- **A `freya-runtime` sem papel nenhum (F-02).** Antes, o Cloud Run rodava com a SA padrão do
  Compute, que tinha `roles/editor` no projeto inteiro. Qualquer execução de código dentro do
  container alcançava o metadata server e virava controle do projeto: ler os dois segredos, escrever
  no Artifact Registry (comprometimento de cadeia de suprimentos), destruir o serviço.
- **`serviceAccountUser` por recurso, não por projeto (F-04).** No nível do projeto, esse papel
  deixava a `freya-deploy` personificar **qualquer** service account — inclusive a que tinha Editor.
- **Condição de `ref` no provider WIF (F-07).** Condicionar só por `repository` permitia que qualquer
  branch trocasse um token OIDC pela identidade de deploy. A condição vigente é
  `assertion.repository == 'mclovin137/Freya' && assertion.ref == 'refs/heads/main'`.

**Duas armadilhas que decorrem disso:**

1. **Deploy sem `--service-account` volta para a SA do Compute.** Por isso `cd-production.yml` fixa
   `--service-account=freya-runtime@…` explicitamente. Não remova.
2. **`workflow_dispatch` só autentica a partir da `main`** — vale para `cd-production` e para
   `rollback` (ver o aviso em §5).

**Como verificar o estado real** (evidência, não confiança):

```bash
gcloud projects get-iam-policy freya-api-prod --flatten="bindings[].members" \
  --format="table(bindings.members,bindings.role)" \
  --filter="bindings.members:(freya-deploy freya-runtime compute)"
gcloud run services describe freya-api --region southamerica-east1 \
  --format="value(spec.template.spec.serviceAccountName)"
gcloud iam workload-identity-pools providers describe freya-repo \
  --location=global --workload-identity-pool=github --format="value(attributeCondition)"
```

## 5.3. Detecção de abuso (task 0070 — achado F-14)

Antes de 2026-07-31 o Freya não tinha **nenhuma** capacidade de detecção. A resposta honesta a "um
ataque seria percebido?" era não — nem durante, nem depois; a primeira evidência seria a fatura.

**Correção de premissa:** o relatório dizia que "401 não é logado". Medido, era pior e mais sutil —
o 401 **era** logado pelo `LoggingMiddleware`, mas com `path` **vazio**, porque o `appkey` bloqueia
antes do mux rotear e `r.Pattern` só é preenchido no roteamento. Havia log sem valor de detecção.

**O que existe agora:**

| Peça | Onde | Observação |
|---|---|---|
| Evento `auth_falhou` (WARN) | `platform/appkey/middleware.go` | ponto único; campos por allowlist |
| Métrica `freya_auth_falhou` | Cloud Logging | criada por `deploy/setup-monitoring.sh metrica` |
| Canal de e-mail | Cloud Monitoring | **exige verificação** pelo destinatário |
| Política de alerta | — | **fase 2**, ainda não criada (ver abaixo) |

**Campos do evento (allowlist fechada):** `correlation_id`, `motivo`, `method`, `rota_base`,
`client_ip`, `status`.

- `motivo` é enumerado: `app_key_ausente` × `app_key_invalida`. Os dois pedem reações diferentes —
  o primeiro é cliente desconfigurado ou varredura genérica; o segundo é adivinhação, ou um cliente
  com chave antiga depois de uma rotação.
- `rota_base` é **só o primeiro segmento** (`/doencas`, não `/doencas/sarna-sarcoptica`): responde
  "o que estão martelando?" sem levar slug clínico nem UUID de tentativa para dentro do log.
- `client_ip` vem do primeiro `X-Forwarded-For` — atrás do Cloud Run o `RemoteAddr` é o proxy do
  Google, o que tornaria o campo inútil.
- **O valor de `X-App-Key` NUNCA entra no log** — nem parcial, nem hash, nem comprimento. Há teste
  dedicado provando isso, com chave tentada quase idêntica à real.

**Limiar em duas fases.** Tráfego legítimo produz **zero** `auth_falhou` (o app carrega chave
válida), mas o baseline de varredura automatizada contra uma URL pública do Cloud Run é desconhecido.
Chutar um número produz fadiga de alerta ou silêncio. Por isso: semana 1 mede, semana 2 liga o
alerta com o valor real.

```bash
# medir o baseline depois de ~1 semana
gcloud logging read 'jsonPayload.msg="auth_falhou"' --project=freya-api-prod \
  --freshness=7d --format='value(jsonPayload.motivo)' | sort | uniq -c

# ligar o alerta com o limiar calibrado
ALERT_EMAIL=... ./deploy/setup-monitoring.sh alerta <LIMIAR> <EMAIL>
```

> **A métrica só conta a partir do deploy.** O evento `auth_falhou` nasce no código da task 0070 —
> enquanto a branch do E20 não for mergeada e deployada, a métrica existe e marca zero. Isso é
> esperado, não é sintoma de configuração errada.

> **Exceção prevista:** a rotação da `APP_KEY` (task 0066) gera **burst esperado** de `auth_falhou`
> se algum cliente ficar com a chave antiga. Silencie ou anote a janela — alerta disparando por
> manutenção planejada é o que ensina a ignorar alerta.

**Por que a REST e não `gcloud alpha`:** os componentes `alpha` e `beta` do gcloud não vêm
instalados por padrão (nem nesta máquina, nem nos runners do Actions). O script usa a API REST do
Monitoring com o token do gcloud base, para não morrer pedindo instalação interativa no meio de um
pipeline.

## 5.4. Auditoria semanal de dependências (task 0064)

`dependency-audit.yml` — segunda, 09:00 UTC (06:00 GMT-3) + `workflow_dispatch`.

Automatiza a **camada mecânica** do que roles.md §6.4.5 listava como verificação manual. A camada de
**julgamento** continua com o agente `security` (§6.6, §6.9), acionada **quando a issue aparecer** —
não toda semana.

| Verificação | Abre issue? |
|---|---|
| Guard `manifestos × lib.md` (nos dois sentidos) | sim |
| CVEs Go (`govulncheck`) | sim |
| CVEs npm (`--audit-level=high`) | sim |
| **Commit direto na `main`** — controle compensatório do F-11 | sim |
| Versões desatualizadas (Go) | **não** — só job summary |
| Digest das imagens base (F-17) | **não** — só lembrete |

**Silencioso quando limpo, e issue ÚNICA quando não.** Alerta que chega toda semana é alerta que
ninguém lê; uma issue por semana viraria fila morta. Versão trivialmente atrasada não é risco e por
isso não notifica.

**Dependabot** (`.github/dependabot.yml`) cobre os 4 ecossistemas — os 3 do código mais
`github-actions`, que são as dependências que rodam **com permissão de deploy**. O projeto pina
actions por SHA; é o Dependabot que impede esse pin de virar "congelado numa versão vulnerável".

**Pré-requisito operacional:** os labels `dependency-audit`, `dependencies`, `go`, `dart`, `npm` e
`github-actions` precisam existir no repositório — criados em 2026-08-01. Sem eles o passo de abrir
issue falha.

**Limitação conhecida:** o GitHub desabilita `schedule` em repositório sem commits por 60 dias. O
`workflow_dispatch` é o fallback.

## 5.5. Continuidade: RPO, RTO e drill de restauração (task 0071 — achado F-13)

### Números MEDIDOS (drill de 2026-08-01, não estimativa)

| Métrica | Valor | Como foi obtido |
|---|---|---|
| **RTO** | **19 s** | dump 19 s + restauração < 1 s, cronometrados |
| Tamanho do dump | 88 KB | `pg_dump` do Neon de produção |
| Integridade | 66 doenças, 39 sinais, 2 espécies, schema **v8** | contagem contra mínimo esperado |

Reproduzir: `DATABASE_URL='…' ./.github/scripts/restore-drill.sh`

O drill restaura num **Postgres efêmero local** com nome único por execução, é idempotente e tem
guarda que recusa alvo sem marcador de teste. Ele **nunca** escreve na origem.

### Fase `4b` — verificação de CONTEÚDO (endurecimento do E07, 2026-08-11)

Até o E07, o conteúdo clínico só mudava por `cmd/curar`, a partir do git: "66 doenças presentes"
implicava "as 66 doenças certas", e contar bastava. Com a escrita aberta pela API, peso, relevância
e texto mudam **sem que nenhuma linha apareça ou suma** — e é justamente o conteúdo que a edição
altera. Uma restauração que devolvesse a base com todos os pesos zerados passava nas quatro
contagens da fase 4 sem uma única reclamação.

O drill agora imprime, além das contagens:

| Verificação | O que pega |
|---|---|
| **digest** `md5` de `doenca_id\|sinal_id\|peso\|relevancia`, em ordem determinística | conteúdo que mudou sem mudar a contagem |
| peso/relevância **fora de 0–1** | dump vindo de banco sem o `CHECK`, ou adulterado |
| ficha **publicada sem nenhum sinal** | perda da `doenca_sinal` — fichas invisíveis na busca, sem erro |

O digest **não é comparado com valor fixo**: um golden set sobre a base real foi rejeitado no
refinamento do E07 porque reprovaria toda edição legítima, por construção. Ele é um número
reproduzível para o operador registrar — **dois drills sem edição no meio precisam dar o mesmo
hash**, e um hash que muda sem edição conhecida é o alarme. As duas guardas duras, essas sim, são
absolutas: nenhuma versão legítima da base tem peso fora da faixa ou ficha publicada sem sinal.

**Evidência de comando** (contra Postgres local, base plantada — nunca produção):

```
POSITIVO   base íntegra          digest 050ec801… nas duas leituras seguidas · guardas silenciosas
NEGATIVO A peso 0.90 → 0.95      digest d2507974…  ← MUDOU, com a contagem idêntica
NEGATIVO B ficha perde os sinais órfãs publicadas = 1  ← guarda 2 dispara
NEGATIVO C CHECK derrubado       fora da faixa = 1     ← guarda 1 dispara
```

*Veredito:* **APROVADO** — as três verificações são silenciosas na base íntegra e disparam em cada
defeito plantado. A fase 4b não tem teste automatizado por design, como o resto do drill: ele exige
Docker e banco real, e `restore-drill_test.sh` cobre os caminhos de RECUSA, que são os perigosos.

### RPO — reescrito em 2026-08-10 (E05 em produção, E07 abrindo a escrita)

> **A afirmação que existia aqui — "não existe hoje em produção um byte que não esteja em controle
> de versão" — deixou de ser verdadeira duas vezes**, e as duas estão registradas para que ninguém
> a cite de memória: o **E05** (2026-08-10) trouxe contas e PII, que nunca estiveram em git; o
> **E07** abre a edição clínica pelo app, e o primeiro `PATCH` faz o conteúdo do banco divergir das
> fichas versionadas.

Situação atual, por categoria de dado:

| Dado em produção | Está em git? | Como se recupera |
|---|---|---|
| Conteúdo clínico (doenças, sinais, pares) | **sim**, pelo export diário (task 0082) | reingestão do snapshot de fichas ou do `pg_dump` |
| Casos clínicos | sim, versionados em `curadoria/casos/` | `cmd/curar-casos` |
| **Contas, sessões (E05)** | **não** — é PII, e PII não vai para git | **só** PITR do Neon |
| **Tentativas e progressão** | **não** | **só** PITR do Neon |
| Trilha de auditoria (E07) | não | `pg_dump` diário cobre só as tabelas clínicas |

O RPO nominal é a janela de PITR do Neon, **verificada em 2026-10-06 por API** (claim → comando →
saída esperada → saída real → veredito):

| Claim | Comando | Esperado | Real | Veredito |
|---|---|---|---|---|
| PITR de 6 h | Neon `describe_project` (`shy-credit-63599632`) → `history_retention_seconds` | `21600` | **`21600`** | ✅ — **fecha o F-13** |
| Nenhuma cópia esquecida | Neon `list_branches` e `list_snapshots` | só `production`, 0 snapshots | **1 branch, `[]`** | ✅ |
| Retenção dos logs | `gcloud logging buckets describe _Default --location=global` | `30` | **`30`** | ✅ |

Para o conteúdo clínico, o export diário põe um teto de **24 h** independente do Neon — **quando o
workflow funciona**: o `export-clinico` falhou 55 de 55 execuções de 2026-08-12 a 2026-10-05 (task
0111) e só produziu o primeiro backup real em 2026-10-06. **Dois fatos operacionais novos:** (a) a
branch `production` do Neon **arquiva por inatividade** (estava `archived` desde 2026-08-27) — o
primeiro acesso desarquiva, com cold start longo; (b) restaurar o PITR **ressuscita contas já
excluídas** — ver o runbook do E21 (task 0116).

### Cadência e artefatos do export clínico (task 0082)

Workflow [`export-clinico.yml`](../.github/workflows/export-clinico.yml), diário às **07:00 UTC**
(04:00 GMT-3), com `workflow_dispatch` para rodar sob demanda.

| Artefato | Caminho | Papel |
|---|---|---|
| Fichas JSON | `curadoria/fichas/dermatologia/*.json` | **revisão** — o diff é o controle de calibragem do E07 |
| Dump das tabelas clínicas | `curadoria/snapshots/clinico-ultimo.sql` | **restauração** — cobre `validado`, ids e categorias, que a ficha não carrega |
| Carimbo do export | `curadoria/snapshots/export-meta.json` | **âncora da detecção** (ver abaixo) |

Destino: branch **`dados/export`**, nunca a `main` (decisão D9 do PRD do E07). O que chega à `main`
é um **PR**, aberto pelo workflow e mergeado por gente — commit automático na `main` colidiria com
roles.md §6.5 e poluiria o detector de commit direto da 0064.

**Por que dois artefatos e não um:** o diff de `pg_dump` é ruidoso demais para revisão de
calibragem; o export de fichas não carrega `validado` nem ids de catálogo. Um serve para ler, o
outro para restaurar.

### Sequência de recuperação em massa — TESTADA em 2026-08-10

Não é procedimento no papel: foi executada de ponta a ponta, com saída colada em `plan.md`. O
projeto já pagou o preço do F-09 por aceitar fechamento sem verificação.

1. **Parar a hemorragia** — kill switch, sem deploy de código:
   `gcloud run services update freya-api --update-env-vars EDICAO_HABILITADA=false`.
   Reverter enquanto o atacante ainda escreve não funciona; este passo vem primeiro.
2. **Identificar a janela** — `exportar-fichas --digest 24` diz quantos eventos, em quais fichas,
   em quais campos e com qual `origem`. `origem=admin` significa escrita que **não** passou pela API.
3. **Escolher o caminho:** pontual → reversão dirigida (`cmd/reverter`, task 0086); em massa →
   restaurar do snapshot do dia.
4. **Restaurar** — `cmd/curar --fichas <snapshot>` para o conteúdo clínico, ou o `pg_dump` quando
   `validado`/ids também precisarem voltar.
5. **Reconciliar** — `exportar-fichas --verificar <dir> --meta <carimbo>` tem de voltar limpo.

**Achado do drill que mudou o desenho:** a verificação contava eventos de auditoria da trilha
INTEIRA e, como toda ficha carrega dezenas de eventos da ingestão original, uma adulteração real
aparecia como *"explicada por 129 eventos"* — o detector existia e não detectava nada. Foi por isso
que nasceu o carimbo `export-meta.json`: a contagem passou a olhar **só o que ocorreu depois do
último export**. Com a âncora, adulteração com o trigger derrubado aparece como
**`0 — INEXPLICADA`** e o job falha.

### O que ainda falta

- ~~**Verificar a retenção de PITR do Neon**~~ → **FEITO em 2026-10-06** (6 h, por API — ver §5.5).
  Importa porque **conta e tentativa só têm o PITR**.
- **Cópia externa de PII** (bucket `us-east1`, spec pronta na
  [task 0071](tasks/0071-backup-verificavel-continuidade.md)): segue em aberto. O export da 0082
  cobre **conteúdo clínico**, não contas.
- ~~Endurecer o `restore-drill.sh` de contagem para conteúdo~~ — **feito no E07** (fase `4b`:
  digest dos pares + duas guardas duras). Ver §5.5.
- Exercício de DR periódico formal e ambiente de staging: **pós-E19**, como o relatório previa.

## 5.6. Baseline de latência de `/me/estatisticas` (E14, task 0110 — sensor do ADR-0013)

O [ADR-0013](adr/0013-progresso-estatistica-read-model-sob-demanda.md) proíbe materializar
progresso/estatística (tabela de agregado, view materializada) **até** um gatilho medido: p95 de
uma rota de progresso/estatística **> 400 ms**, ou **> 5.000 tentativas** para um único titular.
Esta seção é o sensor do primeiro gatilho — sem ele, "reavaliar quando a latência subir" seria uma
promessa sem instrumento.

**Sem instrumentação de código nova.** `LoggingMiddleware` (`platform/logger/logger.go`) já emite
`latency_ms` e `path` (path-template do `net/http` — `"GET /me/estatisticas"`, nunca a URL com
query string) em **toda** requisição. A fase `estatisticas` de `deploy/setup-monitoring.sh` só
espelha esse campo, que já existe em log de negócio, numa métrica de Cloud Logging.

| Peça | Onde | Observação |
|---|---|---|
| Métrica `freya_estatisticas_latencia_alta` | Cloud Logging | criada por `deploy/setup-monitoring.sh estatisticas` — conta requisições de `/me/estatisticas` com `latency_ms > 400` |
| Canal de e-mail | Cloud Monitoring | reusa o canal das fases `metrica`/`escrita`, se já existir |
| Política de alerta | — | limiar de partida: 3 ocorrências em 15 min — **não calibrado**, ver abaixo |

**Por que contagem, não distribuição.** Uma métrica de distribuição (para p95 nativo no Cloud
Monitoring) exige `--bucket-options` num formato que este projeto não tem como validar sem rodar
contra o GCP real — e "infraestrutura no achismo" é exatamente o que a regra dura do item 14 do
gate de auditoria proíbe. Uma métrica de contagem sobre `latency_ms > 400` decide diretamente o
`COMPARISON_GT 0` do alerta; o p95 de verdade, para calibrar o limiar do alerta, é medido por
leitura direta do log — mesmo método já usado para o baseline de `auth_falhou` (§5.3).

```bash
# medir o p95 real depois de a fase 'estatisticas' rodar por alguns dias
gcloud logging read 'jsonPayload.path="GET /me/estatisticas"' --project=freya-api-prod \
  --freshness=7d --format='value(jsonPayload.latency_ms)' \
  | sort -n | awk '{a[NR]=$1} END {print "p50="a[int(NR*0.5)]" p95="a[int(NR*0.95)]" n="NR}'

# ligar a métrica + o alerta (limiar de partida, não calibrado)
ALERT_EMAIL=... ./deploy/setup-monitoring.sh estatisticas <EMAIL>
```

> **CA4 da task 0110 não fecha com o script escrito.** Esta seção documenta o SENSOR; o gatilho do
> ADR-0013 só está provado depois que a fase `estatisticas` **rodar contra o projeto real** e o
> comando de baseline acima devolver um p95 medido — evidência de comando, não de script (mesma
> regra do item 14: *"item de infraestrutura só fecha com evidência de comando"*). Até lá, o que
> existe é o instrumento, não a leitura.

## 6. Limitações conhecidas / próximos passos

Registradas aqui para não fingir que o pipeline é mais robusto do que é — decisões conscientes do
MVP (velocidade + custo zero), não descuido:

- **Sem canário/blue-green**: deploy é 100% de tráfego de uma vez. Aceitável com 1 usuária de
  teste (roadmap); reavaliar se o volume crescer.
- **`smoke-pos-deploy` é observação, não gate**: já roda depois do tráfego migrado. Um gate real
  pré-tráfego exigiria revisão "preview" do Cloud Run (`--no-traffic` + URL de tag) testada antes
  do `update-traffic` — mudança de infra maior, candidata a ADR quando o MVP validar.
- **Notificação só via GitHub Issues**: sem push notification em tempo real (e-mail do GitHub ao
  assignee/watcher é o que existe hoje). Suficiente para um desenvolvedor olhando o próprio
  repositório; webhook pra Slack/Discord é preferível quando houver mais de uma pessoa on-call.
- **Sem ambiente de staging**: as migrations vão direto para produção após o gate. Um staging
  com cópia do schema seria a próxima rede de proteção.
- **Guard por regex**: pega os comandos destrutivos conhecidos, não entende SQL. Não substitui a
  revisão do PR. Dois limites conhecidos e aceitos:
  - o removedor de comentários não distingue `--` dentro de literal string, então
    `INSERT INTO x VALUES ('a--b'); DROP TABLE y;` **na mesma linha** escaparia. Exige má-fé ou
    coincidência rara;
  - arquivo `.up.sql` com nome fora do padrão `NNNNNN_*` é **ignorado em silêncio**. O
    `golang-migrate` já impõe o formato, então hoje não há caminho real para isso.
- **Sem backup automático pré-migration**: hoje se conta com o histórico do Neon. Reavaliar
  quando houver dado de produção além do catálogo clínico.
- **E2E cobre só o contrato atual (`/health` + gate)**: cresce junto com a API real a partir da
  task 0007 (§3).
