# v1.15.0 — Refinamento: fluxo padrão de especificação, quadro e estabilização

Rascunho de refinamento de 11/12/2026, feito fora do PC do dono. Não abre a versão e não autoriza implementar. A v1.15.0 continua depois da v1.14.0 e depende da v1.13.0 (Figma).

## 1. O que já existe

Boa parte do pedido já tem peça pronta no Puck. Falta encadear as peças e torná-las padrão.

| Pedido | Já existe | Falta |
| --- | --- | --- |
| Especificação antes do código | Fluxos `descoberta` (PRD), `arquitetura` (HLD/ADR) e `planejamento` (cards), com os gates `prd-valido`, `cards-validos` e `rastreabilidade` | Nada impede iniciar `desenvolvimento` sem eles |
| Card com plano de testes | `escrever-card`, `planejar-testes`, `validar-card` e `verificar-rastreabilidade` (requisito → TC → card) | Ligar `planejar-testes` ao refinamento por padrão |
| Quadro | `gerir-quadro`, `politica-quadro.py` com os oito estados e as transições por papel (ADR 002) | Prova real com MCP (pendente desde a v1.8.0); quadro ligado por padrão |
| Documentação | Hook `documentar-projeto`, ligado por `.puck-documentacao.json` | Vir ligado por padrão |
| Estabilização | `fechar-versao` já pede provas de estabilidade (RF13), carga (RP08), visual (RNF11), segurança e regressão (RF14), com dispensa registrada | Uma etapa explícita entre o fim das tasks e a promoção, com E2E e pentest pela superfície |
| Pentest | Skill `pentest`, Mr. Robot, `templates/ci/pentest` (escopo e plano do ZAP) e `guarda-acionamento-pentest.sh` | Alvo de calibração e ferramentas por função |

## 2. Decisões propostas

| ID | Tema | Proposta | Alternativa |
| --- | --- | --- | --- |
| D1 | Ordem da especificação | **HLD/ADR → PRD → cards → design** (decisão do dono de 12/12; seção 2.1) | — |
| D2 | Onde a especificação vira obrigatória | Uma chave nova no `.puck/gates.json`, `"exigir_especificacao": true`. O `fluxo.py iniciar` do `desenvolvimento` recusa a tarefa sem PRD válido, sem HLD aceito ou dispensado com motivo e sem card da tarefa com TC. Desligada por padrão nos projetos já adequados e ligada nos criados pela v1.15.0 | Gate novo na etapa `refinar` (deixa iniciar, mas não avançar) |
| D3 | Gatilho por estado do quadro | Leitura, não automação: no início da sessão, a `conduzir-fluxo` consulta o card da branch pelo MCP (só leitura) e sugere a skill do estado (Refinando → `refinar-tarefa`; Pronto para iniciar → `tdd-workflow`; Implementado → testes e CI; Testado → `fechar-versao`). Mudar o estado continua com a `gerir-quadro` e a política local | Hook ou CI disparando o agente. Hook não alcança MCP, e CI exigiria webhook e servidor do Plane, o que é custo novo e superfície de credencial |
| D4 | Ligado por padrão | `criar-projeto` e `adequar-projeto` passam a gerar `.puck-documentacao.json` e a configuração do quadro, com `--sem-quadro` e `--sem-documentacao` para desligar. Projeto sem Plane cai em `docs/cards/` sem quadro, registrado no `gates.json` | Seguir opt-in e só recomendar |
| D5 | Etapa de estabilização | Fluxo novo `estabilizacao` (etapas `preparar`, `e2e`, `pentest`, `aceitar`), aberto pela `fechar-versao` antes do PR de promoção. E2E se aplica quando a versão muda interface ou jornada de navegador; pentest se aplica quando o `classificar-mudanca` aponta autenticação, autorização, entrada ou dependências. Quando não se aplica, a dispensa e o motivo ficam no estado | Só endurecer a tabela da `fechar-versao` |
| D6 | Calibração do pentest | Juice Shop numa fatia própria e crítica: contêiner por digest, rede interna sem saída, só o Mr. Robot executa, com autorização do dono por rodada. A linha de base é a lista de desafios que o ZAP do template deveria achar. O resultado guarda só contagens e IDs de desafio | Calibrar direto no projeto em teste |
| D7 | Ferramentas de pentest | As quatro entram (decisão do dono de 12/12), com as salvaguardas da seção 2.1 | — |

## 2.1 Decisões do dono (12/12/2026)

- **D1 — ordem:** **arquitetura primeiro**, como no pedido de 10/12: HLD/ADR → PRD → cards → design. O `gerar-hld` passa a partir da visão do problema e das restrições conhecidas, e o PRD cita as decisões de arquitetura que o limitam. O gate `exigir_especificacao` confere nessa ordem.
- **D2:** aceita como proposta. A exigência fica desligada nos projetos já adequados e ligada nos novos.
- **D7 — ferramentas:** **AdaptixC2 e atomic-operator entram nesta versão**, junto com XSStrike e SSTImap. Salvaguardas propostas para a rodada do Neo: só no laboratório (Juice Shop ou ambiente efêmero), nunca no template de CI do consumidor por padrão (opt-in próprio); rede interna sem saída; só o Mr. Robot executa, com autorização do dono por rodada; versão fixada por digest ou commit, com licença conferida; o C2 do AdaptixC2 escuta só na rede do laboratório e é derrubado no teardown; o atomic-operator roda só técnicas listadas no escopo, e o resultado guarda o ID da técnica e se foi detectada, sem payload.
- **Prova do Plane:** roda **pelo agente, depois da rodada do Neo**, seguindo o roteiro da seção 4.

## 3. Fatias

| Fatia | Nível | Entrega | Depende de |
| --- | --- | --- | --- |
| 1 | crítica | D2: `exigir_especificacao` no `fluxo.py iniciar`, com testes e rodada do Neo | Aceite de D1 e D2 |
| 2 | normal | D4: padrões no `criar-projeto`/`adequar-projeto` e `planejar-testes` na `escrever-card` | Fatia 1 |
| 3 | normal | D3: leitura do quadro na `conduzir-fluxo`, sem escrita | Prova do Plane (seção 4) |
| 4 | crítica | D5: fluxo `estabilizacao` e exigência na `fechar-versao` | Fatia 1 |
| 5 | crítica | D6 e D7: Juice Shop, XSStrike, SSTImap, AdaptixC2 e atomic-operator no laboratório, com Neo e Mr. Robot | Fatia 4; autorização do dono por rodada |

## 4. Prova do Plane (roteiro, não executado)

A D4 da v1.8.0 só libera a escrita por agente no Plane depois da revisão do Neo. Por isso a prova fica como roteiro, para rodar no PC com a rodada do Neo ou pelo próprio dono.

1. Ler o card `RASTRO-3` (Planejado) e montar o pacote da transição Planejado → Refinando (`refino_iniciado`, papel `sherlock` ou `oraculo`). O `politica-quadro.py --entrada` precisa responder 0 e `autorizado`.
2. Mudar o estado pelo MCP e reler o card. Anotar o que a resposta da mutação traz e se a leitura confirma.
3. Tentar criar outro item com o mesmo `external_id` e `external_source` do `RASTRO-3`. Anotar se o Plane recusa (o esperado) ou cria duplicado. Se criar, apagar o duplicado e registrar que a política local precisa conferir antes de criar.
4. Voltar o `RASTRO-3` para Planejado e registrar o resultado na seção "Piloto Rastro: continuação" do roadmap.

O que fica sem prova depois disso: restrição de quem conclui, dependências entre cards e notificação da CI.

## 5. Perguntas para o dono

Respondidas em 12/12/2026 (seção 2.1).
