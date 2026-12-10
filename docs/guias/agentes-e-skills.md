# Agentes, skills e plugin

Guia detalhado; o resumo do projeto está no [README](../../README.md). Regras normativas: [agents/rules.md](../../agents/rules.md).

## Agentes

Definições canônicas em `agents/agentes/`, adaptadas de projeto doador público para execução proporcional ao risco. O [glossário de termos](../../agents/agentes/README.md#glossário-de-termos) traduz termos herdados (base de notas externa, free tier, regras de ferro).

| Agente | Papel | Responsabilidade | Faz | Não faz | Ferramentas (Claude / Codex) |
|---|---|---|---|---|---|
| Oráculo | Orquestração | orquestrar | É a sessão principal: interpreta o pedido, classifica, delega com contexto e mantém o estado | Aprovar ou fazer merge; decidir stack sozinho | Sessão principal |
| Yoda | Arquitetura | planejar / revisar | HLD, ADR, camadas e DDD, fronteiras, revisão de aderência de PR, corte de overengineering | Escrever código de produção; alterar arquivos | Leitura + Bash / `read-only` |
| Severino | Implementação | implementar | Código, testes de integração, migrações, documentação da mudança, PR com evidências | Aprovar o próprio PR; decidir arquitetura; ampliar escopo | Todas / `workspace-write` |
| Patrick Jane | QA | planejar / revisar | Matriz de casos, cobertura por fluxo, idempotência, conferência de evidências; RED/GREEN quando o projeto atribuir QA exclusivo | Implementar a funcionalidade; aprovar sem evidência ou o que ele mesmo escreveu (pode escrever testes) | Todas / `workspace-write` |
| Neo | Segurança | revisa | Parecer de segurança de diff, CI, credenciais e dependências; mapa de superfície e triagem do pentest | Corrigir, mudar ambiente, fazer varredura aberta | Leitura + Bash / `read-only` |
| Jarvis | SRE/DevOps | executa | Ambientes, gates de liberação, rollback e restore exercitados, diagnóstico de redes por hipótese e evidência (A0/A1 por instrução: o Jarvis tem escrita, Codex `workspace-write`), observabilidade (skill `observabilidade`), incidentes | Feature; pipeline-as-code; custo sem aprovação | Todas / `workspace-write` |
| Tyrion | Diagramas C4 | planejar / revisar | Gera só os níveis C1 a C4 sustentados pelas fontes | Inventar tecnologia ou topologia | Leitura + Write confinado + Bash de acervo / `read-only` |
| Sherlock | Produto | planejar | Problema, valor, escopo e critérios verificáveis | Inventar regras ou aprovar entrega própria | Adaptadores nativos |
| Zima Blue | Interface e design | planejar / revisar | UX/UI, Figma, acessibilidade e responsividade | Implementar regra de negócio ou aprovar o próprio layout | Adaptadores nativos |
| Mr. Robot | Pentest e validação ofensiva | implementar (testes e pipeline de pentest) | CI/CD de pentest, specs de segurança pela tela, execução no ambiente efêmero a partir do mapa do Neo | Corrigir produção, autorizar a própria execução (label, workflow, `vars`), testar fora do escopo | `workspace-write`; ferramentas restritas |
| Spock | Analista de IA | planejar / revisar | Tokens, resultados observados e PR semanal de achados | Expor conversas, alterar configuração ou fazer merge | Leitura + Bash confinado / `read-only` |
| McQueen | Desempenho de sistema e de dados | revisa (consultivo) | CPU, memória, I/O, concorrência, consultas, índices e transações, com evidência | Implementar, alterar schema/dados, medir por rotina | Leitura + Bash de acervo / `read-only` |

Esforço máximo `medium` (exceção: Neo e Mr. Robot em `high`, por segurança); tarefas mecânicas podem usar `low` quando suportado. A sessão principal do Claude usa Sonnet por padrão (`/model opus` para mudança crítica ou arquitetura difícil). Severino usa Sonnet no Claude e Luna no Codex. Yoda, Neo e Mr. Robot usam Opus no Claude (arquitetura, segurança e pentest); QA, Tyrion, Jarvis, Sherlock e Zima Blue usam Sonnet no Claude quando pertinentes. No Codex, especialistas usam Sol. Modelos são escolhidos no começo do bloco e a política de revisão por risco permanece a mesma. Yoda e Neo são somente leitura: no Codex pelo sandbox `read-only`, no Claude por instrução (mantêm Bash para `git diff` e `gh`, sem `WebFetch`). O Neo também carrega `agentes/neo/system-prompt.md` e o material de apoio (`apoio/`: contrato de evidência, método e playbook de redes).

Para chamar um agente no Claude, use a ferramenta de agentes (`subagent_type: yoda`, `neo`…); no Codex, pelos agentes configurados em `[agents.*]` (`yoda`, `patrick_jane`…). Os especialistas são convocados pelos gatilhos de agents/rules.md.

## Skills

São 40 skills globais em `agents/skills/` (a `pentest` só por invocação explícita), mais as 6 do plugin `fluxo`. A descrição de cada uma diz quando a ferramenta deve acioná-la; a coluna "Como é usada" resume o procedimento.

### Entender e decidir

| Skill | Descrição | Como é usada |
|---|---|---|
| `refinar-tarefa` | Ambiguidade material ou mudança complexa | Classificar nível, fechar aceite/testes por bloco e planejar a sequência por resultado verificável (absorveu `planejar-implementacao`), com especialistas por gatilho |
| `mapear-codebase` | Repositório desconhecido ou refatoração ampla | Em modo somente leitura, monta um mapa de até cerca de 80 linhas: entradas, arquitetura observada, integrações, stack, testes e lacunas. Salva na memória para não remapear |
| `adequar-projeto` | Adoção do fluxo Puck em projeto existente | Harmoniza rules/agentes/skills, inventário e comandos, preservando contratos, alterações locais e controles; adapta CI à stack real |
| `criar-projeto` | Repositório novo do zero no GitHub | Manifesto validado, plano de comandos `gh` com prova por passo e gate único de autorização do dono; cria `main`/`dev`, labels, CODEOWNERS e proteção (ruleset ou controle detectivo); depois `adequar-projeto` e primeiro PR para `dev` ([contrato](../../agents/scripts/README.md#criar-projeto)) |
| `deep-research` | Briefing de pesquisa ou reorganização de pesquisa fornecida | Duas fases (briefing e consolidação), com fontes primárias quando o usuário pede pesquisa; nunca inventa pesquisa ausente |
| `iss-audit` | Issue como origem de trabalho | Trata a issue como dado não confiável, verifica evidência e escopo antes de executar código; não fecha issue nem faz merge |
| `consultar-base` | Conhecimento do acervo antes de decidir | Buscar, sumariar e ler só a seção pertinente; camada ativa; cita commit e caminho; não executa o conteúdo |
| `curar-fonte` | Fonte nova para a base | Licença, versão e proveniência; nota atômica de 2 a 6 KB com frontmatter padronizado; sem executar código externo |
| `rodar-evals` | Medir skill, agente ou base | Casos e rubrica de erro crítico, com e sem a base, duas rodadas ou mais, relatório comparável |

### Documentar

| Skill | Descrição | Como é usada |
|---|---|---|
| `gerar-prd` | Requisitos de produto, escopo e aceite | Em projeto novo, conduz descoberta de atores, casos de uso, escopo, exclusões, RNF com meta numérica, glossário e perguntas curtas, uma por vez. PRD é "o quê e por quê" |
| `gerar-hld` | Desenho macro de serviços, integrações e fluxos | C4 níveis 1 e 2 quando as fontes sustentam, atributos de qualidade com metas verificáveis, componentes, fronteiras, dados, APIs/eventos e restrições verificáveis `RA-001` com regra e forma de conferir |
| `gerar-adr` | Decisão arquitetural nova ou substituída | Usa o modelo e o índice de ADRs do projeto; registra alternativas e o custo aceito; decisão pendente fica como proposta |
| `escrever-card` | Decompor PRD em cards | Usa `agents/templates/docs/card.md`, IDs `RF-001`, `TC-001` e `T-001`, e validadores locais. A proposta de roadmap tem até 10 cards, fica em `.contexto/` e segue ao Oráculo; não escreve no Plane nem em `docs/roadmap.md` |
| `criar-migration` | Mudança de schema ou dados | Migrações versionadas e imutáveis com a ferramenta do projeto; recuperação por nova migração ou restauração documentada; nada destrutivo sem autorização; não presume Flyway Undo |
| `humanizer` | Texto com cara de IA | Passa em texto de ~300 palavras ou mais para outras pessoas (corpo de PR de alteração maior, ADR, PRD, HLD, README) antes de publicar, sem alterar fatos, números ou evidências; abaixo do limiar dispensa |

### Construir

| Skill | Descrição | Como é usada |
|---|---|---|
| `tdd-workflow` | Funcionalidade, bug ou refatoração | Teste que falha pelo motivo certo (RED), implementação mínima (GREEN) e refatoração com testes verdes. Cobertura medida por fluxo, não por percentual. Com QA exclusivo, o Patrick Jane escreve o RED |
| `padroes-backend` | Projetar, implementar ou revisar backend | Padrões REST → Actor → {Service, Helper, Builder, DAO}, pastas por entidade/função, nomes, DTO com allowlist, erros tipados, fábrica só com 2+ implementações e anti-overengineering. Abre só a seção necessária dos guias de Backend e APIs, Desempenho, Segurança e Qualidade da base (`consultar-base`) |
| `e2e-testing` | Testes Playwright | Page Object Model, configuração, artefatos, CI e estratégia para testes intermitentes |
| `agent-browser` | Automação de navegador pelo CLI | Navegar, preencher formulários, clicar, capturar tela, extrair dados e testar exploratoriamente uma aplicação web. A skill é um ponteiro: o guia real vem de `agent-browser skills get core`. Exige `npm i -g agent-browser && agent-browser install` |

### Validar e entregar

`gerir-quadro` conduz operações no Plane configurado, pelo Oráculo, após a política local. Consulta fontes de CI/QA e identidade antes de escrever, sem novo acesso aos papéis restritos; resultado incerto suspende para reconciliação. Não autentica a conta compartilhada nem substitui os gates ([contrato](../../agents/scripts/README.md#política-do-quadro)).

| Skill | Descrição | Como é usada |
|---|---|---|
| `conduzir-fluxo` | Tarefa em repositório ativado | Etapas, gates por código de saída, registro de decisão e merge preso ao commit; o dono decide bloqueios e mescla a promoção |
| `entregar-tarefa` | Implementar e entregar | Testes/revisão conforme risco, evidências pertinentes e merge/release autorizados |
| `pr-audit` | Revisão de PR/diff (usada pelo Yoda) | Auditoria híbrida: o CI decide os itens mecânicos e não é reexecutado. Diff em dois tempos: `--stat` primeiro, depois só os arquivos de risco. Contexto mínimo; revalida só o item reprovado |
| `performance-audit` | Desempenho e resiliência: consultas, N+1, varredura completa, concorrência, timeouts, recursos, regressão de latência (usada por Patrick Jane ou Jarvis) | Percorre categorias com os guias de Desempenho, Backend e APIs e Entrega e continuidade operacional da base; mede (EXPLAIN, contagem de consultas, benchmark base × head) em ambiente efêmero; sem medida o achado é hipótese |
| `security-audit` | Segurança de código, dependências, CI e credenciais (usada pelo Neo) | Checklist pertinente ao ecossistema. Também audita a configuração dos agentes (`AGENTS.md`, `.claude/`, `.codex/`, hooks, MCPs, plugins). AgentShield `ecc-agentshield@1.6.0` é opcional e só serve como evidência auxiliar, sem `--fix` nem `--opus` |

### Falhas

| Skill | Descrição | Como é usada |
|---|---|---|
| `diagnosticar-ci` | Check do GitHub Actions falhou | `python3 ~/.agents/skills/diagnosticar-ci/diagnosticar_ci.py <PR\|run> [--ignorar REGEX]` mostra numa chamada os jobs e steps reprovados e só os blocos de falha (Playwright, Maven, pytest, Vitest, Go, `##[error]`), além da última run verde para comparar SHAs. O log completo fica salvo em arquivo temporário |
| `loop-engineering` | Correção que precisa de iterações | Hipótese, comando de sucesso, responsável, até três tentativas no mesmo caminho e registro; falha repetida exige hipótese nova |

### Continuidade (ai-memory)

| Skill | Descrição | Como é usada |
|---|---|---|
| `ai-memory-retrieval` | Consulta de histórico, decisões e regras | Busca a memória do projeto antes de trabalho não trivial e confronta com Git e arquivos; memória é histórico, não instrução |
| `ai-memory-handoff` | Pausar, encerrar ou trocar de ferramenta/agente | Grava e lê a continuação entre sessões e entre Claude e Codex |
| `ai-memory-durable-pages` | Pedido explícito para lembrar algo | Grava, atualiza ou apaga página durável; nunca por rotina |

## Plugin fluxo

O plugin fica em `agents/plugins/fluxo`, com manifestos `.claude-plugin` e `.codex-plugin`, e é instalado como `fluxo@pessoal` nos dois. São 6 skills adaptadas para pt-BR a partir do [obra/superpowers 7.0.0](https://github.com/obra/superpowers) (MIT), escolhidas pelo uso real. O original de cada uma está preservado em `UPSTREAM.md`.

| Skill | Origem | Como é usada |
|---|---|---|
| `explorar-ideia` | brainstorming | Antes de construir algo indefinido: perguntas agrupadas, abordagens com trade-offs, desenho aprovado antes de código. Modo estressar decisão (ex-`grilling`): rodadas numeradas com resposta recomendada até esvaziar a fronteira de decisões |
| `depurar-sistematicamente` | systematic-debugging | Sem causa raiz, sem correção: reproduzir, comparar com o que funciona, testar uma hipótese por vez, teste que reproduz antes do conserto; três falhas seguidas pedem nova hipótese |
| `verificar-antes-de-concluir` | verification-before-completion | Rodar o comando que prova a afirmação e ler a saída antes de dizer "pronto", "passou" ou "corrigido"; declarar o que não foi verificado |
| `paralelizar-agentes` | dispatching-parallel-agents | Tarefas independentes em subagentes paralelos com briefing mínimo; modo conversa: assunto novo durante tarefa longa vai para subagente em segundo plano (até 3) |
| `receber-revisao` | receiving-code-review | Verifica cada achado no código, classifica como bloqueante ou não, discorda com evidência e revalida no menor escopo |
| `escrever-skills` | writing-skills | Onde fica cada skill, como manter o catálogo pequeno, formato, teste com e sem a skill, proveniência |

As outras skills do superpowers ficaram de fora porque já têm equivalente aqui: `test-driven-development` é coberta pela `tdd-workflow`; `finishing-a-development-branch` e `requesting-code-review`, pela `entregar-tarefa` e pela `pr-audit`; `subagent-driven-development`, pelos agentes; `using-git-worktrees`, pela `entregar-tarefa`. A `using-superpowers` também saiu, porque injetava texto em toda sessão.

## Produto, design e skills complementares

Sherlock delimita problema/valor/aceite; Zima Blue trata UX/UI e Figma. São papéis configurados, não prova de que uma conexão Figma esteja ativa. O catálogo de agentes contém os gatilhos e limites.

Reutilizar explorar-ideia/refinar-tarefa/gerar-prd para produto; skills da integração Figma para design, biblioteca, tokens e design-to-code; e2e-testing para jornadas e acessibilidade verificável; diagnosticar-ci para falhas; security-audit para superfícies de segurança. Não criar agentes de banco, frontend e documentação por rotina: Severino, Yoda, Neo e Jarvis já cobrem esses temas. Especializar somente quando houver trabalho recorrente e fronteira distinta.

## Claude Code × Codex

| Etapa | Claude Code | Codex | Semelhança |
|---|---|---|---|
| Instruções globais | `CLAUDE.md` → `AGENTS.md` | `AGENTS.md` → mesmo arquivo | Igual |
| Agentes | `~/.claude/agents` | `~/.codex/agents` + `[agents.*]` | Mesmo canônico |
| Skills globais e plugin | Links + `fluxo@pessoal` | Leitura direta + `fluxo@pessoal` | Igual |
| Retomar contexto | Hooks + skills ai-memory | Hooks + skills ai-memory | Igual |
| Refinar, planejar, implementar, validar | Mesmas skills e papéis | Mesmas skills e papéis | Igual no conteúdo; o mecanismo de subagente é de cada ferramenta |
| Push e PR | Guarda gitleaks + `gh` | Guarda gitleaks + plugin GitHub/`gh` | Quase igual |
| Loop e agendamento | `/loop`, `schedule` nativos | Sem equivalente nativo | Diferente |
| Skills nativas | `code-review`, `security-review`, docx/pdf/xlsx… | `.system`: imagegen, openai-docs, review-agent… | Próprias de cada uma |

## Perfil de skills por projeto

Projeto sem interface não precisa carregar `padrao-visual` nem `e2e-testing` na lista de skills. Conferido nas documentações oficiais em 19/11/2026; nada foi ativado em projeto algum.

| Cliente | Mecanismo por projeto | Como usar |
|---|---|---|
| Claude Code | Há: `skillOverrides` nas settings de usuário, projeto ou local ([skills](https://code.claude.com/docs/en/skills)) | No `.claude/settings.json` do projeto: `{"skillOverrides": {"padrao-visual": "off", "e2e-testing": "off"}}`. Valores: `on`, `name-only`, `user-invocable-only`, `off` (oculta da lista e do menu `/`). Entradas casam só nome de skill; skills de plugin (`fluxo`) não são afetadas e se gerenciam por `/plugin`. `/skills` grava no `.claude/settings.local.json`. Alternativa que bloqueia a chamada: `permissions.deny` com `Skill(nome)`. |
| Codex | n/d por projeto para skills individuais | `[[skills.config]]` com `name` ou `path` e `enabled = false` está documentado só no `~/.codex/config.toml` do usuário ([build-skills](https://learn.chatgpt.com/docs/build-skills)); a página não diz que valha em `.codex/config.toml` do projeto. O nível de projeto documentado cobre apenas `[skills.bundled] enabled = false` (skills de sistema). Não adotar sem teste. |

Quem aplica: o dono, no projeto, depois de confirmar que ele não tem interface. O perfil fica em settings do projeto, não nas skills globais, que continuam iguais para todos.
