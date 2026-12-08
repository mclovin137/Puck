# Análise Técnica e Incrementos de Roadmap — Repositório Puck

- Repositório: mclovin137/Puck
- Referência inspecionada: Branch `main` (`v1.7.1`, commit `ed72680`, e entregas iniciais da `v1.8.0` — PRs 1 e 2 no CHANGELOG)
- Data da avaliação: 02/12/2026
- Objetivo do projeto: Template base multiagente (Claude Code + Codex) com fluxos autônomos de descoberta, planejamento/Kanban, implementação, documentação, pentest, estabilização e avaliação contínua, guiado pela hierarquia Segurança > Desempenho > Qualidade de Código > Tempo de Implementação.

## 1. Sumário Executivo e Parecer Técnico

O Puck possui uma base arquitetural sólida e incomumente madura para templates de desenvolvimento orientado por LLMs. Em vez de concentrar a governança apenas em prompts de texto, o repositório trata autonomia de agentes como engenharia de software determinística: 90,5% do código está em Python, há fluxos declarativos em JSON, validadores de especificação e hooks que bloqueiam violações de segurança e contrato antes que dependam da obediência probabilística do modelo.
Parecer técnico: A direção arquitetural está correta — especialmente a decisão registrada no roadmap de consolidar o fluxo completo no Puck e reduzir o Puck IA a uma proxy MCP. O principal risco atual é complexidade acidental precoce: o ecossistema já reúne 12 papéis de agente, 43 skills, 2 clientes (Claude Code e Codex) e 76 branches para 179 commits, antes de fechar o ciclo de observabilidade causal (traces estruturados + evals de regressão) previsto apenas para a `v1.10.0`.
Para atingir autonomia confiável com diagnóstico preciso de causa raiz (distinguir falha de contexto, falha de skill, limite do modelo ou necessidade de maior profundidade de raciocínio), o projeto deve congelar a expansão de novos papéis e skills e priorizar a instrumentação causal e a poda do catálogo antes da `v2.0.0`.

## 2. Avaliação do Escopo e Condução do Projeto

### 2.1 Arquitetura e Fonte Única de Verdade

- Definição canônica em `agents/`: Instruções globais (`AGENTS.md`), política canônica (`rules.md`), 12 papéis (`agents/agentes/`), 43 skills (37 globais em `agents/skills/` + 6 no plugin `agents/plugins/fluxo/`), playbooks sob demanda (`agents/playbooks/`), fluxos JSON (`agents/fluxos/`), hooks (`agents/hooks/`) e scripts (`agents/scripts/`).
- Adaptadores multi-cliente: Sincronização para Claude Code (`clientes/claude/` → `~/.claude`) e Codex (`clientes/codex/` → `~/.codex`), reduzindo drift de instruções entre ferramentas.
- Memória e controle de janela de contexto: Integração com `ai-memory` (infra em `infra/`) e `alerta-sessao-longa.py` (v1.7.1), que dispara handoff estruturado em `.contexto/<id>-proxima-sessao.md` ao atingir 150k tokens.

### 2.2 Aderência à Hierarquia de Prioridades

A ordem Segurança > Desempenho > Qualidade > Tempo está refletida em mecanismos concretos:

#### 1. Segurança em primeiro lugar:

- Exceção explícita de esforço `high` para o agente `Neo` (demais papéis operam em `low`/`medium`).
- Hook `guarda-push-gitleaks.sh` + `gitleaks.toml` bloqueando vazamento de segredos.
- Hook `guarda-acionamento-pentest.sh` impedindo que agentes auto-autorizem pentests (acionamento exclusivo manual ou por label `pentest` do dono).
- Separação de funções no pentest: `Mr. Robot` executa (Preflight → Gates → Ambiente Efêmero + Seed → Playwright → OWASP ZAP → Teardown) e `Neo` realiza triagem independente, com aceites válidos por no máximo `<= 90 dias`.

#### 2. Controle de custo e escopo:

- Oráculo classifica risco (`leve`, `normal`, `crítica`), roda em Sonnet por padrão (Opus via `/model` apenas em mudança crítica), limita a execução a no máximo 3 subagentes simultâneos e valida delegações via `guarda-ficha-delegacao.py` (`tarefa`, `agente`, `skill`, `nivel`, `aceite`, `escopo`, `orcamento`).
- Fluxo de revisão limitado a no máximo 2 rodadas (a 2ª restrita ao delta), com meta de `<= 30–40%` do orçamento em plano + revisão.

#### 3. Qualidade e rastreabilidade determinística:

- Fluxo `desenvolvimento.json` impõe TDD obrigatório (`testes-falham-antes` → `testes-passam`), escopo aderente ao plano e validação de CI rápida (`<= 30` arquivos).
- Validadores de especificação recém-introduzidos na `v1.8.0` (`validar-prd.py`, `validar-card.py`, `verificar-rastreabilidade.py`, `especificacao.py`) acoplados aos fluxos `descoberta.json` e `planejamento.json`.

## 3. Matriz de Maturidade: Implementado vs. Roadmap

| Pilar | Implementado (main: v1.7.1 + v1.8.0 PRs 1–2) | Planejado no Roadmap (v1.8 → v2.0) | Maturidade |
| --- | --- | --- | --- |
| Agentes e Skills | 12 papéis, 43 skills, playbooks e ai-memory | Fechar pendências de paridade do Codex listadas na v1.7.0 | Alta no núcleo; atenção à paridade |
| Fluxos e Especificação | descoberta.json, planejamento.json, desenvolvimento.json, correcao-rapida.json + validadores de PRD, card e rastreabilidade | Consolidar o ciclo completo absorvido do Puck IA até o fechamento de versão | Alta |
| Kanban e Proxy MCP | Fronteira arquitetural documentada (docs/plano-fluxo-puck-ia.md) | Operação integrada via MCPs oficiais (Plane para Kanban, GitHub para PR/release) e proxy MCP do Puck IA (sandbox, rotas, orçamento e trace por job) | Em transição |
| Segurança e Pentest | Neo, Mr. Robot, hooks de trava (gitleaks, acionamento-pentest), triagem independente e aceites <= 90 dias | Integração ao ambiente efêmero padronizado da v1.10.0 | Alta em governança |
| Estabilização | Fluxo de versão (Roadmap → dev → main → tag) e revisão de bloco (Neo, Mr. Robot, Jarvis) | RF13 (v1.10.0): ambiente-efemero + skill validar-estabilidade com relatório determinístico | Planejado |
| Evals e Telemetria | Agente Spock (rotina semanal), monitor-tokens.py, auditar-tokens-semanal.py, skill rodar-evals | RF14 (v1.10.0): linha_base, validar_evals e bloqueio de regressão crítica | Inicial / Parcial |

## 4. Achados da Avaliação Técnica

### 4.1 Pontos Fortes Consolidados

1. Guardrails determinísticos sobre execução probabilística: Hooks em Python e Shell (`guarda-gate.py`, `guarda-escrita-papel.py`, `guarda-ficha-delegacao.py`, `guarda-push-gitleaks.sh`, `guarda-acionamento-pentest.sh`) garantem contratos reais de execução.
2. Separação de papéis entre autoria e auditoria: `Severino` implementa com TDD; `Mr. Robot` executa pentest; `Neo` faz triagem independente; `Spock` audita consumo de tokens.
3. Mitigação ativa de context rot: Alerta e handoff estruturado em 150k tokens (`alerta-sessao-longa.py`).
4. Orientação precoce a custo: Benchmark de economia de tokens já aplicado na v1.5.0 e auditoria semanal automatizada.

### 4.2 Achados Críticos e Lacunas (A1–A6)

| ID | Achado | Severidade | Evidência no Repositório | Impacto Técnico |
| --- | --- | --- | --- | --- |
| A1 | Excesso de superfície de agentes, skills e branches | Alta | 12 papéis, 43 skills, playbooks, 2 clientes e 76 branches para 179 commits. | Aumenta erro de roteamento no Oráculo, eleva risco de instruções conflitantes entre rules.md, playbooks e SKILL.md, e dificulta higiene de manutenção. |
| A2 | Lacuna de diagnóstico causal (documentação ≠ contexto real) | Crítica | Validadores garantem PRD/cards/rastreabilidade e Spock mede tokens, mas não há trace estruturado do que entrou na janela de contexto em cada falha (parcialmente postergado à proxy MCP do Puck IA). | Impede responder com evidência por que o agente gerou uma saída errada (contexto ausente vs. skill inadequada vs. limite do modelo vs. profundidade de raciocínio insuficiente). |
| A3 | Baixo poder estatístico da suíte atual de evals | Alta | Skill rodar-evals especifica 5–15 casos com >= 2 rodadas. | Suficiente como smoke test qualitativo de uma skill isolada, mas frágil para detectar regressões sutis em 43 skills e 4 fluxos. |
| A4 | Custo de paridade prematura Claude Code × Codex | Média-Alta | docs/roadmap.md já registra pendências de paridade no Codex na v1.7.0. | Manter dois adaptadores sincronizados enquanto os fluxos até a v1.10.0 evoluem rapidamente dobra o custo de mudança e introduz divergências silenciosas. |
| A5 | Atrito e custo composto de revisão em desenvolvimento.json | Média | Etapa revisar aciona 4 papéis (neo, patrick-jane, mcqueen, yoda). | Mesmo priorizando qualidade sobre tempo, o custo de tokens e latência pode inviabilizar tarefas rotineiras se a classificação de risco (leve/normal/crítica) não for calibrada por dados. |
| A6 | Risco operacional no ambiente efêmero e ruído no OWASP ZAP | Média | RF13 (v1.10.0) prevê ambiente-efemero + validar-estabilidade; pentest usa Playwright + OWASP ZAP. | Sem isolamento estrito de rede/credenciais e política de baseline para falsos positivos do ZAP, o fluxo de estabilização pode travar releases por ruído operacional. |

## 5. Incrementos Propostos para o Roadmap (`v1.8.x` → `v2.0.0`)

Os incrementos abaixo complementam o roadmap atual sem alterar a visão arquitetural do Puck, antecipando o fechamento do ciclo de observabilidade causal antes da autonomia total na `v2.0.0`.

### Marco `v1.8.x` — Telemetria Causal, Poda e Calibração (Pré-requisito para escalar autonomia)

#### INC-01 — Trace Estruturado por Execução e Taxonomia de Causa Raiz

- Endereça: `A2` | Prioridade: P0 (Crítica)
- Objetivo: Registrar automaticamente o contexto real de cada etapa executada por um agente, vinculando documentação, execução e resultado de gate.
- Entregáveis técnicos:
- Novo script `agents/scripts/registrar-trace.py` gravando eventos append-only em `.puck/traces/<card-id>.jsonl`.
- Integração nos hooks existentes (`guarda-ficha-delegacao.py`, `guarda-gate.py`, `alerta-sessao-longa.py`) para capturar: `card_id`, `fluxo`, `etapa`, `agente`, `modelo`, `esforco`, `skills_carregadas`, `arquivos_lidos`, `tokens_in`, `tokens_out`, `gate_resultado` e `causa_raiz_tag`.
- Taxonomia fechada de erro: `CTX_MISSING`, `CTX_NOISE`, `SKILL_ROUTING`, `SKILL_RULE_GAP`, `MODEL_CAPABILITY`, `REASONING_DEPTH`, `TOOL_OR_ENV`.
- Gate / Critério de aceite: 100% das execuções do fluxo `desenvolvimento.json` geram trace válido em JSONL auditável por script determinístico.

#### INC-02 — Auditoria de Utilização de Skills e Higiene do Repositório

- Endereça: `A1` | Prioridade: P1 (Alta)
- Objetivo: Reduzir a superfície de roteamento do Oráculo eliminando ou consolidando skills ociosas/sobrepostas.
- Entregáveis técnicos:
- Evoluir `auditar-tokens-semanal.py` (`Spock`) para reportar por skill: frequência de acionamento, custo médio de tokens, taxa de aprovação no 1º gate e taxa de retrabalho.
- Revisão de catálogo: consolidar skills com uso zero ou sobreposição funcional após 4 semanas de dados reais.
- Política de higiene Git: limpeza das 76 branches acumuladas e regra de deleção automática de branch após merge de PR.
- Gate / Critério de aceite: Relatório semanal do `Spock` inclui matriz `skill × uso × custo × retrabalho`; número de branches ativas limitado a branches de trabalho correntes.

#### INC-03 — Calibração Orientada a Dados da Classificação de Risco

- Endereça: `A5` | Prioridade: P1 (Alta)
- Objetivo: Evitar sobrecusto de 4 revisores em mudanças triviais sem abrir mão de segurança.
- Entregáveis técnicos:
- Matriz explícita no `classificar-mudanca.py` mapeando tipo de diff (arquivos tocados, presença de auth/infra/DB/segredos) → nível de risco (`leve`, `normal`, `crítica`) → subconjunto mínimo de revisores obrigatórios (mantendo `Neo` obrigatório em qualquer alteração sensível).
- Relatório do `Spock` validando a meta declarada de `<= 30–40%` do orçamento em plano + revisão.
- Gate / Critério de aceite: Tarefas classificadas como `leve` respeitam o teto de custo sem aumento na taxa de regressão pós-merge.

### Marco `v1.9.0` — Evals em Duas Camadas e Estratégia de Paridade

#### INC-04 — Arquitetura de Evals em 2 Camadas + Adaptador Externo (ex.: Zevals)

- Endereça: `A2`, `A3` | Prioridade: P0 (Crítica)
- Objetivo: Tornar as avaliações estatisticamente úteis para governar 43 skills e permitir consumo em ferramentas externas de análise.
- Entregáveis técnicos:
- Camada 1 (Smoke de PR): Manter `rodar-evals` (5–15 casos, `>= 2` rodadas) para validação rápida de alterações pontuais em uma skill.
- Camada 2 (Regressão de Produção): Dataset versionado (`evals/regressao/`) alimentado diretamente por falhas reais extraídas de `.puck/traces/*.jsonl` (cada falha relevante de agente vira 1 caso permanente com rubrica determinística + classificação de causa raiz).
- Exportador plugável (`exportar-evals.py`): Converte traces e resultados de `rodar-evals` para formato padronizado (JSON/CSV) pronto para ingestão em ferramentas externas de avaliação (como Zevals ou dashboards próprios), comparando versões de skill, modelos e níveis de esforço.
- Gate / Critério de aceite: Toda correção de falha de agente/skill na `main` inclui ao menos 1 caso novo na suíte de regressão.

#### INC-05 — Modelo de Cliente Primário e Matriz de Paridade do Codex

- Endereça: `A4` | Prioridade: P1 (Alta)
- Objetivo: Reduzir o imposto de manutenção durante mudanças rápidas de fluxo.
- Entregáveis técnicos:
- Declarar formalmente um cliente primário de referência (ex.: Claude Code) para novas features de fluxo/hooks.
- Criar `docs/paridade-clientes.md` com matriz de capacidades suportadas (`Claude Code` × `Codex`) e teste automatizado de paridade executado na preparação de cada minor release.
- Gate / Critério de aceite: Nenhuma divergência silenciosa entre `clientes/claude/` e `clientes/codex/`; limitações conhecidas documentadas e testadas.

### Marco `v1.10.0` — Refinamento de `RF13` (Estabilização) e `RF14` (Regressão por Evals)

#### INC-06 — Hardening do `ambiente-efemero` e Baseline de Pentest (`RF13`)

- Endereça: `A6` | Prioridade: P1 (Alta)
- Objetivo: Garantir que `ambiente-efemero` + `validar-estabilidade` + `Mr. Robot` sejam determinísticos, seguros e livres de ruído bloqueante.
- Entregáveis técnicos:
- Checklist determinístico de isolamento para containers efêmeros (rede restrita a alvos locais, credenciais descartáveis de seed, teardown garantido mesmo em falha).
- Arquivo versionado de baseline/supressão do OWASP ZAP com justificativa e data de expiração (`<= 90 dias`), auditado pelo `Neo`.
- Gate / Critério de aceite: Execução de `validar-estabilidade` + pentest reproduzível com zero vazamento de estado entre execuções e taxa controlada de falsos positivos.

#### INC-07 — Gate Bloqueante de `validar_evals` com Diagnóstico Acionável (`RF14`)

- Endereça: `A2`, `A3` | Prioridade: P0 (Crítica)
- Objetivo: Impedir que mudanças em prompts, skills, playbooks ou troca de modelo degradem segurança, precisão ou custo sem detecção.
- Entregáveis técnicos:
- Comparação automática contra `linha_base` medindo: taxa de aprovação de gates de segurança, taxa de sucesso funcional, consumo médio de tokens e distribuição de causas raiz.
- Regra de bloqueio de release em regressão crítica de segurança ou queda significativa na suíte de regressão.
- Gate / Critério de aceite: Relatório comparável gerado em CI antes de fechar tag, indicando explicitamente se eventual queda se concentra em contexto, skill ou modelo.

### Marco `v2.0.0` — Autonomia Ponta a Ponta (Kanban + Proxy MCP)

#### INC-08 — Fechamento do Ciclo Kanban (Plane/GitHub) com Trace Unificado no Puck IA

- Endereça: `A2` | Prioridade: P1 (Alta)
- Objetivo: Conectar movimentação de cards, execução autônoma, pentest, estabilização e auditoria de custo em um único identificador de rastreabilidade.
- Entregáveis técnicos:
- Propagação obrigatória do `card_id` (Plane) desde `descoberta.json` até o PR (GitHub), trace `.puck/traces/<card-id>.jsonl` e job na proxy MCP do Puck IA.
- Link automático no card do Kanban para o resumo de gates, custo de tokens e diagnóstico de falhas da entrega.
- Gate / Critério de aceite: É possível auditar qualquer entrega de ponta a ponta (PRD → Card → Commits/PR → Traces → Gates → Pentest → Evals) a partir de um único ID.

## 6. Referência Técnica: Esquema de Trace Causal e Matriz de Decisão

Para responder objetivamente "por que o agente gerou aquela saída e qual alavanca corrigir?", o trace mínimo recomendado por etapa é:

### Matriz de Decisão a partir dos Traces + Evals

| Padrão Observado nos Traces | Causa Raiz Provável | Ação Corretiva Recomendada |
| --- | --- | --- |
| Arquivo ou regra necessária não aparece em arquivos_contexto | Contexto incompleto (CTX_MISSING) | Ajustar refinar-tarefa, ai-memory-retrieval ou ficha de delegação para exigir leitura prévia do artefato. |
| tokens_in alto + múltiplas skills não usadas em skills_carregadas | Ruído de contexto / roteamento (CTX_NOISE / SKILL_ROUTING) | Podar/fundir skills sobrepostas e refinar critérios de roteamento do Oráculo. |
| Contexto correto, mas erro recorrente no mesmo padrão técnico | Lacuna de instrução (SKILL_RULE_GAP) | Criar ou refinar skill/playbook específico ou converter a regra em validador/hook determinístico. |
| Falha apenas em problemas multi-etapa complexos com esforco: low/medium | Profundidade de raciocínio (REASONING_DEPTH) | Aplicar técnica de decomposição/planejamento prévio ou elevar esforco na etapa crítica. |
| Falha persiste mesmo com contexto limpo, skill validada e esforço alto | Limite do modelo (MODEL_CAPABILITY) | Alterar rota de modelo para a etapa (via Oráculo ou proxy MCP) e validar ganho nos evals. |

## 7. Escopo e Limitações desta Inspeção

- Verificado diretamente: Página principal do repositório, estrutura de diretórios (`agents/`, `clientes/`, `docs/`, `infra/`, `manutencao/`, `.puck/`, `.github/`), `README.md`, `CHANGELOG.md`, `docs/roadmap.md`, `docs/plano-fluxo-puck-ia.md`, `docs/guias/ci-e-pentest.md`, `agents/fluxos/desenvolvimento.json`, `agents/agentes/oraculo.md` e `agents/skills/rodar-evals/SKILL.md`.
- Não inspecionado em código-fonte completo: Busca global de código no GitHub (exigiu autenticação), histórico completo em `/commits/main`, implementação interna individual de todos os scripts em `agents/scripts/`, `manutencao/`, workflows de `.github/` e das 43 skills.

## Complemento ao roadmap · perfis opcionais por área

As quatro áreas abaixo são hipóteses de expansão. O primeiro piloto de cada área reaproveita os papéis e skills existentes. Avaliar novas skills e MCPs a partir de lacunas observadas nos pilotos, após a instrumentação e a revisão do catálogo de INC-01 e INC-02. A referência de cliente, as permissões e a disponibilidade de cada integração fazem parte da validação de INC-05. As propostas não definem uma versão de lançamento.

| Área | MCPs e integrações a avaliar | Papéis existentes | Hipótese de skill | Critério de aceite do piloto |
| --- | --- | --- | --- | --- |
| Jogos | GitHub para issues e PRs. Integração com o editor da engine escolhida, se houver suporte | Zima Blue para experiência, Severino para implementação, Patrick Jane para QA | Validar loop de jogo | Entregar uma fase jogável com build reproduzível e registrar resultados de playtest para um objetivo definido |
| Marketing | Canva ou Figma para criativos. Analytics com acesso de leitura para medir resultados | Sherlock para público e objetivo, Tyrion para conteúdo, Zima Blue para criativos | Preparar campanha | Produzir briefing, duas variantes rastreáveis e um plano de medição para revisão humana |
| Mobile | Figma para design, GitHub para desenvolvimento e integração com simulador ou emulador | Zima Blue para interface, Severino para implementação, Patrick Jane para QA | Validar jornada mobile | Executar uma jornada em simulador ou emulador e registrar evidências de navegação, acessibilidade e comportamento sem conexão |
| Agentes de IA | GitHub para versionamento, memória com escopo por projeto e proxy MCP do Puck IA | Oráculo para roteamento, Yoda para arquitetura, Spock para custo, Neo para permissões | Avaliar agente | Comparar duas configurações com casos de regressão versionados e relatar qualidade, tokens, latência e uso autorizado de ferramentas |

Em cada piloto, registrar a tarefa, o custo, o resultado e a lacuna observada. Usar esses dados para decidir se vale formalizar o perfil, propor uma skill ou manter o fluxo existente.

### Agentes, MCPs e skills candidatos para Jogos e Marketing

| Perfil | Agente candidato | Responsabilidade | Skills candidatas | MCPs candidatos |
| --- | --- | --- | --- | --- |
| Jogos | **Artista Técnico 3D** | Definir orçamento de polígonos e texturas, escolher níveis de detalhe e avaliar se o asset está pronto para a engine. Trabalha com Zima Blue na direção visual e com Severino na integração. | `revisar-asset-3d`, `validar-importacao-na-engine`, `otimizar-asset-3d` | MCP para a ferramenta de modelagem (por exemplo, Blender) para consultar geometria e materiais. MCP para o editor da engine escolhida para ler configurações de importação e verificar o asset no projeto. Avaliar a disponibilidade e o controle de permissões de cada integração. |
| Marketing | **Estrategista de Marketing** | Definir público, posicionamento, canal e indicador de sucesso. Interpretar resultados e propor o próximo experimento. Trabalha com Tyrion no texto e com Zima Blue nos criativos. | `preparar-campanha`, `planejar-teste-ab`, `analisar-campanha` | MCP do Canva ou do Figma para prototipar e revisar criativos. MCP de analytics para consultar métricas agregadas em modo de leitura. |

- **Piloto de Jogos.** Usar um asset representativo para medir polígonos, texturas e níveis de detalhe. Registrar a importação na engine e comparar as métricas antes e depois de uma otimização.
- **Piloto de Marketing.** Produzir um briefing, duas variantes e um plano de teste A/B com métrica primária. Usar dados de exemplo ou métricas agregadas para demonstrar como os resultados orientariam o próximo experimento.
- **Critério para formalizar um papel.** O piloto inicial reaproveita os agentes atuais. Considerar um agente próprio quando houver decisões recorrentes que precisem de um responsável claro e os resultados do piloto mostrarem ganho de qualidade, custo ou retrabalho. Registrar quais skills e MCPs foram de fato necessários.

### Pesquisa complementar de agentes, skills e MCPs

Comparação com o [catálogo do Puck no commit analisado](https://github.com/mclovin137/Puck/tree/2ad72d307e8792d827ab9a79b9b954c3def65d2a/agents) e com a documentação dos fornecedores. As integrações são candidatas. Confirmar permissões, disponibilidade e compatibilidade com Claude Code e Codex no piloto.

| Papel | Decisão ou responsabilidade | Skills a avaliar | Encaminhamento |
| --- | --- | --- | --- |
| **Artista Técnico 3D** | Define orçamento de polígonos e texturas, níveis de detalhe e critérios de importação. | `revisar-asset-3d`, `validar-importacao-na-engine`, `otimizar-asset-3d` | Priorizar o piloto com Zima Blue e Severino e medir a contribuição de um especialista. |
| **Estrategista de Marketing** | Define público, posicionamento, canal, métrica principal e próximo experimento. | `preparar-campanha`, `planejar-teste-ab`, `analisar-campanha`, `validar-instrumentacao-de-campanha` para conferir UTMs e eventos. | Priorizar o piloto com Sherlock, Tyrion e Zima Blue. |
| **Game Designer de Sistemas** | Decide regras, progressão, dificuldade e balanceamento com base em playtests. | `planejar-playtest` e `balancear-progressao`, inicialmente como etapas de `validar-loop-de-jogo`. | Próximo candidato a papel próprio caso regras e progressão exijam decisões recorrentes. |
| **Especialista em Qualidade Mobile** | Define cobertura de aparelhos e versões e indica falhas de acessibilidade, perda de conexão e retomada que bloqueiam a entrega. | `validar-jornada-mobile` e `validar-ciclo-de-vida-mobile`. | Pilotar com Patrick Jane e Jarvis. Reavaliar um papel próprio conforme a demanda de cobertura Android e iOS. |
| **Curador de Evals de Agentes** | Seleciona falhas para a regressão, define rubricas e indica resultados que exigem investigação antes de trocar modelo, prompt ou ferramenta. | Evoluir `rodar-evals` com casos de regressão e verificações de chamadas de ferramentas. | Pilotar com Patrick Jane, Spock e Yoda. Reavaliar quando houver casos e rubricas compartilhados entre projetos. |

| Integração | Tipo e uso no piloto |
| --- | --- |
| Unity, se for a engine do piloto | **MCP oficial via Unity CLI** para inspecionar a cena e verificar a importação no editor. Usar a CLI para repetir a checagem no build e na CI. A Unity documenta a substituição do antigo servidor embutido por `unity mcp`. [Documentação da Unity](https://docs.unity.com/en-us/unity-cli/replace-mcp-server-unity-cli) |
| Blender e Khronos | **MCP comunitário para Blender** para interagir com a cena quando isso for necessário. **glTF Validator** como ferramenta de validação do arquivo exportado. Começar pelo arquivo e comparar os resultados antes e depois da otimização. [Projeto do MCP](https://github.com/ahujasid/mcp-for-blender) · [Validador da Khronos](https://github.com/KhronosGroup/glTF-Validator) |
| Canva, Figma e Google Analytics | **MCPs oficiais**. Escolher Canva ou Figma conforme onde estão os criativos. Usar Analytics em modo de leitura para consultar métricas agregadas e conferir os eventos do experimento. [Canva](https://www.canva.dev/docs/apps/mcp/) · [Figma](https://developers.figma.com/docs/figma-mcp-server/) · [Google Analytics](https://developers.google.com/analytics/devguides/MCP) |
| Sentry e ferramentas mobile | **MCP do Sentry** com escopo de projeto para consultar crashes e desempenho quando houver dados do app piloto. **CLI e emulador oficiais do Android** para reproduzir a jornada e vincular a evidência ao card. [Sentry](https://mcp.sentry.dev/) · [Android Developers](https://developer.android.com/tools) |
| Proxy Puck IA e Promptfoo | **Proxy MCP prevista no Puck IA** para as ferramentas. **Promptfoo como executor externo de evals** para comparar o resultado e a sequência de chamadas em casos repetíveis a partir de dados sanitizados. [Documentação do Promptfoo](https://www.promptfoo.dev/docs/providers/openai-agents/) |

**Ordem sugerida.** Definir com `rodar-evals` e o trace do Puck como medir os pilotos. Em seguida, acompanhar um asset 3D da modelagem até a engine e uma campanha do briefing à leitura dos resultados. Usar os playtests para decidir se Game Designer de Sistemas deve virar um papel próprio.
