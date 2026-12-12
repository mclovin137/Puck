# Itens avulsos e sem versão — rascunho de encaixe no roadmap

Rascunho de 12/12/2026, feito fora do PC do dono. Não muda a ordem do roadmap e não autoriza implementar. Para cada item que está sem versão ou só como "candidato", diz o que já existe, o que os rascunhos de 11/12 (#181, #183, #184, #185, #186) já cobrem, o que sobra e onde encaixar.

Base: roadmap da `dev` em `509174d`, a [análise de 02/12](puck-roadmap-2026-12-02.md) e os PRs abertos. Fatos conferidos em 12/12: o repositório tem 154 branches no GitHub e a opção de apagar a branch após o merge está desligada; não existem `evals/regressao/` nem arquivo de supressão do ZAP.

## 1. Mapa

| Item | Já existe | Coberto pelos rascunhos | Sobra | Encaixe proposto |
| --- | --- | --- | --- | --- |
| INC-01 — trace | Fatias 1 e 2 mescladas | N4 e N5 (#186) | Hooks de cliente preenchendo `cliente`, `modelo` e tokens; classificação causal em registro separado; decisões 1 e 2 do bloco (campos por cliente, retenção e exclusão) | Hooks e retenção: v1.14.0, fatia 5 (crítica). Classificação causal: v1.17.0 |
| INC-02 — uso e retrabalho por skill | `monitor-tokens` por skill, sem taxa de primeira | Matriz por skill (#181) e rotina semanal (#185) | Período de observação (a análise sugere 4 semanas); **higiene de branches** | v1.14.0. Higiene de branches como fatia própria (seção 2) |
| INC-03 — risco e revisores | `revisores_minimos` no classificador | Reprovações e escaladas por etapa (#181) | Baseline de custo de planejamento + revisão (meta de 30–40%) e de regressão pós-merge; só depois disso, discutir redução de revisores | Baseline na v1.14.0 (fatia 2, depois de 4 semanas de dados). Redução de revisores: sem versão até existir baseline |
| INC-04 — evals de regressão | Smoke (`rodar-evals`), dataset, executor e gate RF14 | Histórico e exportação JSON/CSV por versão (#181) | **Camada 2**: `evals/regressao/` alimentado por falhas reais, com sanitização e rubrica; regra "toda correção de falha de agente traz um caso" | v1.17.0 (nova) |
| INC-05 — paridade | Matriz e `--conferir`; Claude Code como principal (T12) | — | Nada novo; a integração do `apply_patch` no Codex segue condicionada ao uso do Codex | Fechado; ver Codex na seção 3 |
| INC-06 — ambiente efêmero e ZAP | RF13 completo com fixture sintética; limpeza conferida | Fluxo `estabilizacao` e calibração no Juice Shop (#184) | Checklist de isolamento (rede restrita, credenciais descartáveis); **arquivo de supressão do ZAP com justificativa, responsável e expiração de até 90 dias**, validado por script e auditado pelo Neo | v1.15.0, fatias 4 e 5 |
| INC-07 — gate de evals com diagnóstico | Comparação de rodadas aprovadas quando as condições coincidem | Tokens e latência por versão (#181) | Comparação contra a linha de base por causa (contexto, skill ou modelo); regra de bloqueio por regressão crítica | v1.17.0, junto com INC-04 e a classificação causal |
| INC-08 — Plane → PR → trace | `card_id` previsto no trace; formato permitido no N4 (#186) | Leitura do card pela `conduzir-fluxo` (#184, D3) | `fluxo.py iniciar --card`; card no corpo do PR; resumo da entrega no card | `--card` na v1.15.0 (fatia 3); resumo no card na v2.0.0 |
| Prova no consumidor da v1.10.0 | Roteiros RF13, RP08, RNF11 e RF14 com consumidor de exemplo | — | Rodar as provas numa aplicação real | No Rastro, como consumidor (seção 3) |
| Piloto Rastro | Projeto e cards no Plane; PRD em rascunho | Roteiro da prova do Plane (#184) | Repositório, PRD aceito, HLD, ADR, cards e desenvolvimento | Aceite da v2.0.0 (seção 3) |
| Perfis por área (jogos, marketing, mobile, agentes de IA) | Proposta na análise de 02/12, sem versão por definição | — | Pilotos | Sem versão; o primeiro piloto ("Agentes de IA") só depois da v1.17.0 |

## 2. Higiene de branches (INC-02) — fatia pequena, independente

- **Fato:** 154 branches no GitHub; `delete_branch_on_merge` desligado.
- **Proposta:** (1) o dono liga "apagar branch após merge" nas configurações do repositório (ação dele, sem código); (2) um script `listar-branches-orfas.py` só lista: branches mescladas em `dev` ou `main` sem PR aberto, mais antigas que N dias. Ele não apaga nada; a remoção é manual ou por comando separado, com confirmação. Preserva `main`, `dev`, branches com PR aberto e as de tags.
- **Nível:** normal para o script (leitura via `gh api`); a remoção em lote é destrutiva e exige autorização explícita do dono a cada vez.

## 3. Versões propostas

| Versão | Tema | Conteúdo | Por que aqui |
| --- | --- | --- | --- |
| v1.17.0 (nova) | Regressão por falhas reais e diagnóstico causal | INC-04 camada 2; INC-07 comparação por causa e bloqueio; classificação causal do INC-01 (`CTX_MISSING` etc.) como registro separado, com origem explícita | Precisa dos traces com dados reais (v1.14.0) e do fluxo de estabilização (v1.15.0). A M4 da v1.16.0, proposta no #180 (lições de revisão viram regra) usa os mesmos casos |
| v2.0.0 | Rastro de ponta a ponta | Rastro criado já com o fluxo da v1.15.0; prova no consumidor da v1.10.0 feita nele; INC-08 com o resumo da entrega no card | É o primeiro projeto real que exercita tudo |
| Sem versão | Codex | Integração do `apply_patch` no `guarda-gate` (diff com caminhos validados), só quando o Codex voltar a ser usado | Claude Code é o cliente principal desde o T12 |

**Conflito a resolver:** o bloco "v1.7.0 a v2.0.0" ainda diz que o Puck IA fica como proxy acessada por MCP e cita `service.py` e `api.py` para a v2.0.0. Em 07/12 o Puck IA foi descontinuado. A proposta é tirar a proxy da v2.0.0 e manter o Puck IA só como referência de reuso.

## 4. Perguntas para o dono

1. Liga "apagar branch após merge" no repositório? Quer o script que só lista as branches órfãs?
2. Aceita criar a v1.17.0 (regressão por falhas reais e diagnóstico causal)?
3. O Rastro vira o aceite da v2.0.0, incluindo a prova no consumidor da v1.10.0?
4. Tira a proxy do Puck IA da v2.0.0?
5. Quanto tempo de observação antes de o Spock sugerir consolidar skills (a análise sugere 4 semanas)?
