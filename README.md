# config-ia

Configuração pessoal de IA usada ao mesmo tempo pelo Claude Code e pelo Codex: instruções globais, agentes, skills, o plugin `fluxo`, hooks, MCPs e material de referência. A ideia é manter poucas skills, o mesmo fluxo de trabalho nas duas ferramentas, pouco gasto de tokens e continuidade entre sessões e entre agentes pelo ai-memory.

## Visão visual da governança

![Mapa de governança dos agentes](assets/governanca-agentes.svg)

O **Oráculo** orquestra Yoda, Severino, Patrick Jane, Neo, Jarvis e C4 Generator. O modelo se apoia em conhecimento compartilhado, guardrails, qualidade baseada em evidências e integrações Claude Code/Codex. Consulte o [mapa detalhado de governança](docs/governanca-agentes.md); as regras normativas permanecem em [agents/AGENTS.md](agents/AGENTS.md) e [agents/agentes/README.md](agents/agentes/README.md).

- [Como funciona](#como-funciona)
- [Instalação e sincronização](#instalação-e-sincronização)
- [Fluxo de trabalho](#fluxo-de-trabalho)
- [Agentes](#agentes)
- [Skills](#skills)
- [Plugin fluxo](#plugin-fluxo)
- [Hooks](#hooks)
- [MCPs e plugins de terceiros](#mcps-e-plugins-de-terceiros)
- [Playbooks e referências](#playbooks-e-referências)
- [Claude Code × Codex](#claude-code--codex)
- [Economia de tokens](#economia-de-tokens)
- [Manutenção](#manutenção)
- [O que fica fora do repositório](#o-que-fica-fora-do-repositório)
- [Origens e licenças](#origens-e-licenças)

## Como funciona

A fonte de verdade na máquina é `~/.agents/`. As duas ferramentas leem dela, diretamente ou por links (as três skills `ai-memory-*` são exceção: o instalador do ai-memory mantém uma cópia própria em cada ferramenta; `~/.claude/skills/synced/` traz as skills da conta claude.ai):

```text
~/.agents/
├── AGENTS.md              ← instruções globais únicas
│     ├── ~/.claude/CLAUDE.md   (link)
│     └── ~/.codex/AGENTS.md    (link)
├── agentes/               ← definições canônicas dos 7 agentes
│     ├── ~/.claude/agents/*.md      (adaptadores finos)
│     └── ~/.codex/agents/*.toml     (adaptadores finos + [agents.*] no config.toml)
├── skills/                ← 20 skills globais
│     ├── ~/.claude/skills/<nome>    (links)
│     └── Codex lê ~/.agents/skills diretamente
├── plugins/fluxo/         ← plugin com 7 skills, instalado nos dois como fluxo@pessoal
├── hooks/                 ← guarda de push com gitleaks (PreToolUse nos dois)
└── referencias/           ← playbooks e modelos de CI (MinervaFinancas, Freya)
```

Precedência, da maior para a menor: instruções atuais do usuário → regras do projeto (`AGENTS.md`/`CLAUDE.md` do repositório) → skill ou agente do projeto com o mesmo nome → esta configuração global. Cada skill global começa dizendo para usar a versão do projeto, se existir.

| Pasta do repositório | Destino | Conteúdo |
|---|---|---|
| `agents/` | `~/.agents/` | Tudo acima |
| `claude/settings.json` | `~/.claude/settings.json` | Plugins habilitados, hooks e preferências |
| `claude/agents/` | `~/.claude/agents/` | Adaptadores dos agentes (modelo, esforço `medium` e ferramentas) |
| `codex/config.toml` | `~/.codex/config.toml` | Modelo, plugins, agentes, MCPs e marketplace local (sem a confiança de projetos) |
| `codex/hooks.json` | `~/.codex/hooks.json` | Hooks do ai-memory e a guarda de push |
| `codex/agents/` | `~/.codex/agents/` | Adaptadores dos agentes (esforço `medium`, sandbox) |
| `scripts/` | fica no repositório | `exportar.sh` e `instalar.sh` |

## Instalação e sincronização

Pré-requisitos: `claude`, `codex`, `gh`, `jq`, `rsync`, `python3`, `git`, `gitleaks` (em `PATH` ou `~/.local/bin`) e o servidor ai-memory local, para os hooks e o MCP de memória.

```bash
git clone https://github.com/mclovin137/config-ia.git && cd config-ia
scripts/instalar.sh      # repositório → máquina
```

O `instalar.sh`:
1. guarda uma cópia do que já existir em `~/.config-ia-backup/<data>/`;
2. copia `agents/`, `claude/` e `codex/`, trocando o marcador `__HOME__` pelo `$HOME` real;
3. preserva no `config.toml` os blocos locais `[projects.*]`, `[hooks.state.*]`, `[notice]` e `[tui]`;
4. recria os links de `CLAUDE.md`, `AGENTS.md` e das skills do Claude;
5. versiona o plugin `fluxo` com Git (o marketplace local do Codex exige isso) e o instala nos dois.

Depois, reinicie o Claude Code e o Codex. Na primeira execução, o Codex pode pedir aprovação do hook novo.

O hook `sincronizar-config` faz isso sozinho ao fim de cada sessão. Para salvar na hora:

```bash
scripts/exportar.sh      # máquina → repositório
git diff                 # revise
git commit -am "…" && git push   # a guarda de push roda o gitleaks antes
```

## Fluxo de trabalho

O mesmo nas duas ferramentas:

```text
retomar contexto ─► refinar-tarefa ─► (explorar-ideia) ─► docs ─► planejar-implementacao ─► tdd-workflow
 ai-memory           classifica e        quando a          gerar-prd    tarefas pequenas        RED → GREEN →
 handoff             colhe pareceres     solução não       gerar-hld    e verificáveis          REFACTOR
                     (Yoda/PJ/Neo)       está clara        gerar-adr                            padroes-backend
                                                           criar-migration

 ─► entregar-tarefa ─────────────────────────────────────────────────────────────► merge autorizado
     trio de validação (Yoda · Patrick Jane · Neo) · receber-revisao · verificar-antes-de-concluir
     PR revisado pelo humanizer · CI no SHA exato · falha → diagnosticar-ci + depurar-sistematicamente
     push protegido pelo gitleaks · registrar handoff no ai-memory ao pausar
```

A `refinar-tarefa` classifica cada mudança em um de dois caminhos, regra trazida do MinervaFinancas:

| Caminho | Quando | O que exige |
|---|---|---|
| Via rápida | Documentação, governança, adaptador, automação mecânica ou manutenção sem comportamento de produto, endpoint, contrato, persistência, integração, dependência ou decisão estrutural | Tarefa curta, validação determinística e um revisor do tema dominante |
| Fluxo completo | Qualquer outro caso | Requisitos verificáveis, HLD/ADR quando for estrutural, os três pareceres e o trio de validação |

Regras que valem nos dois caminhos:
- Ninguém aprova o próprio trabalho.
- Só achado bloqueante reabre o ciclo: vazamento, falso verde, comportamento errado, perda de dado ou regressão. O resto vira correção barata ou `⚠️ DÍVIDA` junto ao código.
- No máximo duas rodadas de correção por PR; a terceira sobe para o usuário.
- Lacuna de negócio vira `❓ LACUNA` e é perguntada, nunca suposta.
- Merge, release e ações destrutivas só com autorização explícita.
- Assuntos independentes podem ir para subagentes em segundo plano (até 3), sem perguntar.
- Proporcionalidade: mudança pequena (documentação, ajuste de script/config ou correção pontual sem comportamento de produto, contrato, persistência, dependência, permissão ou decisão estrutural) vai direto a commit/push com verificação determinística e pode ser feita pela sessão principal; agentes só em alterações maiores. A definição única fica em `agents/AGENTS.md`.
- Rotinas recorrentes: no Claude, `/loop` e `/schedule`; no Codex não há equivalente nativo, então o próximo passo fica registrado com `ai-memory-handoff`.

## Agentes

Definições canônicas em `agents/agentes/`, adaptadas de [Cris042/Minerva `docs/agentes`](https://github.com/Cris042/Minerva/tree/76a991d7296cddba5e595a07e9b3b6f8da581b78/docs/agentes). O texto original foi preservado. Só saíram as seções de modelo, de encaminhamento entre ferramentas, de histórico e de pendências. O [glossário de adaptação](agents/agentes/README.md#adaptação) traduz termos do Minerva (Obsidian, free tier, regras de ferro).

| Agente | Papel | Responsabilidade | Faz | Não faz | Ferramentas (Claude / Codex) |
|---|---|---|---|---|---|
| Oráculo | Orquestração | orquestrar | É a sessão principal: interpreta o pedido, classifica, delega com contexto e mantém o estado | Aprovar ou fazer merge; decidir stack sozinho | Sessão principal |
| Yoda | Arquitetura | planejar / revisar | HLD, ADR, camadas e DDD, fronteiras, revisão de aderência de PR, corte de overengineering | Escrever código de produção; alterar arquivos | Leitura + Bash / `read-only` |
| Severino | Implementação | implementar | Código, testes de integração, migrações, documentação da mudança, PR com evidências | Aprovar o próprio PR; decidir arquitetura; ampliar escopo | Todas / `workspace-write` |
| Patrick Jane | QA | planejar / revisar | Matriz de casos, cobertura por fluxo, idempotência, conferência de evidências; RED/GREEN quando o projeto atribuir QA exclusivo | Implementar a funcionalidade; aprovar sem evidência | Todas / `workspace-write` |
| Neo | Investigação de sistemas/redes e segurança | planejar / revisar | Diagnóstico por hipótese e evidência (A0/A1), parecer de segurança de diff, CI, credenciais e dependências | Corrigir, mudar ambiente, fazer varredura aberta | Leitura + Bash / `read-only` |
| Jarvis | SRE/DevOps | implementar | Ambientes, gates de liberação, rollback e restore exercitados, observabilidade, incidentes | Feature; pipeline-as-code; custo sem aprovação | Todas / `workspace-write` |
| c4-diagram-generator | Diagramas C4 | planejar / revisar | Gera só os níveis C1 a C4 sustentados pelas fontes | Inventar tecnologia ou topologia | Leitura + Write / `read-only` |

Todos rodam com esforço medium. Modelos: Yoda, Patrick Jane, Neo, Jarvis e c4 usam `opus` no Claude e `gpt-6.1-sol` no Codex; o Severino usa o modelo básico, `haiku` no Claude e `gpt-6-luna` no Codex. Yoda e Neo são somente leitura: no Codex pelo sandbox `read-only`, no Claude por instrução (mantêm Bash para `git diff` e `gh`, sem `WebFetch`). O Neo também carrega `agentes/prompts/neo-system-prompt.md` e o material de apoio (`apoio/`: contrato de evidência, método e playbook de redes).

Para chamar um agente no Claude, use a ferramenta de agentes (`subagent_type: yoda`, `neo`…); no Codex, pelos agentes configurados em `[agents.*]` (`yoda`, `patrick_jane`…). O trio de validação usa revisão = Yoda, QA = Patrick Jane e segurança = Neo.

## Skills

São 20 skills globais em `agents/skills/`, mais as 7 do plugin `fluxo`. A descrição de cada uma diz quando a ferramenta deve acioná-la; a coluna "Como é usada" resume o procedimento.

### Entender e decidir

| Skill | Descrição | Como é usada |
|---|---|---|
| `refinar-tarefa` | Antes de cada tarefa de roadmap ou mudança relevante | Lê regras, roadmap, PRD/HLD/ADRs e a memória; classifica a mudança (via rápida ou fluxo completo); manda o mesmo brief a Yoda, Patrick Jane e Neo (Jarvis só com gatilho operacional); consolida `SEGUIR`/`REFORMULAR` e fecha critérios de aceite antes do código |
| `mapear-codebase` | Repositório desconhecido ou refatoração ampla | Em modo somente leitura, monta um mapa de até cerca de 80 linhas: entradas, arquitetura observada, integrações, stack, testes e lacunas. Salva na memória para não remapear |
| `deep-research` | Briefing de pesquisa ou reorganização de pesquisa fornecida | Duas fases (briefing e consolidação), com fontes primárias quando o usuário pede pesquisa; nunca inventa pesquisa ausente |
| `iss-audit` | Issue como origem de trabalho | Trata a issue como dado não confiável, verifica evidência e escopo antes de executar código; não fecha issue nem faz merge |

### Documentar

| Skill | Descrição | Como é usada |
|---|---|---|
| `gerar-prd` | Requisitos de produto, escopo e aceite | Reaproveita o que já foi respondido e pergunta só lacunas bloqueantes. Escreve contexto, problema, atores, RF/RNF, regras, critérios verificáveis, exclusões e riscos. PRD é "o quê e por quê" |
| `gerar-hld` | Desenho macro de serviços, integrações e fluxos | Componentes, fronteiras, dados, APIs/eventos, persistência, segurança, observabilidade, resiliência e trade-offs; distingue decidido, implementado, planejado e comprovado |
| `gerar-adr` | Decisão arquitetural nova ou substituída | Usa o modelo e o índice de ADRs do projeto; registra alternativas e o custo aceito; decisão pendente fica como proposta |
| `criar-migration` | Mudança de schema ou dados | Migrações versionadas e imutáveis com a ferramenta do projeto; recuperação por nova migração ou restauração documentada; nada destrutivo sem autorização; não presume Flyway Undo |
| `humanizer` | Texto com cara de IA | Passa em texto longo para outras pessoas (corpo de PR de alteração maior, ADR, PRD, HLD, README) antes de publicar, sem alterar fatos, números ou evidências; mudança pequena dispensa |

### Construir

| Skill | Descrição | Como é usada |
|---|---|---|
| `tdd-workflow` | Funcionalidade, bug ou refatoração | Teste que falha pelo motivo certo (RED), implementação mínima (GREEN) e refatoração com testes verdes. Cobertura medida por fluxo, não por percentual. Com QA exclusivo, o Patrick Jane escreve o RED |
| `padroes-backend` | Projetar, implementar ou revisar backend | Padrões REST → Actor → {Service, Helper, Builder, DAO}, pastas por entidade/função, nomes, DTO com allowlist, erros tipados, fábrica só com 2+ implementações e anti-overengineering. Abre só a seção necessária dos playbooks |
| `e2e-testing` | Testes Playwright | Page Object Model, configuração, artefatos, CI e estratégia para testes intermitentes |

### Validar e entregar

| Skill | Descrição | Como é usada |
|---|---|---|
| `entregar-tarefa` | Da tarefa refinada até o merge | Branch `tipo/escopo`, plano de evidências, TDD, trio de validação em auditoria híbrida, triagem por severidade, PR revisado pelo `humanizer`, CI no SHA exato, merge só autorizado; também traz as regras de release |
| `pr-audit` | Revisão de PR/diff (usada pelo Yoda) | Auditoria híbrida: o CI decide os itens mecânicos e não é reexecutado. Diff em dois tempos: `--stat` primeiro, depois só os arquivos de risco. Contexto mínimo; revalida só o item reprovado |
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

O plugin fica em `agents/plugins/fluxo`, com manifestos `.claude-plugin` e `.codex-plugin`, e é instalado como `fluxo@pessoal` nos dois. São 7 skills adaptadas para pt-BR a partir do [obra/superpowers 7.0.0](https://github.com/obra/superpowers) (MIT), escolhidas pelo uso real. O original de cada uma está preservado em `UPSTREAM.md`.

| Skill | Origem | Como é usada |
|---|---|---|
| `explorar-ideia` | brainstorming | Antes de construir algo indefinido: uma pergunta por vez, 2 ou 3 abordagens com trade-offs, desenho aprovado antes de código |
| `planejar-implementacao` | writing-plans + executing-plans | Plano com tarefas de 2 a 5 min (arquivos exatos, teste que falha, comando de verificação e resultado esperado) e execução com pontos de parada |
| `depurar-sistematicamente` | systematic-debugging | Sem causa raiz, sem correção: reproduzir, comparar com o que funciona, testar uma hipótese por vez, teste que reproduz antes do conserto; três falhas seguidas pedem nova hipótese |
| `verificar-antes-de-concluir` | verification-before-completion | Rodar o comando que prova a afirmação e ler a saída antes de dizer "pronto", "passou" ou "corrigido"; declarar o que não foi verificado |
| `paralelizar-agentes` | dispatching-parallel-agents | Tarefas independentes em subagentes paralelos com briefing mínimo; modo conversa: assunto novo durante tarefa longa vai para subagente em segundo plano (até 3) |
| `receber-revisao` | receiving-code-review | Verifica cada achado no código, classifica como bloqueante ou não, discorda com evidência e revalida no menor escopo |
| `escrever-skills` | writing-skills | Onde fica cada skill, como manter o catálogo pequeno, formato, teste com e sem a skill, proveniência |

As outras skills do superpowers ficaram de fora porque já têm equivalente aqui: `test-driven-development` é coberta pela `tdd-workflow`; `finishing-a-development-branch` e `requesting-code-review`, pela `entregar-tarefa` e pela `pr-audit`; `subagent-driven-development`, pelos agentes; `using-git-worktrees`, pela `entregar-tarefa`. A `using-superpowers` também saiu, porque injetava texto em toda sessão.

## Hooks

| Hook | Eventos | Claude | Codex | O que faz |
|---|---|---|---|---|
| ai-memory | SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, PreCompact, Stop, SessionEnd (+ SubagentStart/Stop no Claude) | ✅ binário `current` | ✅ binário fixado em `3.1.0` | Captura observações sanitizadas e entrega o handoff pendente ao iniciar |
| marcar-memoria | SessionStart (antes do ai-memory) | ✅ | ✅ | Cria `.ai-memory.toml` na raiz do repositório Git aberto que ainda não tem marcador, com workspace e projeto tirados do remote (`upstream` ou `origin`). Não sobrescreve marcador existente e ignora pastas fora de Git e a home. Com isso, o modo allowlist do ai-memory passa a capturar todo projeto novo |
| sincronizar-config | SessionEnd | ✅ | ✅ | Ao fim de cada sessão, em segundo plano: roda `exportar.sh`; se a configuração mudou, passa o gitleaks e faz commit (`Sincroniza configuração de IA (<áreas>)`) e push neste repositório. Só adiciona os caminhos gerenciados (`agents`, `claude`, `codex`, `infra`, `scripts`, `README.md`, `.gitignore`), aborta acima de 60 arquivos alterados, usa trava contra execução simultânea, ignora preferências voláteis (modelo, tema, esforço) e registra em `~/.local/state/config-ia/sincronizar.log`. Se o gitleaks acusar algo, não commita |
| guarda-push-gitleaks | PreToolUse (Bash/shell) | ✅ | ✅ | Em `git push` (inclusive `git -C` e `git -c … push`), roda o gitleaks só nos commits ainda não enviados (`@{u}..HEAD`), com a configuração fixa `hooks/gitleaks.toml` e ignorando o `.gitleaks.toml` do repositório auditado; bloqueia (exit 2) se achar segredo. Respeita o `cwd` do hook. Adaptado do Freya |

### Servidor de memória

O servidor ai-memory roda em Docker a partir de `infra/memoria/compose.yml` (projeto `ia-memoria`, imagem `akitaonrails/ai-memory:3.1.0` fixada por digest, porta `127.0.0.1:49374`, `restart: unless-stopped`, 192 MiB). Os dados ficam no host em `~/.local/share/prospero-ai-memory` (variável `AI_MEMORY_DIR`) e não entram no repositório. O `instalar.sh` sobe o container; manualmente: `docker compose -f infra/memoria/compose.yml up -d --wait`.

A captura funciona em modo allowlist: só repositórios com `.ai-memory.toml` gravam memória, e o hook `marcar-memoria` cria esse arquivo na primeira sessão. O marcador fica fora do `.gitignore` de propósito, para você decidir se faz commit dele (o Próspero versiona o seu). Como o hook roda em paralelo ao do ai-memory, o primeiro evento da primeira sessão de um projeto pode não ser gravado; os seguintes são.

## MCPs e plugins de terceiros

| Item | Claude Code | Codex | Observação |
|---|---|---|---|
| MCP `ai-memory` (local) | ✅ | ✅ | Exige token (MCP e API respondem 401 sem ele) e recusa Host externo (403); token em `AI_MEMORY_AUTH_TOKEN`, fora do repositório |
| MCP `context7` | ✅ pelo claude.ai | ✅ via script do projeto Horus | Documentação atualizada de bibliotecas |
| MCP `neon` | não | ✅ | Postgres remoto; token em `NEON_API_KEY` |
| Google Drive, Claude Docs | ✅ pelo claude.ai | não | Conectores da conta |
| Plugin `github@openai-curated` | não | ✅ | No Claude, usa-se o `gh` CLI |
| Plugins `superpowers` e `humanizer` | instalados e desativados | não | Substituídos pelo plugin `fluxo` e pela skill `humanizer` |

## Playbooks e referências

Ficam em `agents/referencias/` e servem para consulta; ADRs e regras do projeto prevalecem sobre elas. Abra só a seção necessária, que a skill `padroes-backend` indica.

### MinervaFinancas (`referencias/minervafinancas/`)

| Playbook | Resumo |
|---|---|
| `playbook-backend.md` | Sistemas (§1 a §19): idempotência, transações distribuídas (outbox/saga), consistência eventual, réplicas, CAP, processamento efetivamente único, backpressure, efeito manada, invalidação de cache, linhas quentes, disjuntor, feature flags, evolução de esquema, backfill, escritas duplas, tabelas espelho, rate limit, cold start. Checklist de arquitetura (§20) com 8 perguntas antes de cada fluxo. Anti-overengineering (§21). Aplicação (§A a §E): camadas REST→Actor→{Service, Helper, Builder, DAO}, pastas por entidade/função, nomes, fábrica, DDD tático, DTO/erros/códigos HTTP, Object Calisthenics proporcional, OpenAPI, i18n |
| `playbook-database.md` | N+1, índices ausentes ou em excesso, deadlock, contenção de lock, pool esgotado, race check-then-act, isolamento, paginação por OFFSET, armadilhas de NULL e outros |
| `playbook-security.md` | SQL injection, XSS, CSRF, senhas, brute force, sessão e cookies, autorização e IDOR, segredos, webhooks, integridade de valores, tokens, mass assignment e outros |
| `playbook-documentacao.md` | Mapa de quais documentos criar por categoria (produto, arquitetura, referência, operação) |
| `ci/` | `review.yml` com gates determinísticos (direção de dependência, proibição de ponto flutuante em valores financeiros, links da documentação), testes de integração e E2E, validação local do pipeline |
| `skill-*.md` | Procedimentos de api-design, error-handling, mapear-codebase, auditar-dependencias e security-scan |

### Freya (`referencias/freya/`)

| Item | Resumo |
|---|---|
| `skills/auditoria.md` | Auditoria híbrida: CI para itens mecânicos, agente para julgamento, diff em dois tempos, revalidação só do item reprovado |
| `skills/fluxo-git.md` | Nomes de branch, regras de push, PR e rastreabilidade |
| `skills/lgpd.md`, `postgres-patterns.md`, `docker-patterns.md`, `coding-standards.md` | Apoio de LGPD, Postgres, Docker e convenções de código |
| `playbooks/playbook-sre.md` | Pipeline, gate de qualidade, E2E, alertas, rollback, migrações em produção, identidade e privilégio |
| `playbooks/playbook-security.md` | Versão do Freya do playbook de segurança |
| `ci/` | `classificar-task.yml` (o diff decide se a tarefa é pontual ou épico), guarda de migração destrutiva, `dependency-audit.yml` agendado, backend-ci com lint, gitleaks e smoke de Docker, CD com migrate/smoke/rollback manual, Actions fixadas por SHA |

### Agentes (`agentes/apoio/`)

| Item | Resumo |
|---|---|
| `playbook-sistemas-redes.md` | Índice por sintoma e diagnóstico por camada: processo, socket, TCP/UDP/QUIC, IP/MTU, rota/NAT, DNS, TLS, HTTP, servidores e concorrência |
| `investigar-sistemas-redes.md` | Método do Neo: CONTEXT → HYPOTHESIZE → TEST → ACT → OBSERVE → INTERPRET → ADAPT |
| `neo-evidencia-handoff.md` | Formato TRACE, Decision Log e handoff com evidência |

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

## Economia de tokens

- Instruções globais curtas (cerca de 35 linhas), lidas em toda sessão.
- Detalhes das skills ficam em arquivos de apoio (`UPSTREAM.md`, `references/`), carregados só quando necessários.
- Auditoria híbrida e diff em dois tempos: não se reexecuta o que o CI já provou e não se despeja o patch inteiro.
- `diagnosticar-ci` substitui cerca de 10 chamadas de leitura de log por uma.
- Agentes proporcionais: via rápida com um revisor e fluxo completo com o trio; Jarvis só com gatilho.
- Briefings de delegação não repetem o que o agente já lê nas definições.
- Uma cópia por skill; duplicatas e skills sobrepostas foram arquivadas.

## Manutenção

- Nova skill: use `escrever-skills`. Primeiro veja se uma existente cobre o caso; crie em `~/.agents/skills/<nome>/`, crie o link em `~/.claude/skills/` e rode `exportar.sh`.
- Plugin `fluxo`: edite em `~/.agents/plugins/fluxo`, aumente a `version` nos dois `plugin.json`, faça commit no repositório do plugin e depois rode `claude plugin marketplace update pessoal && claude plugin update fluxo@pessoal` e `codex plugin add fluxo@pessoal`.
- Agentes: edite o canônico em `~/.agents/agentes/`. Adaptadores só mudam se mudar descrição, ferramentas ou sandbox.
- Referências: são cópias fixadas por commit. Atualize de propósito, nunca no meio de uma tarefa.
- O que foi removido: fica em `~/.agents/_arquivo/<data>/`, fora do repositório, para quem quiser reverter.

## O que fica fora do repositório

Credenciais (`~/.codex/auth.json` e os valores de `AI_MEMORY_AUTH_TOKEN`, `NEON_API_KEY` e similares), históricos de sessão, caches de plugins, a confiança de projetos e o estado de hooks do Codex, `~/.agents/_arquivo/`, `.git` internos e o binário e os dados do ai-memory. Antes de cada commit, o gitleaks verifica o diretório e a guarda de push verifica os commits.

## Origens e licenças

| Conteúdo | Origem |
|---|---|
| Agentes, skills de documentação e refinamento | [Cris042/Minerva](https://github.com/Cris042/Minerva) (Cristóvão Augusto), commit `76a991d` |
| Playbooks e procedimentos de backend | [Cris042/MinervaFinancas](https://github.com/Cris042/MinervaFinancas) |
| Auditoria híbrida, guarda de push, modelos de CI | [mclovin137/Freya](https://github.com/mclovin137/Freya) |
| Skills de auditoria e engenharia de laço | [akitaonrails/my-skills](https://github.com/akitaonrails/my-skills), commit `7b8a5e5` |
| Plugin `fluxo` | [obra/superpowers](https://github.com/obra/superpowers) 7.0.0, MIT |
| `humanizer` | [blader/humanizer](https://github.com/blader/humanizer) 3.1.0 |
| `e2e-testing` | ECC (everything-claude-code) |
| Skills `ai-memory-*` | Ferramenta ai-memory |
