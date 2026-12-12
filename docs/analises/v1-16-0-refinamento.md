# v1.16.0 — Refinamento: memória dos agentes

Rascunho de refinamento de 12/12/2026, feito fora do PC do dono. Não autoriza implementar além dos rascunhos já abertos (M1 e M2). Responde aos pontos "a definir" da seção da v1.16.0 no roadmap.

## 1. Situação

| Task | Situação em 12/12 |
| --- | --- |
| M1 — handoff separado de decisão | Rascunho no #190 (quatro fontes e mensagem do `encerrar`, com teste) |
| M2 — regra do orçamento de sessão | Rascunho no #189 (`rules.md` e Oráculo alinhados ao `guarda-orcamento-sessao.py`, com teste de paridade) |
| M3 — consolidação episódica → semântica | Sem código. `infra/memoria/compose.yml` não configura provedor de LLM, então a consolidação do servidor no PreCompact/SessionEnd não roda. A skill `ai-memory-durable-pages` já descreve a rota em que o próprio agente escreve as páginas da sessão (até cinco: `sessions/`, `concepts/` etc.), e a `ai-memory-learning-maintenance` descreve `memory_lint`, `memory_auto_improve`, `memory_forget_sweep` e `memory_feedback` |
| M4 — lições viram proposta de regra | Sem código. A `receber-revisao` já classifica achados em contestar, escalar, corrigir ou descartar; a v1.14.0 conta reprovações por etapa |
| M5 — uma fonte de verdade por decisão | Sem regra de precedência escrita |
| M6 — episódios como exemplo | Sem código; `memory_feedback` nunca é chamado |

## 2. Decisões propostas

| ID | Tema | Proposta | Alternativa |
| --- | --- | --- | --- |
| D1 | Quem consolida (M3) | **O próprio agente**, pela rota da `ai-memory-durable-pages`, sem provedor no servidor: não há custo novo nem chave nova no compose | Configurar um provedor de LLM no servidor (custo novo e credencial no host; exige autorização do dono e o Neo) |
| D2 | Quando e quem roda (M3) | No `fechar-versao`, a **sessão principal** (escrita na memória já é restrita a ela e aos papéis livres): `memory_lint` primeiro, só leitura; depois consolida as sessões da versão; `memory_forget_sweep` só com pedido do dono | Spock ou Tyrion rodando (os dois são restritos e não escrevem na memória hoje) |
| D3 | Envenenamento de memória (M3) | Toda página consolidada cita o `session_id` como evidência; nada vira página `semantic` sem passar pelo `memory_lint`; conteúdo externo (web, issue, arquivo de terceiro) não entra como fato, só como referência | — |
| D4 | Relatório de lições (M4) | Seção "Lições" no relatório do `fechar-versao`. **Recorrência:** o mesmo tipo de achado em 2 ou mais PRs da versão, ou a mesma falha de CI 2 ou mais vezes. Saída: página `gotchas/` e, quando for regra, proposta de linha em `rules.md` ou skill, **sempre por PR** com revisão | Recorrência de 3 ou mais |
| D5 | Precedência (M5) | **Arquitetura e contratos:** ADR no repositório é a fonte; o ai-memory guarda ponteiro e resumo em `decisions/`. **Decisões de produto e processo do dono:** a seção da versão no roadmap é a fonte (como hoje). **Handoff:** nunca é fonte | ADR para toda decisão, inclusive de processo |
| D6 | Migração (M5) | Sem migração retroativa: vale daqui para frente. Decisões antigas que só estão em handoff são promovidas quando forem consultadas | Varredura completa dos handoffs |
| D7 | M6 | `memory_feedback` entra já, junto com o M3: quando o agente encontrar página errada ou velha, registra o feedback. O uso de episódios como exemplo fica para depois da v1.17.0, medido com os casos de regressão dela | Fazer o experimento de exemplos nesta versão |

## 3. Fatias

| Fatia | Nível | Entrega | Depende de |
| --- | --- | --- | --- |
| 1 | normal | M2 (#189) e M1 (#190) | — |
| 2 | normal | M5: regra de precedência em `rules.md`; `gerar-adr` e `ai-memory-durable-pages` coerentes | D5 |
| 3 | crítica | M3: passo de memória no `fechar-versao` (lint, consolidação pelo agente, feedback); prova numa versão real; rodada do Neo pela escrita persistente | D1 a D3 |
| 4 | normal | M4: seção "Lições" no `fechar-versao` com o critério de recorrência | D4; reprovações da v1.14.0 ajudam, mas não são obrigatórias |

## 4. Aceite proposto

- M1 e M2 com os testes dos rascunhos.
- M3 comprovado numa promoção real: `memory_lint` sem achado crítico aberto, páginas da versão com `session_id` e nenhuma API paga.
- M4: relatório de lições presente na promoção; nenhuma regra aplicada sem PR.
- M5: `rules.md`, `gerar-adr` e `ai-memory-durable-pages` dizem a mesma coisa sobre precedência.
- Rodada do Neo na fatia 3; CI completa no PR de promoção.

## 5. Perguntas para o dono

1. D1: a consolidação fica com o próprio agente (sem custo) ou você quer configurar um provedor no servidor?
2. D4: recorrência em 2 ou mais PRs serve?
3. D5: decisões de processo continuam no roadmap e as de arquitetura vão para ADR?
4. D7: o experimento de usar episódios como exemplo fica para depois da v1.17.0?
