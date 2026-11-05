# config-ia

Configuração pessoal de IA usada ao mesmo tempo pelo Claude Code e pelo Codex: instruções globais, agentes, skills, o plugin `fluxo`, hooks, MCPs e material de referência. A ideia é manter poucas skills, o mesmo fluxo de trabalho nas duas ferramentas, pouco gasto de tokens e continuidade entre sessões e entre agentes pelo ai-memory.

## Prioridades

**Segurança > desempenho > qualidade de código > tempo de desenvolvimento.** Em conflito vence a anterior, em todo projeto e agente. Regras de aplicação em [agents/rules.md](agents/rules.md#ordem-de-prioridades).

## Estrutura do repositório

```text
agents/                 → instalado em ~/.agents (fonte única para Claude e Codex)
  AGENTS.md, rules.md   instruções globais e política canônica
  agentes/              definições canônicas dos papéis
    neo/, ultron/       material de apoio de cada agente, carregado sob demanda
  skills/               skills globais (cada uma com SKILL.md autossuficiente; UPSTREAM.md é só histórico)
  plugins/fluxo/        plugin fluxo@pessoal (skills de processo)
  hooks/                hooks de sessão (memória, guarda de push, coleta de métricas)
  scripts/              runtime instalado (classificador, coletor de tokens, auditoria semanal) + testes
  referencias/          consulta: ci-defaults/ (templates CI e pentest), playbook-documentacao.md,
                        doadores/ (snapshots Minerva e Freya, só referência)
claude/, codex/         adaptadores e configuração de cada cliente (agents, settings, config.toml, hooks)
scripts/                manutenção deste repositório: instalar, exportar, sincronizar, verificar
infra/                  systemd (timers) e compose do servidor de memória
docs/                   regras do projeto, inventário, verificação, governança e assets/
.github/workflows/      CI deste repositório
```

## Visão visual da governança

![Mapa de governança dos agentes](docs/assets/governanca-agentes.svg)

O **Oráculo** coordena Yoda, Severino, Patrick Jane, Neo, Mr. Robot, Jarvis, Leonardo da Vinci, Sherlock, Zima Blue e Ultron. O modelo se apoia em conhecimento compartilhado, guardrails, qualidade baseada em evidências e integrações Claude Code/Codex. Consulte o [mapa detalhado de governança](docs/governanca-agentes.md); as regras normativas ficam em [agents/rules.md](agents/rules.md).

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
├── agentes/               ← definições canônicas dos 10 agentes
│     ├── ~/.claude/agents/*.md      (adaptadores finos)
│     └── ~/.codex/agents/*.toml     (adaptadores finos + [agents.*] no config.toml)
├── skills/                ← 21 skills globais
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

Pré-requisitos: `claude`, `codex`, `gh`, `jq`, `rsync`, `python3`, `git`, `gitleaks` (em `PATH` ou `~/.local/bin`), o servidor ai-memory local (hooks e MCP de memória) e, para a skill `agent-browser`, o CLI `agent-browser` (`npm i -g agent-browser && agent-browser install`).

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

O `instalar.sh` também ativa o timer systemd de usuário `config-ia-sincronizar.timer`, que roda uma vez por dia a **cópia instalada** `~/.local/lib/config-ia/sincronizar-diario.sh` (com `Persistent=true`, recupera a execução perdida se o WSL estava desligado). **Nada do repositório é executado nem instalado automaticamente**, porque `main` não tem proteção de branch garantida. A rotina só faz `fetch` e avisa quando `origin/main` tem commits novos; você revisa, faz `git pull --ff-only` e roda `scripts/instalar.sh`. Só quando a máquina está instalada no SHA de `origin/main` (`~/.local/state/config-ia/instalado.sha`) ela exporta a máquina numa worktree isolada com o exportador instalado e, se houver diferença, passa o gitleaks (configuração de `origin/main`), commita na branch `sync/<host>-<data>` e abre PR. Nada é enviado direto para `main`, e um PR de sincronização pendente impede outro. Log em `~/.local/state/config-ia/sincronizar-diario.log`; estado com `systemctl --user list-timers config-ia-sincronizar.timer`; execução manual com `systemctl --user start config-ia-sincronizar.service`.

### Sincronização local ↔ Git

| Sentido | Como acontece | O que conferir |
| --- | --- | --- |
| Máquina → repositório local | `scripts/exportar.sh` copia `~/.agents`, adaptadores e configurações gerenciadas | O exportador usa `rsync --delete` nos diretórios gerenciados: revise o diff; não execute sobre mudanças do repositório que ainda quer preservar |
| Repositório local → GitHub | Commit e push explícitos em branch própria; ou rotina diária, que só envia a branch `sync/<host>-<data>` e abre PR | Gitleaks antes do commit e guarda antes do push; nada vai direto para `main`; sem force-push nem merge automático |
| GitHub → repositório local | `git fetch` e integração da `main` | A rotina diária só faz `fetch` e avisa; a integração é manual, com `pull --ff-only` e árvore limpa, seguida de `scripts/instalar.sh` |
| Repositório local → clientes | `scripts/instalar.sh` | Backup por caminho, preservação das seções locais do Codex, links e atualização do cache do plugin; reinicie os clientes |

O hook de fim de sessão só coleta métricas, em qualquer branch: não exporta, não commita e não envia nada.

A rotina diária coleta métricas com o coletor instalado, faz `fetch` de `origin/main` sem integrar e, se a máquina estiver instalada nesse SHA, exporta numa worktree isolada, commita após o scanner na branch `sync/<host>-<data>` e abre PR. Só roda com a cópia de trabalho em `main`, nunca envia para `main` e nunca executa código vindo do repositório.

Para enviar uma mudança local de configuração, dentro deste repositório e em branch própria:

```bash
scripts/exportar.sh
git diff
# Revise os arquivos e execute as verificações pertinentes.
gitleaks dir --redact --config "$HOME/.agents/hooks/gitleaks.toml" .
git add agents claude codex scripts infra docs assets README.md
git commit -m "Atualiza configuração de IA"
git push -u origin HEAD
# Abra o PR; merge é uma autorização separada.
```

Para receber uma configuração revisada, com árvore limpa e na `main`:

```bash
git fetch origin
git log --oneline HEAD..origin/main
git diff HEAD..origin/main -- agents claude codex scripts infra
git pull --ff-only origin main
scripts/instalar.sh
# Reinicie Claude Code e Codex para carregar agentes, skills e plugin.
```

Se houver conflito, scanner bloqueado ou mudanças locais ainda não salvas, interrompa a sincronização e preserve o trabalho; não force nem apague arquivos para produzir verde. O backup fica em `~/.config-ia-backup/<data>/`, separado por `.agents/`, `.claude/` e `.codex/`. As seções locais `projects`, `hooks.state`, `notice` e `tui` do Codex são preservadas pelo instalador. Credenciais, confiança local, caches, históricos de conversa e banco de métricas não são enviados ao Git.

Operação e diagnóstico:

```bash
systemctl --user list-timers config-ia-sincronizar.timer
systemctl --user status config-ia-sincronizar.service
systemctl --user start config-ia-sincronizar.service
```

A agenda diária usa o fuso do host e atraso aleatório de até 15 minutos. `Persistent=true` recupera uma execução perdida quando o host volta. Logs: `~/.local/state/config-ia/sincronizar-diario.log` e `sincronizar.log`. A rotina semanal do Ultron é separada e usa explicitamente `America/Sao_Paulo`.

## Fluxo de trabalho

A [política canônica](agents/rules.md) define três níveis: leve, normal e crítica. Oráculo classifica intenção; script calcula pisos por caminhos; o maior rigor prevalece. Especialistas entram por gatilho, com revisão independente quando exigida. Documentos só quando necessários, conforme o [playbook](agents/referencias/playbook-documentacao.md).

```bash
python3 ~/.agents/scripts/classificar-mudanca.py --base BASE --head HEAD --nivel normal
python3 -B -m unittest discover -s agents/scripts/tests -v
```

BASE e HEAD são refs existentes; em PR, fornecer como BASE o merge-base com a base atual. O script apenas retorna checks mínimos em JSON: não executa testes nem altera a CI do produto. A política local opcional acrescenta regras; nunca remove pisos. Caminho desconhecido recebe análise normal; diff vazio/inválido bloqueia seleção. Mapear domínios financeiros locais antes de usar a seleção para dispensar jobs.

Ajuste, incidente e lançamento são rotinas independentes do nível. Lançamento exige validar candidato integrado e riscos pertinentes, notas curtas e autorização para publicar. Instalação global não substitui regras locais: consultar [migração de rules.md](docs/migracao-rules.md).

## Agentes

Definições canônicas em `agents/agentes/`, adaptadas de [Cris042/Minerva `docs/agentes`](https://github.com/Cris042/Minerva/tree/76a991d7296cddba5e595a07e9b3b6f8da581b78/docs/agentes). As definições foram adaptadas para execução proporcional ao risco. O [glossário de adaptação](agents/agentes/README.md#adaptação) traduz termos do Minerva (Obsidian, free tier, regras de ferro).

| Agente | Papel | Responsabilidade | Faz | Não faz | Ferramentas (Claude / Codex) |
|---|---|---|---|---|---|
| Oráculo | Orquestração | orquestrar | É a sessão principal: interpreta o pedido, classifica, delega com contexto e mantém o estado | Aprovar ou fazer merge; decidir stack sozinho | Sessão principal |
| Yoda | Arquitetura | planejar / revisar | HLD, ADR, camadas e DDD, fronteiras, revisão de aderência de PR, corte de overengineering | Escrever código de produção; alterar arquivos | Leitura + Bash / `read-only` |
| Severino | Implementação | implementar | Código, testes de integração, migrações, documentação da mudança, PR com evidências | Aprovar o próprio PR; decidir arquitetura; ampliar escopo | Todas / `workspace-write` |
| Patrick Jane | QA | planejar / revisar | Matriz de casos, cobertura por fluxo, idempotência, conferência de evidências; RED/GREEN quando o projeto atribuir QA exclusivo | Implementar a funcionalidade; aprovar sem evidência | Todas / `workspace-write` |
| Neo | Investigação de sistemas/redes e segurança | planejar / revisar | Diagnóstico por hipótese e evidência (A0/A1), parecer de segurança de diff, CI, credenciais e dependências | Corrigir, mudar ambiente, fazer varredura aberta | Leitura + Bash / `read-only` |
| Jarvis | SRE/DevOps | implementar | Ambientes, gates de liberação, rollback e restore exercitados, observabilidade, incidentes | Feature; pipeline-as-code; custo sem aprovação | Todas / `workspace-write` |
| Leonardo da Vinci | Diagramas C4 | planejar / revisar | Gera só os níveis C1 a C4 sustentados pelas fontes | Inventar tecnologia ou topologia | Leitura + Write / `read-only` |
| Sherlock | Produto | planejar | Problema, valor, escopo e critérios verificáveis | Inventar regras ou aprovar entrega própria | Adaptadores nativos |
| Zima Blue | Interface e design | planejar / revisar | UX/UI, Figma, acessibilidade e responsividade | Implementar regra de negócio ou aprovar o próprio layout | Adaptadores nativos |
| Mr. Robot | Pentest e validação ofensiva | implementar (testes e pipeline de pentest) | CI/CD de pentest, specs de segurança pela tela, execução no ambiente efêmero a partir do mapa do Neo | Corrigir produção, autorizar a própria execução (label, workflow, `vars`), testar fora do escopo | `workspace-write`; ferramentas restritas |
| Ultron | Analista de IA | planejar / revisar | Tokens, resultados observados e PR semanal de achados | Expor conversas, alterar configuração ou fazer merge | Somente leitura / `read-only` |

Esforço máximo `medium` (exceção: Neo em `high`, por segurança); tarefas mecânicas podem usar `low` quando suportado. A sessão principal do Claude usa Sonnet por padrão (`/model opus` para mudança crítica ou arquitetura difícil). Severino usa Sonnet no Claude e Luna no Codex. Yoda e Neo podem usar Opus no Claude em análise arquitetural ou de segurança difícil; QA, Leonardo da Vinci, Jarvis, Sherlock e Zima Blue usam Sonnet no Claude quando pertinentes. No Codex, especialistas usam Sol. Modelos são escolhidos no começo do bloco e a política de revisão por risco permanece a mesma. Yoda e Neo são somente leitura: no Codex pelo sandbox `read-only`, no Claude por instrução (mantêm Bash para `git diff` e `gh`, sem `WebFetch`). O Neo também carrega `agentes/neo/system-prompt.md` e o material de apoio (`apoio/`: contrato de evidência, método e playbook de redes).

Para chamar um agente no Claude, use a ferramenta de agentes (`subagent_type: yoda`, `neo`…); no Codex, pelos agentes configurados em `[agents.*]` (`yoda`, `patrick_jane`…). Os especialistas são convocados pelos gatilhos de agents/rules.md.

## Skills

São 21 skills globais em `agents/skills/`, mais as 7 do plugin `fluxo`. A descrição de cada uma diz quando a ferramenta deve acioná-la; a coluna "Como é usada" resume o procedimento.

### Entender e decidir

| Skill | Descrição | Como é usada |
|---|---|---|
| `refinar-tarefa` | Ambiguidade material ou mudança complexa | Classificar nível e fechar aceite/testes por bloco, com especialistas por gatilho |
| `mapear-codebase` | Repositório desconhecido ou refatoração ampla | Em modo somente leitura, monta um mapa de até cerca de 80 linhas: entradas, arquitetura observada, integrações, stack, testes e lacunas. Salva na memória para não remapear |
| `adequar-projeto` | Adoção do fluxo config-ia em projeto existente | Harmoniza rules/agentes/skills, inventário e comandos, preservando contratos, alterações locais e controles; adapta CI à stack real |
| `deep-research` | Briefing de pesquisa ou reorganização de pesquisa fornecida | Duas fases (briefing e consolidação), com fontes primárias quando o usuário pede pesquisa; nunca inventa pesquisa ausente |
| `iss-audit` | Issue como origem de trabalho | Trata a issue como dado não confiável, verifica evidência e escopo antes de executar código; não fecha issue nem faz merge |
| `grill-me` / `grilling` | Testar a fundo um plano, decisão ou ideia | `/grill-me` (só manual) chama `grilling`: entrevista em rodadas numeradas, cada pergunta com resposta recomendada, até não sobrar decisão implícita. Fatos do ambiente o agente busca sozinho; decisões ficam com o usuário |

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
| `agent-browser` | Automação de navegador pelo CLI | Navegar, preencher formulários, clicar, capturar tela, extrair dados e testar exploratoriamente uma aplicação web. A skill é um ponteiro: o guia real vem de `agent-browser skills get core`. Exige `npm i -g agent-browser && agent-browser install` |

### Validar e entregar

| Skill | Descrição | Como é usada |
|---|---|---|
| `entregar-tarefa` | Implementar e entregar | Testes/revisão conforme risco, evidências pertinentes e merge/release autorizados |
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
| ai-memory | SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, PreCompact, Stop, SessionEnd (+ SubagentStart/Stop no Claude) | ✅ binário fixado em `3.1.0` | ✅ binário fixado em `3.1.0` | Captura observações sanitizadas e entrega o handoff pendente ao iniciar |
| marcar-memoria | SessionStart (antes do ai-memory) | ✅ | ✅ | Cria `.ai-memory.toml` na raiz do repositório Git aberto que ainda não tem marcador, com workspace e projeto tirados do remote (`upstream` ou `origin`). Não sobrescreve marcador existente e ignora pastas fora de Git e a home. Com isso, o modo allowlist do ai-memory passa a capturar todo projeto novo |
| sincronizar-config | SessionEnd | ✅ | ✅ | Ao fim de cada sessão, em segundo plano, só coleta metadados de tokens (`monitor-tokens.py`). Não exporta, não commita e não faz push; a proposta de mudanças vai por PR na rotina diária. Log em `~/.local/state/config-ia/sincronizar.log` |
| guarda-push-gitleaks | PreToolUse (matcher `Bash` nos dois clientes) | ✅ | ✅ | Em `git push` (inclusive `git -C` e `git -c … push`), roda o gitleaks só nos commits ainda não enviados (`@{u}..HEAD`), com a configuração fixa `hooks/gitleaks.toml` e ignorando o `.gitleaks.toml` do repositório auditado; bloqueia (exit 2) se achar segredo. Respeita o `cwd` do hook. Adaptado do Freya |
| guarda-acionamento-pentest | PreToolUse (matcher `Bash`) | ✅ | ✅ | Bloqueia (exit 2) agentes de alterar `vars`/`secrets`, disparar ou reexecutar workflows, aplicar a label `pentest`, criar alias do `gh`, extrair o token e chamar a API do GitHub direto; entrada ilegível bloqueia. **Melhor esforço**: o controle forte é um token de agente sem essas permissões e environment com aprovação |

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

### MinervaFinancas (`referencias/doadores/minervafinancas/`)

| Playbook | Resumo |
|---|---|
| `playbook-backend.md` | Sistemas (§1 a §19): idempotência, transações distribuídas (outbox/saga), consistência eventual, réplicas, CAP, processamento efetivamente único, backpressure, efeito manada, invalidação de cache, linhas quentes, disjuntor, feature flags, evolução de esquema, backfill, escritas duplas, tabelas espelho, rate limit, cold start. Checklist de arquitetura (§20) com 8 perguntas antes de cada fluxo. Anti-overengineering (§21). Aplicação (§A a §E): camadas REST→Actor→{Service, Helper, Builder, DAO}, pastas por entidade/função, nomes, fábrica, DDD tático, DTO/erros/códigos HTTP, Object Calisthenics proporcional, OpenAPI, i18n |
| `playbook-database.md` | N+1, índices ausentes ou em excesso, deadlock, contenção de lock, pool esgotado, race check-then-act, isolamento, paginação por OFFSET, armadilhas de NULL e outros |
| `playbook-security.md` | SQL injection, XSS, CSRF, senhas, brute force, sessão e cookies, autorização e IDOR, segredos, webhooks, integridade de valores, tokens, mass assignment e outros |
| `playbook-documentacao.md` | Mapa de quais documentos criar por categoria (produto, arquitetura, referência, operação) |
| `ci/` | `review.yml` com gates determinísticos (direção de dependência, proibição de ponto flutuante em valores financeiros, links da documentação), testes de integração e E2E, validação local do pipeline |
| `skill-*.md` | Procedimentos de api-design, error-handling, mapear-codebase, auditar-dependencias e security-scan |

### Freya (`referencias/doadores/freya/`)

| Item | Resumo |
|---|---|
| `skills/auditoria.md` | Auditoria híbrida: CI para itens mecânicos, agente para julgamento, diff em dois tempos, revalidação só do item reprovado |
| `skills/fluxo-git.md` | Nomes de branch, regras de push, PR e rastreabilidade |
| `skills/lgpd.md`, `postgres-patterns.md`, `docker-patterns.md`, `coding-standards.md` | Apoio de LGPD, Postgres, Docker e convenções de código |
| `playbooks/playbook-sre.md` | Pipeline, gate de qualidade, E2E, alertas, rollback, migrações em produção, identidade e privilégio |
| `playbooks/playbook-security.md` | Versão do Freya do playbook de segurança |
| `ci/` | `classificar-task.yml` (o diff decide se a tarefa é pontual ou épico), guarda de migração destrutiva, `dependency-audit.yml` agendado, backend-ci com lint, gitleaks e smoke de Docker, CD com migrate/smoke/rollback manual, Actions fixadas por SHA |

### Agentes (`agentes/neo/`)

| Item | Resumo |
|---|---|
| `system-prompt.md`, `metodo-investigacao.md` | Prompt e método do Neo no modo investigação: CONTEXT → HYPOTHESIZE → TEST → ACT → OBSERVE → INTERPRET → ADAPT |
| `playbook-redes.md` | Índice por sintoma e diagnóstico por camada (processo, socket, TCP/UDP/QUIC, IP/MTU, rota/NAT, DNS, TLS, HTTP) |
| `evidencia-handoff.md` | Formato TRACE, Decision Log e handoff com evidência |

Na revisão de segurança o Neo carrega a skill `security-audit`. No pentest ele entrega o mapa de superfície e faz a triagem independente; quem carrega a skill `pentest` e executa é o Mr. Robot.

### Pentest sob demanda (`referencias/ci-defaults/pentest.yml`)

Mantido e executado pelo agente **Mr. Robot**, com mapa de superfície e triagem independente do Neo. Workflow para projetos com interface web: preflight de escopo → gates estáticos → ambiente efêmero + seed → testes de segurança pela tela (Playwright) → ZAP baseline/ativo → gate de achados → teardown. Testes idempotentes e autônomos; roda só por acionamento manual ou label `pentest`, nunca em toda PR. Detalhes na skill `pentest` e em [ci-defaults](agents/referencias/ci-defaults/README.md).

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
- Agentes e testes proporcionais aos níveis; Sherlock e Zima Blue só por necessidade.
- Delegação usa fork sem histórico herdado no Codex, briefing autocontido e mantém o mesmo agente no bloco contínuo. Prefere notificações a polling e resumos a despejo de logs.
- Testes e evidências são reutilizados pelo SHA e pelas entradas relevantes; custos são acompanhados por tarefa concluída, sem meta percentual presumida.
- O humanizer mantém o fluxo curto no núcleo; catálogo e exemplos completos são carregados só quando necessários.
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
| `grill-me`, `grilling` | [mattpocock/skills](https://github.com/mattpocock/skills), commit `4ae2317`, MIT |
| `agent-browser` | [vercel-labs/agent-browser](https://github.com/vercel-labs/agent-browser), commit `2d1271b`, Apache-2.0 |
| Skills `ai-memory-*` | Ferramenta ai-memory |


Os identificadores nativos são `sherlock` nos dois clientes, `leonardo-da-vinci` no Claude e `leonardo_da_vinci` no Codex. Ultron permanece `ultron`. A instalação remove os arquivos gerenciados dos nomes anteriores após criar backup; as métricas históricas conservam `produto` e `c4_diagram_generator`. Reinicie os clientes para carregar os novos nomes.

## Produto, design e skills complementares

Sherlock delimita problema/valor/aceite; Zima Blue trata UX/UI e Figma. São papéis configurados, não prova de que uma conexão Figma esteja ativa. O catálogo de agentes contém os gatilhos e limites.

Reutilizar explorar-ideia/refinar-tarefa/gerar-prd para produto; skills da integração Figma para design, biblioteca, tokens e design-to-code; e2e-testing para jornadas e acessibilidade verificável; diagnosticar-ci para falhas; security-audit para superfícies de segurança. Não criar agentes de banco, frontend e documentação por rotina: Severino, Yoda, Neo e Jarvis já cobrem esses temas. Especializar somente quando houver trabalho recorrente e fronteira distinta.

## Monitoramento local de tokens

O Ultron é o analista de IA do fluxo. O agente `ultron` (Claude e Codex) consulta métricas existentes sob demanda: Haiku/Luna, esforço medium e sem escrita. O coletor Python roda sem modelo, rede ou serviço novo, no fim de sessão pelo hook de sincronização já existente e na rotina diária. Em branch de trabalho, a sincronização automática coleta métricas e não exporta, commita ou envia alterações; publicação desta branch continua explícita.

```bash
python3 ~/.agents/scripts/monitor-tokens.py --dias 7
python3 ~/.agents/scripts/monitor-tokens.py --somente-relatorio --dias 7
```

Dados em `${XDG_STATE_HOME:-~/.local/state}/config-ia/tokens/usage.sqlite3`, fora do repositório, com metadados e contadores de uso por cliente/modelo/esforço/papel quando disponíveis. Não guarda prompts, comandos, respostas, código nem credenciais. Cache já faz parte da entrada; raciocínio já faz parte da saída conforme a origem. Não converter totais em custo ou consumo de assinatura nem atribuir custo exato por skill.

A primeira coleta importa o histórico suportado disponível; as seguintes leem incrementalmente. Cobertura, formatos antigos ausentes, campos desconhecidos e linhas inválidas são limites explícitos. As métricas não comprovam economia antes de comparação entre tarefas equivalentes concluídas. O monitor não mantém um agente LLM em execução contínua.

## Arquivos padrão nos projetos

Todo projeto mantém `docs/rules.md` e `docs/lib.md`; AGENTS.md/CLAUDE.md apontam para o mesmo contrato. O primeiro guarda governança e particularidades locais; o segundo registra bibliotecas/dependências com versões conferidas, finalidade e estado, atualizado junto com os manifests/lockfiles. Dependência planejada, ferramenta do host e biblioteca efetivamente usada são estados distintos.

`docs/verificacao.md` é o padrão para comandos e alcance das provas, apontando ao README quando ele já for a fonte. Ele evita redescoberta e não armazena histórico de execução. Neste repositório: [regras](docs/rules.md), [bibliotecas](docs/lib.md) e [verificação](docs/verificacao.md). A fonte global permanece em agents/rules.md; docs/rules.md apenas encaminha a ela.

A skill **adequar-projeto** aplica essa adoção em consumidores existentes. Ela preserva negócio/ADRs e CI vigente, harmoniza definições locais que imponham cerimônias antigas e exige evidências dos controles alterados. Não copia infraestrutura, deploy, segredos ou stack de outro produto nem instala hooks sem autorização. O Atena está sendo alinhado em branch/PR separado, preservando seu trabalho em andamento.

## Análise semanal Ultron de tokens

Às segundas-feiras à meia-noite (America/Sao_Paulo), o timer `config-ia-tokens-semanal.timer` consulta somente agregados do coletor local em janelas móveis de 24 horas e 7 dias. O Ultron usa Codex `gpt-6-luna` em esforço `medium`, em execução efêmera e sandbox `read-only`, com entrada agregada mínima e saída limitada a JSON validado. Sem métricas ou achados sustentados, registra o resultado localmente e não abre PR.

Com achados, prepara `docs/analises/tokens/AAAA-MM-DD.md` em branch semanal criada de `origin/main`; aplica gitleaks e a guarda habitual antes de push e abertura da PR. A mesma semana é idempotente: PR existente, branch local/remota existente ou publicação concorrente não é sobrescrita. Erros e eventos são registrados sem prompts, saídas do modelo, IDs ou tokens de autenticação em `${XDG_STATE_HOME:-~/.local/state}/config-ia/tokens/semanal/`. Execução de diagnóstico sem modelo: `python3 ~/.agents/scripts/auditar-tokens-semanal.py --dry-run`.

O relatório mostra configuração por cliente/modelo/esforço/papel, agente, tarefa e skill apenas onde o coletor tem metadados. Relações skill-sessão podem se sobrepor e não são custo aditivo. Qualidade só usa resultados, testes e revisão explicitamente registrados; lacunas e denominadores aparecem como tais. A análise não infere conteúdo de conversas, custo financeiro ou economia percentual.

O relatório semanal também traz indicadores do fluxo de desenvolvimento: etapas/duração quando registradas, rodadas de revisão, retrabalho e tokens associados às entregas. Metadados GitHub são limitados a datas, estados e contagens de PR/CI de `mclovin137/config-ia` e `mclovin137/Atena-refatorado`, sem títulos, nomes de pessoas ou código. Tempo abertura→merge de PR não é lead time completo; a distinção aparece no método.

Para melhorar a cobertura futura, registrar resultado e fase explicitamente ao concluir um bloco, junto ao comando de verificação já necessário. Não inferir o ID da última sessão de outro projeto. Exemplos com IDs/timestamps ilustrativos:

```bash
python3 ~/.agents/scripts/monitor-tokens.py --registrar-resultado \
  --cliente codex --sessao UUID-DA-SESSAO --tarefa T-123 \
  --resultado aceito --testes-passaram 4 --testes-falharam 0 --revisao aprovada
python3 ~/.agents/scripts/monitor-tokens.py --registrar-fluxo \
  --cliente codex --sessao UUID-DA-SESSAO --tarefa T-123 --fase implementacao \
  --inicio 2026-11-04T12:00:00Z --fim 2026-11-04T12:30:00Z
```

Preencher somente resultados e evidências reais. Sem medição, as taxas ficam indisponíveis; associações por sessão/tarefa/skill não são custos causais somáveis. Esse registro não substitui testes, revisão ou aceite do usuário. Para a operação:

```bash
systemctl --user list-timers config-ia-tokens-semanal.timer
systemctl --user status config-ia-tokens-semanal.service
python3 ~/.agents/scripts/auditar-tokens-semanal.py --dry-run
```

`Persistent=true` recupera a execução quando o host/WSL voltar, se estava desligado. O modo dry-run não chama o modelo, muda Git nem cria PR. A rotina normal faz uma análise efêmera com dados agregados e só publica em config-ia; destinos fetch/push divergentes, conflito ou publicação repetida da semana são bloqueados.

## Defaults de revisão na CI

A [CI deste repositório](.github/workflows/ci.yml) separa `code-review`, `security-review`, `test-review` e `architecture-review`, integrados pelo `gate`. São scripts determinísticos: não há modelo de IA nesses jobs. Agentes leem os resultados do candidato e concentram a revisão na semântica, no risco e no que os checks não cobrem. Falha, cancelamento e check obrigatório ausente não aprovam o gate; torná-lo obrigatório na proteção da branch é uma configuração do repositório, não uma consequência de existir YAML.

Há [defaults para consumidores](agents/referencias/ci-defaults/README.md), que exigem verificadores reais para a stack do projeto. O contrato de CD é manual e depende de ambiente, autorização e candidato validado; nenhum deploy ou infraestrutura é instalado por copiar esses defaults.

Do [Freya](https://github.com/mclovin137/Freya/tree/f67792f) foram reaproveitadas práticas: workflows reutilizáveis, permissões mínimas, Actions por SHA, falha de teste obrigatório pulado, inventário manifesto↔lib e validação do candidato antes de publicar. Go/Flutter/GCP, dados clínicos, segredos e regras de produto não foram importados. Os arquivos do Freya foram consultados sem alterar seu checkout.

O [arch-fitness-review](https://github.com/jonatasfernandespimenta/arch-fitness-review/tree/a07ea4184b431308d6379ec5df2f5245b8590c63) orientou a comparação base→head. Seu analisador original é TS/JS com dependências Node e interpretação opcional por LLM; não foi instalado. Nosso [adaptador](scripts/revisar-arquitetura.py) usa AST Python, contratos declarados e métricas informativas, sem executar fontes; bloqueia configuração inválida, cobertura vazia, restrições sem alvo e novos ciclos acima do limite declarado. Java/TS, imports dinâmicos e julgamento arquitetural amplo ficam fora dessa prova. O JSON/Markdown sanitizado é publicado como artefato da CI, vinculado ao SHA.
