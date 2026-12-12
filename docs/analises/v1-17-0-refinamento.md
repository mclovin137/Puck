# v1.17.0 — Refinamento: regressão por falhas reais e diagnóstico causal

Rascunho de refinamento de 12/12/2026, feito fora do PC do dono. Não autoriza implementar. Junta INC-04 (camada 2), INC-07 e a classificação causal do INC-01, conforme a decisão do dono de 12/12/2026.

## 1. O que já existe

- **Dataset de evals** (`validar-evals.py`): cada caso tem `id`, `owner`, `skill`, `prompt`, `expected`, `forbidden`, `critical_failures`, `domain`, `risk` e `sources` (proveniência).
- **Execução** (`executar-evals.py`): duas ou mais rodadas, avaliação cega e evidência ligada ao commit e ao hash do dataset, só com autorização de chamadas.
- **Gate** (`verificar-evidencia-evals.py`): reprova evidência ausente, divergente ou com falha crítica e compara rodadas aprovadas quando as condições coincidem.
- **Análise** (v1.14.0, #181): histórico de evals com tokens e latência por versão, e reprovações e escaladas por etapa a partir dos traces.
- **Revisão** (`receber-revisao`): achados classificados em contestar, escalar, corrigir ou descartar.

Falta: uma suíte permanente alimentada por falhas reais, a causa de cada falha e um gate que diga onde está a queda.

## 2. Decisões propostas

| ID | Tema | Proposta | Alternativa |
| --- | --- | --- | --- |
| D1 | Onde ficam os casos | `evals/regressao/<skill>.json` no Puck, no mesmo esquema do dataset, com um bloco opcional `regressao` (`causa`, `origem` como número de PR ou card, `corrigido_em` como SHA). Projeto consumidor pode ter a sua com a mesma estrutura | Um arquivo único para todas as skills |
| D2 | De onde vem uma falha | Três portas: achado "corrigir" na `receber-revisao` com reprodução; gate reprovado no trace que gerou retrabalho; relato do dono. Só vira caso o que tem reprodução segura | Qualquer reprovação vira caso |
| D3 | Sanitização | O caso é **escrito do zero com dados sintéticos**: nunca colar prompt, resposta, arquivo ou trecho de código real. O validador passa a recusar caminho absoluto, e-mail, URL fora de uma lista e padrões de segredo; o gitleaks da CI cobre o resto. Rodada do Neo na primeira leva | Copiar o caso real e mascarar depois |
| D4 | Classificação causal | Registro separado dos fatos do trace, com as causas do INC-01 (`CTX_MISSING`, `CTX_NOISE`, `SKILL_ROUTING`, `SKILL_RULE_GAP`, `MODEL_CAPABILITY`, `REASONING_DEPTH`, `TOOL_OR_ENV`). O Patrick Jane propõe a causa com a evidência (eventos do trace, achado do PR), e o revisor ou o dono confirma. Campo `classificado_por` (`agente` ou `dono`); nunca é gravado dentro do trace | O agente classifica sozinho |
| D5 | Quando a suíte bloqueia | Falha crítica em qualquer caso bloqueia sempre. Queda de **10 pontos percentuais ou mais** na taxa de aprovação da suíte, frente à linha de base nas mesmas condições, bloqueia quando a suíte tiver **10 casos ou mais**; abaixo disso, só a falha crítica bloqueia. O relatório mostra a queda por causa e por skill | Bloquear por qualquer queda |
| D6 | "Toda correção traz caso" | Entra como item da definição de pronto do PR que corrige falha de agente ou skill. Começa como checklist e vira gate depois de uma versão de uso | Gate desde o início |
| D7 | Custo | A suíte de regressão roda só no PR de promoção, não a cada PR, com teto de chamadas por rodada, como o executor já exige | Rodar a cada PR |

## 2.1 Decisões do dono (12/12/2026)

D3, D4, D5 e D6 aceitas como propostas: casos escritos do zero com dados sintéticos; o Patrick Jane propõe a causa e o revisor ou o dono confirma; o gate bloqueia em falha crítica e em queda de 10 pontos ou mais com 10 casos ou mais; "toda correção traz caso" começa como checklist e vira gate depois de uma versão.

## 3. Fatias

| Fatia | Nível | Entrega | Depende de |
| --- | --- | --- | --- |
| 1 | normal | Bloco `regressao` no esquema, validador com as regras de sanitização (D3) e os primeiros casos escritos a partir de falhas conhecidas | D1 a D3 |
| 2 | normal | Registro de causa (D4) e orientação na `receber-revisao` e no Patrick Jane | D4 |
| 3 | crítica | Gate de promoção com a comparação por causa e o bloqueio (D5), no `verificar-evidencia-evals.py` e na CI de promoção; rodada do Neo e do Patrick Jane | Fatias 1 e 2; v1.14.0 (histórico de evals) |
| 4 | normal | Item na definição de pronto (D6) e no template de PR | Fatia 1 |

## 4. Aceite proposto

- Suíte de regressão com pelo menos 10 casos, todos sintéticos e validados.
- Gate de promoção reprova falha crítica e queda acima do limiar num ensaio com evidências sintéticas, e mostra a causa dominante.
- Causas registradas fora do trace, com quem classificou.
- Rodada do Neo na sanitização e no gate; CI completa no PR de promoção.

## 5. Perguntas para o dono

Respondidas em 12/12/2026 (seção 2.1).
