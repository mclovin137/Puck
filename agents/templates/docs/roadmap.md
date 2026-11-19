# Roadmap

Cada bloco é uma **versão** agrupando tasks por tema e risco, **sem teto rígido de quantidade**, entregue numa sprint sem data definida e fechada com a skill `fechar-versao`. Cada task é pequena, com critério de conclusão e testes; cada PR altera no máximo 30 arquivos e pode agrupar tasks relacionadas. Uma task está concluída após o merge em `dev` com a CI rápida verde. A ordem das versões é a prioridade; reordenar é decisão do dono.

## v0.1.0 — `<nome curto>` · status: planejado

- **Objetivo e aceite:** `<resultado observável; critérios verificáveis>`
- **Superfícies de risco:** `<auth, dados, UI, CI, operação ou nenhuma>`
- **Decisões de arquitetura e estratégia de testes:** `<resumo; link para ADR/HLD se existir>`

| # | Task | Dependência | Critério de conclusão e testes | Status |
|---|---|---|---|---|
| 1 | `<task pequena>` | — | `<critério + teste correspondente>` | pendente |

**Definição de pronto da task:** critério de conclusão atendido, testes das regras de negócio, CI rápida verde, docs afetadas atualizadas (checklist do `PULL_REQUEST_TEMPLATE`). **Retro da versão (3 linhas, ao fechar):** o que funcionou, o que custou mais que o esperado (CI, rodadas de revisão, retrabalho) e uma mudança para a próxima; dados em `metricas-fluxo` e Spock.

Status da versão: `planejado` → `em andamento` → `em revisão` (PR `dev → main`) → `lançado`. Status da task: `pendente` → `concluída` (merge em `dev` com testes verdes). Pendências baixas de uma versão viram task da próxima.
