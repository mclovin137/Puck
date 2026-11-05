---
name: auditoria
description: Gate de auditoria deste projeto, conforme docs/roles.md §6.4 (modelo híbrido). Itens mecânicos rodam no CI e NÃO são re-executados aqui; esta skill cobre os itens de julgamento num único passe sobre o diff. Nenhum merge sem CI verde + veredito APROVADO.
---

# Auditoria (gate híbrido — docs/roles.md §6.4)

Garante que a implementação respeita o escopo da task, os padrões definidos, os critérios de aceite, os testes, a segurança e a qualidade esperada.

**O CI é a autoridade dos itens mecânicos** (6, 8, 10, 11, 12 e a presença do 13, mais a
classificação da task e as migrations em Postgres efêmero). **Não re-execute nada disso** — leia o
resultado do pipeline. Esta skill cobre os **itens de julgamento** (1–5, 7, 9, 14 e a qualidade do
13) num **único passe** sobre o diff do PR. Nenhum merge sem CI verde + este passe aprovado.

## Passo a passo

1. Levante o contexto **mínimo**: `plan.md` (task corrente) e — se for task de épico — **apenas a
   linha da task** na tabela do PRD do épico (`docs/prd/ENN-*.md`). Os ADRs que o diff toca, não
   todos. `state.md` só se a task mudou o estado do projeto.
2. **Diff em dois tempos — nunca despeje o patch inteiro no contexto:**

   ```bash
   git diff --stat main...HEAD           # 1º: o mapa. Decida o que merece leitura.
   git diff main...HEAD -- <arquivo>     # 2º: só os arquivos de risco real.
   ```

   Numa task de 30 arquivos o patch completo custa 10–40k tokens e a maior parte é ruído. Para PRs
   com muito dado gerado, exclua o volume: `git diff --stat main...HEAD -- . ':(exclude)curadoria/casos/**'`.
   Confira também `git status` (não commitados).
3. Itens mecânicos: **confira o resultado do pipeline** (`gh pr checks`). Não rode testes, lint,
   govulncheck, gitleaks nem migrations localmente — o CI já rodou, e refazer é custo puro.
4. Itens de julgamento: **um único agente revisor** (`qa` ou `security`, conforme o tema dominante da task — não os dois) percorre os itens 1–5, 7, 9 e a qualidade do 13 sobre o diff, com evidência por item. Dependência nova no diff → o passe inclui o item 11 com fontes atuais. **O passe é do topo de linha** (`gpt-5.6-agua` ≡ Opus, docs/roles.md §3.1): a sessão principal orquestra e **convoca** o revisor — quem roteia não assina o veredito, e o julgamento nunca é feito no nível de orquestração.
5. Emita o relatório final (formato abaixo).
6. Se APROVADO: registre no `plan.md` (auditoria aprovada em AAAA-MM-DD) — o push está liberado (skill `fluxo-git`).
7. Se REPROVADO: liste as correções; após corrigir, **revalide apenas os itens reprovados** (máx. 1 rodada extra; persistindo, escale ao usuário). Nunca re-auditar o diff inteiro por correção pontual (§6.4.4).

## Checklist (14 itens — todos obrigatórios; coluna "Gate" indica onde o item vive no modelo-alvo)

| # | Item | Gate | Como validar |
|---|---|---|---|
| 1 | Implementação respeita a **linha da task no PRD do épico** | julgamento | diff vs. entrega, arquivos previstos e critérios de aceite daquela linha. Task pontual: diff vs. o que o PR declara |
| 2 | Implementação respeita os **ADRs** existentes | julgamento | diff vs. decisões em `docs/adr/` |
| 3 | Sem **overengineering** | julgamento | abstrações/generalizações além do requisito real? |
| 4 | Sem alteração **fora do escopo** | julgamento | todo arquivo do diff está previsto na linha da task (ou a linha foi atualizada). **Classificação bate?** O job `classificar-task` reprova task pontual que virou de épico |
| 5 | Arquivos modificados **fazem sentido** para a task | julgamento (contagem ≤ 30: CI) | coerentes com a task (docs/roles.md §6.3) |
| 6 | **Testes** criados/atualizados | CI | fluxos críticos alterados têm teste; suíte passa com gate de cobertura (comando da stack) |
| 7 | Testes são **idempotentes** | julgamento | sem dependência de ordem/estado compartilhado |
| 8 | Sem **secrets expostos** | CI + hook pré-push | **verificado 2× automaticamente** (hook `PreToolUse` bloqueia o push; job `gitleaks` no CI). Não repetir no passe de julgamento — só registrar o resultado |
| 9 | Sem **dados sensíveis em logs** | julgamento | grep + leitura dos pontos de log do diff |
| 10 | Dependências novas documentadas no **`docs/lib.md`** | CI | `dependency-audit.yml` roda `guard-lib-md.sh` nos dois sentidos (docs/roles.md §6.9) |
| 11 | Sem **CVEs relevantes** nas dependências | CI (+ julgamento se dep. nova) | scanner de CVEs da stack (ex.: `govulncheck`, `npm audit`); dep. nova → fontes atuais |
| 12 | **Migrations** criadas quando necessário | CI | `backend-ci.yml:55` valida up/down/up em Postgres 16 efêmero, com guard anti-`t.Skip`, e o guard anti-destrutivo roda antes. Leia o job (docs/roles.md §6.10) |
| 13 | **`state.md` atualizado** e **`plan.md` reflete a task** | CI (presença) + julgamento (qualidade) | docs/roles.md §6.11; qualidade geral do código (legibilidade, manutenção, separação de responsabilidades) |
| 14 | **Evidência de infraestrutura** — todo item de infra fechado traz *claim → comando → saída esperada → saída real → veredito* | julgamento | §20.1 do `playbook-security.md`. **REPROVADO** se um item de infra for fechado só com "foi feito". Quando existir caminho **negativo** (provar que algo indevido FALHA), ele é obrigatório: sucesso sozinho não prova controle nenhum |

## Gate de evidência de infraestrutura (item 14)

Nasceu do achado **F-09** da auditoria de 2026-07-30: a rotação da senha do Neon foi marcada como
concluída no `roadmap.md` e no `state.md` **sem ter sido executada**. O secret seguia com uma única
versão, anterior à data da suposta rotação. Quando a senha foi de fato trocada, a produção caiu.

O problema não foi a rotação faltante — foi o rastreamento ter aceitado um fechamento sem
verificação. Por isso, item de infraestrutura (IAM, secret, TLS, alerta, backup, WIF) fecha assim:

```
CLAIM   : a SA de runtime não tem papel algum no projeto
COMANDO : gcloud projects get-iam-policy freya-api-prod --flatten="bindings[].members" \
            --filter="bindings.members:freya-runtime" --format="value(bindings.role)"
ESPERADO: saída vazia
REAL    : (vazio)
VEREDITO: pass
```

**A saída negativa vale mais que a positiva.** Conectar com sucesso não prova que o TLS valida
certificado; só uma conexão que **falha contra um certificado inválido** prova. Sempre que existir
um caminho negativo, ele é obrigatório — sem ele o veredito é *inconclusivo*, não *pass*.

## Formato do relatório

```
# Auditoria — Task NNNN — AAAA-MM-DD

Veredito: APROVADO | REPROVADO

| # | Item | Resultado | Evidência/Observação |
|---|------|-----------|----------------------|
| 1 | PRD  | ✅/❌     | ...                  |
...

## Correções necessárias (se REPROVADO)
1. ...
```
