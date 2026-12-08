# Puck

Template de IA para trabalhar com vários agentes: instruções, agentes, skills, hooks, fluxo de desenvolvimento, CI/CD e padrão visual, usados ao mesmo tempo pelo **Claude Code** e pelo **Codex**. Uma definição canônica serve aos dois clientes, a memória entre sessões (ai-memory) e o quadro de contexto da tarefa evitam perda de informação, e mais de um LLM pode trabalhar na mesma tarefa sem refazer o trabalho do outro. Projetos novos ou existentes se modelam em cima dele.

## Prioridades

**Segurança > desempenho > qualidade de código > tempo de desenvolvimento.** Em conflito vence a anterior, em todo projeto e agente.

- Economia de tokens ou prazo nunca dispensam a verificação de segurança exigida.
- Ganho de desempenho que reduza um controle de segurança é rejeitado.
- Projetos registram essa ordem no próprio `docs/rules.md`.

Detalhes em [agents/rules.md](agents/rules.md#ordem-de-prioridades).

## Visão visual

![Mapa de governança dos agentes](docs/assets/governanca-agentes.svg)

![Escopo do projeto](docs/assets/escopo-projeto.svg)

Outros diagramas: [fluxo por versão](docs/assets/fluxo-versao.svg) · [agentes](docs/assets/agentes.svg) · [skills](docs/assets/skills.svg) · [CI/CD](docs/assets/ci-cd.svg). Todos são gerados por `manutencao/gerar-governanca-svg.py` e `manutencao/gerar-diagramas.py`; não edite os SVG à mão.

## Estrutura de pastas

```text
Puck/
├── agents/                 → instalado em ~/.agents (fonte única para Claude e Codex)
│   ├── AGENTS.md, rules.md   instruções globais e política canônica
│   ├── agentes/              12 papéis; neo/, jarvis/ e spock/ com material de apoio sob demanda
│   ├── skills/               42 skills globais (SKILL.md autossuficiente)
│   ├── plugins/fluxo/        plugin fluxo@pessoal (6 skills de processo)
│   ├── hooks/                guardas (push com gitleaks, acionamento do pentest), memória, coleta
│   ├── scripts/              runtime: classificador, coletor de tokens, auditoria semanal,
│   │                         quadro de contexto, aplicador de template + testes
│   ├── playbooks/            consulta: backend, banco, segurança, SRE e documentação
│   └── templates/            para projetos:
│       ├── projeto/            arquivos base para Claude e Codex
│       ├── docs/               rules, lib, verificacao e roadmap
│       ├── ci/                 CI rápida e completa, métricas, dependências, pentest, extras
│       └── design/             padrão visual: 5 temas, componentes e animações
├── clientes/
│   ├── claude/               adaptadores (agents/*.md) e settings.json → ~/.claude
│   └── codex/                adaptadores (agents/*.toml), config.toml, hooks.json → ~/.codex
├── manutencao/               instalar, exportar, sincronizar, verificar, revisar arquitetura, diagramas
├── infra/                    timers systemd e compose do servidor de memória
├── docs/                     rules, lib, verificacao, governança, guias/ e assets/
└── .github/                  CI deste repositório (completa, rápida, métricas, dependências)
```

Toda pasta tem um `README.md` curto com o resumo dos arquivos.

## Início rápido

```bash
git clone https://github.com/mclovin137/Puck.git && cd Puck
manutencao/instalar.sh                                    # repositório → máquina (com backup)
python3 ~/.agents/scripts/aplicar-template-projeto.py <projeto> [--com-pentest] [--com-design] [--com-sandbox]
```

O aplicador **nunca sobrescreve** arquivo existente e lista o que manteve para revisão manual. Instalação e pré-requisitos: [guia](docs/guias/instalacao-e-sincronizacao.md). Depois de instalar, reinicie o Claude Code e o Codex.

## Arquivos padrão de cada projeto

| Arquivo | Para quê |
|---|---|
| `AGENTS.md`, `CLAUDE.md` (`@AGENTS.md`) | Entrada para Codex e Claude, apontando para `docs/rules.md` |
| `docs/rules.md` | Contrato local: prioridades, governança, restrições e particularidades |
| `docs/lib.md` | Bibliotecas conferidas nos manifests, com versão, finalidade e estado |
| `docs/verificacao.md` | Comandos de build, teste, lint, segurança e arquitetura, com alcance |
| `docs/roadmap.md` | Versões (tasks agrupadas por tema e risco) e status |
| `.claude/settings.json`, `.codex/config.toml`, `.agents/skills/` | Base dos dois clientes: nega leitura de segredos, ajustes locais, skills do projeto |
| `.github/workflows/*`, `scripts/ci/*` | CI rápida e completa, métricas, dependências (e pentest) |
| `.gitleaks.toml`, `.gitignore` | Scanner de segredos e arquivos que não entram no Git |
| `design/` (opcional) | Padrão visual do projeto |

## Fluxo de trabalho

![Fluxo por versão](docs/assets/fluxo-versao.svg)

Regras em [agents/rules.md](agents/rules.md#fluxo-por-versão-testes-em-todo-pr-revisão-na-promoção). **Princípio:** concentrar as verificações pesadas na promoção `dev → main`, em vez de revisar tudo a cada task.

| Branch | O que roda |
|---|---|
| `dev` | PR de task: **CI rápida** (testes do projeto, segredos, até 30 arquivos). Sem agentes de revisão. Merge com tudo verde |
| `main` | PR `dev → main`: **CI completa** (code, security, test, architecture, gate; pentest pela label) → **revisão humana → revisão por agentes**; merge com autorização explícita; CHANGELOG e roadmap entram no PR; depois de todo merge na `main` com a CI verde o workflow `tag-versao.yml` cria a tag `vX.Y.Z` (versão do `CHANGELOG.md`; sem entrada nova, PATCH seguinte), sem pedir autorização; release e deploy só com autorização |

1. **Planejamento (agentes):** roadmap por versão (tasks agrupadas por tema e risco), arquitetura, padrões, estratégia de testes.
2. **Implementação (Severino ou sessão principal):** tasks pequenas, testes das regras de negócio, PR para `dev`.
3. **Task concluída:** merge em `dev` com testes verdes, roadmap atualizado.
4. **Validação da versão:** skill `fechar-versao`: CI e scripts, revisão humana e então uma rodada combinada de revisão e QA (Neo, Mr. Robot e Jarvis pela superfície), no máximo 2 rodadas.
5. **Exceção de segurança:** PR para `dev` que toca autorização, segredos, hooks, permissões, CI ou migração destrutiva ganha rodada curta do Neo.

**Ideação e revisão (inspirado no Elephant & Goldfish, Google):** proposta, análise ou documento grande vai em arquivo, não no chat (Claude: artefato privado para facilitar a leitura; Codex: arquivo Markdown); ideia ampla começa com perguntas abertas e só aciona subagentes depois de o usuário confirmar a prontidão; as lentes rodam em paralelo (até três agentes, contexto novo); todo gate tem uma única pergunta, sem `(Recommended)`; a postura é crítica, sem elogio nem pedido de desculpas; achados são contestados (com evidência), escalados ao usuário, corrigidos ou descartados, e revisor que não rodou conta como "não executado". Regras em [agents/rules.md](agents/rules.md#interação-artefato-e-revisão). O ciclo de até 5 rodadas do EGM não foi adotado: vale o limite de duas.

Meta: no máximo 30–40% do esforço em planejamento e revisão, medida pelo workflow `metricas-fluxo` e pelo Spock. Esforço `low`/`medium` (Neo em `high`); a sessão principal do Claude usa Sonnet, e `/model opus` serve para mudança crítica.

## Agentes

![Agentes](docs/assets/agentes.svg)

| Papel | Quando entra |
|---|---|
| **Oráculo** | Sessão principal: classifica, implementa ou delega |
| **Sherlock · Yoda · Zima Blue** | Decidem: produto, arquitetura e interface |
| **Tyrion** | Comunicação, documentação, artefatos e diagramas |
| **Severino** | Implementação: código, testes e documentação afetada |
| **Jarvis** | Pipeline, deploy, recuperação, redes e observabilidade |
| **Neo · Patrick Jane · McQueen** | Revisam: segurança e triagem, QA, desempenho de sistema e de dados |
| **Mr. Robot** | Pentest e validação ofensiva (executa; Neo triagem) |
| **Spock** | Tokens por agente, skill e atividade; propostas semanais |

Definições em [agents/agentes/](agents/agentes/); adaptadores em `clientes/`. Detalhes: [agentes e skills](docs/guias/agentes-e-skills.md). Todo agente segue a **ficha de delegação** (tarefa, agente, skill, nível, aceite, escopo, orçamento) e a **verificação de chamada** antes de agir ([contrato](agents/agentes/README.md#ficha-de-delegação-e-verificação-de-chamada)); o fechamento registra retrabalho e tokens por entrega para a auditoria do Spock.

## Skills

![Skills](docs/assets/skills.svg)

42 skills globais e 6 do plugin `fluxo`. `refinar-tarefa` também planeja a sequência, `explorar-ideia` cobre o modo estressar decisão, `consultar-base` e `curar-fonte` são a porta de leitura e de entrada do acervo e `rodar-evals` mede com e sem a base. `documentar-projeto` explica requisitos, implementação e motivos registrados; `planejar-testes` define cenários, categorias, massa e quantidade por risco. O hook documental é opcional por projeto e solicita a skill à sessão principal. Só a descrição fica no contexto e o corpo carrega sob demanda. A `performance-audit` audita consultas, N+1, concorrência, resiliência e latência com medida (sem medida, o achado é hipótese); a `pentest` só roda por invocação explícita; a `fechar-versao` fecha o bloco; a `contexto-tarefa` mantém o quadro temporário `.contexto/<id>.md`, lido por várias sessões e subagentes, que vira handoff do ai-memory ao encerrar a tarefa; a `padrao-visual` aplica o padrão de interface.

## Hooks

| Hook | Evento | O que faz |
|---|---|---|
| ai-memory | Sessão, prompt, ferramentas, compactação, parada e subagentes (estes só no Claude) | Captura observações sanitizadas e entrega o handoff pendente |
| `marcar-memoria.sh` | SessionStart | Cria o `.ai-memory.toml` do repositório aberto |
| `expor-composicao.py` | SessionStart | Em projeto com `.puck/`, mostra o hash da composição do perfil ou o motivo da recusa; nunca bloqueia |
| `guarda-orcamento-sessao.py` | UserPromptSubmit e PreToolUse; também Stop no Codex | Avisa de 80 mil a 100 mil tokens de entrada e restringe as ferramentas acima de 100 mil; no Codex recusa pedidos novos acima do teto e pede o handoff na parada |
| `guarda-gate.py` | PreToolUse (Claude: Bash, Monitor, PowerShell e escrita; Codex: Bash) | Em repositório ativado (`.puck/gates.json`), push, `gh pr create` e `gh pr merge` dependem dos gates do fluxo; protege `.puck/estado`, os traces e a configuração dos clientes |
| `registrar-autoria-parecer.py` | SubagentStart e SubagentStop (Claude) | Opt-in `autoria_parecer: true`: vincula por hash o corpo do parecer a papel, tarefa e HEAD; o gate recusa hash ou recibo ausente/incompatível. Codex não captura essa autoria |
| `guarda-escrita-papel.py` | PreToolUse (Claude) | Fronteira de escrita, Bash e memória por papel; papel desconhecido fica somente leitura |
| `guarda-ficha-delegacao.py` | PreToolUse em Agent e Task (Claude) | Em repositório ativado, delegar a um papel exige a ficha completa, com a tarefa ativa da branch |
| `guarda-push-gitleaks.sh` | PreToolUse (Claude: Bash, Monitor e PowerShell; Codex: Bash) | Bloqueia `git push` com segredo nos commits a enviar |
| `guarda-acionamento-pentest.sh` | PreToolUse (Claude: Bash, Monitor e PowerShell; Codex: Bash) | Impede agentes de autorizar o próprio pentest ou de mexer em `vars`/`secrets` (melhor esforço) |
| `documentar-projeto.py` | Stop | Hook documental opcional por projeto: pede a skill `documentar-projeto` à sessão principal |
| `sincronizar-config.sh` | SessionEnd | Só coleta métricas locais de tokens |

Os hooks dependem do cliente e do ambiente local. A CI rápida verifica testes, sintaxe e segredos no PR. Consulte o guia abaixo para os limites de cada guarda e as diferenças entre Claude e Codex. O `alerta-sessao-longa.py` foi substituído pelo `guarda-orcamento-sessao.py` na v1.10.0. O `test_readme_hooks.py` confere a lista de scripts da tabela com os registros dos clientes.

Detalhes e servidor de memória: [hooks e memória](docs/guias/hooks-e-memoria.md).

## CI/CD

![CI/CD](docs/assets/ci-cd.svg)

- **CI rápida** (`ci-rapida.yml`, PR para `dev`) e **CI completa** (`ci.yml`, PR para `main`), determinísticas e sem LLM, com gate que bloqueia em falha, cancelamento ou ausência.
- **Dependências (diária):** `dependabot.yml` e `auditoria-dependencias.yml` abrem PR de atualização para `dev`; vulnerabilidade crítica abre também PR para `main`, com issue.
- **Pentest** (`pentest.yml`): só por disparo manual ou label do dono; ambiente efêmero, testes pela tela, ZAP, gate com a triagem do Neo.
- **Métricas do fluxo** (semanal): horas até o merge, commits depois da abertura, falhas de CI, participação de documentação.
- **CD:** não há publicação por padrão; quando configurada, publica só tags fechadas com `fechar-versao`.

Templates em [agents/templates/ci/](agents/templates/ci/); guia em [CI, pentest e dependências](docs/guias/ci-e-pentest.md).

## Padrão visual

[agents/templates/design/](agents/templates/design/): tokens CSS com 5 temas claro/escuro (contraste AA validado por script), componentes acessíveis com microinterações, animações que respeitam `prefers-reduced-motion`, paleta de comandos `Ctrl/⌘+K` e um exemplo navegável. Princípios: poucos cliques, telas descritivas, pouca burocracia e feedback imediato. A skill `padrao-visual` e o Zima Blue o aplicam.

## Memória, contexto e vários LLMs

- **ai-memory** compartilhado pelos dois clientes: observações, handoff entre sessões e páginas duráveis por projeto.
- **Quadro da tarefa** (`.contexto/<id>.md`, não versionado): contexto temporário compartilhado por sessões e subagentes; briefings apontam para ele e pedem só o delta.
- **Mesma tarefa em Claude e Codex:** identificador comum, estado vivo no PR, um escritor por arquivo e `memory_message_send` entre sessões (skill `paralelizar-agentes`).
- **Graphify:** avaliação em [docs/guias/graphify-avaliacao.md](docs/guias/graphify-avaliacao.md); recomendação de piloto mensurável, sem adoção global.

## Tokens e Spock

O custo é **turnos × contexto**. As regras de [economia de contexto](agents/rules.md#economia-de-contexto): leituras e buscas em paralelo, leitura por trecho, saída longa em arquivo, uma sessão por bloco com handoff e exploração ampla em subagente barato. O coletor local, sem LLM e sem conteúdo de conversa, mede tokens por agente, skill e atividade; toda segunda-feira o Spock prepara um PR com os achados. Metas de acompanhamento: até 6 turnos sem escrita por arquivo escrito e contexto médio de até 120k. Detalhes: [tokens e Spock](docs/guias/tokens-e-spock.md).

## Sincronização e segurança da própria configuração

- **Máquina → Git:** a rotina diária exporta numa worktree, passa o gitleaks com a configuração de `origin/main` e abre PR numa branch `sync/<host>` (para `dev`, quando existir). Nunca envia direto para `main`.
- **Git → máquina:** só `fetch` e aviso; `git pull --ff-only` e `manutencao/instalar.sh` são manuais, depois de revisar. Nada do repositório é executado automaticamente.
- `main` não tem proteção de branch neste plano; por isso os controles ficam do lado da máquina.

## Mais informações

- [Instalação, sincronização e manutenção](docs/guias/instalacao-e-sincronizacao.md) · [Agentes, skills e plugin](docs/guias/agentes-e-skills.md) · [Hooks, memória e MCPs](docs/guias/hooks-e-memoria.md)
- [CI, pentest e dependências](docs/guias/ci-e-pentest.md) · [Tokens e Spock](docs/guias/tokens-e-spock.md) · [Referências e licenças](docs/guias/referencias-e-licencas.md) · [Mapeamento das referências removidas](docs/guias/mapeamento-referencias.md)
- Contrato deste repositório: [docs/rules.md](docs/rules.md) · [docs/lib.md](docs/lib.md) · [docs/verificacao.md](docs/verificacao.md) · [guia de migração](docs/migracao-rules.md)
