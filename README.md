# config-ia

Meu template de IA: instruções, agentes, skills, hooks, fluxos e defaults de CI usados ao mesmo tempo pelo **Claude Code** e pelo **Codex**. Uma definição canônica serve aos dois clientes, a memória entre sessões (ai-memory) evita perda de contexto, e mais de um LLM pode trabalhar na mesma tarefa sem refazer o trabalho do outro.

## Prioridades

**Segurança > desempenho > qualidade de código > tempo de desenvolvimento.** Em conflito vence a anterior, em todo projeto e agente.

- Economia de tokens ou prazo nunca dispensam a verificação de segurança exigida.
- Ganho de desempenho que reduza um controle de segurança é rejeitado.
- Projetos registram essa ordem no próprio `docs/rules.md`.

Detalhes em [agents/rules.md](agents/rules.md#ordem-de-prioridades).

## Visão visual da governança

![Mapa de governança dos agentes](docs/assets/governanca-agentes.svg)

O **Oráculo** (sessão principal) classifica o risco e implementa ou delega a 10 especialistas acionados por gatilho. O pentest é feito em dupla: o Neo mapeia a superfície e faz a triagem, o Mr. Robot testa, e o acionamento é sempre do dono. O mapa é gerado por `manutencao/gerar-governanca-svg.py`. O detalhe dos papéis está em [docs/governanca-agentes.md](docs/governanca-agentes.md).

## Estrutura de pastas

```text
config-ia/
├── agents/                 → instalado em ~/.agents (fonte única para Claude e Codex)
│   ├── AGENTS.md, rules.md   instruções globais e política canônica
│   ├── agentes/              11 papéis; neo/ e ultron/ com material de apoio sob demanda
│   ├── skills/               25 skills globais (SKILL.md autossuficiente; UPSTREAM.md é histórico)
│   ├── plugins/fluxo/        plugin fluxo@pessoal (7 skills de processo)
│   ├── hooks/                guardas (push com gitleaks, acionamento do pentest), memória, coleta
│   ├── scripts/              runtime instalado: classificador, coletor de tokens, auditoria semanal + testes
│   ├── templates/            para projetos: ci/ (CI e pentest), docs/ (modelos de rules, lib, verificacao)
│   └── referencias/          playbook documental e doadores (snapshots Minerva e Freya)
├── clientes/
│   ├── claude/               adaptadores (agents/*.md) e settings.json → ~/.claude
│   └── codex/                adaptadores (agents/*.toml), config.toml, hooks.json → ~/.codex
├── manutencao/               instalar, exportar, sincronizar, verificar, revisar arquitetura, gerar o mapa
├── infra/                    timers systemd e compose do servidor de memória
├── docs/                     rules.md, lib.md, verificacao.md, governança, guias/ e assets/
└── .github/workflows/        CI deste repositório
```

## Início rápido

```bash
git clone https://github.com/mclovin137/config-ia.git && cd config-ia
manutencao/instalar.sh        # repositório → máquina (com backup em ~/.config-ia-backup)
```

Pré-requisitos e o passo a passo estão em [instalação e sincronização](docs/guias/instalacao-e-sincronizacao.md). Depois de instalar, reinicie o Claude Code e o Codex.

## Arquivos padrão de cada projeto

| Arquivo | Para quê |
|---|---|
| `AGENTS.md` (e `CLAUDE.md`, se existir) | Ponteiro para `docs/rules.md` |
| `docs/rules.md` | Contrato local: prioridades, governança, restrições e particularidades |
| `docs/lib.md` | Bibliotecas conferidas nos manifests/lockfiles, com versão, finalidade e estado |
| `docs/verificacao.md` | Comandos de build, teste, lint, segurança e arquitetura, com alcance (sem logs) |
| `.ai-memory.toml` | Escopo da memória do projeto (criado pelo hook `marcar-memoria`) |

Os modelos ficam em [agents/templates/docs/](agents/templates/docs/). A skill `adequar-projeto` migra um projeto existente para esse padrão.

## Fluxo de trabalho

1. **Entender e classificar.** O Oráculo propõe o nível, e `classificar-mudanca.py` calcula os pisos por caminho; vale o maior rigor.
   - **Leve:** prova pertinente, sem especialistas obrigatórios.
   - **Normal:** testes afetados e uma revisão independente.
   - **Crítica:** revisão e QA independentes, mais Neo (segurança) e Jarvis (operação) por gatilho.
2. **Implementar** com TDD quando há regra de negócio ou bug reproduzível. Refinar e planejar só quando houver necessidade, uma vez por bloco.
3. **Verificar** com evidência atual: testes, CI e revisores. Teste verde não prova correção geral.
4. **Entregar por PR.** Merge, release, push forçado e custo novo exigem autorização explícita.

Esforço `low`/`medium` (teto `medium`). A exceção é o Neo, em `high`, por segurança. A sessão principal do Claude usa Sonnet; troque com `/model opus` em mudança crítica.

## Agentes

| Papel | Quando entra |
|---|---|
| **Oráculo** | Sessão principal: classifica, implementa ou delega |
| **Yoda** | Arquitetura, fronteiras, contratos e ADRs |
| **Severino** | Implementação: código, testes e documentação afetada |
| **Patrick Jane** | Estratégia de testes e QA independente de mudança crítica |
| **Neo** | Revisão de segurança, mapa de superfície e triagem do pentest, investigação de redes |
| **Mr. Robot** | CI/CD de pentest e testes de segurança pela tela, em ambiente efêmero |
| **Jarvis** | Ambiente, deploy, recuperação e observabilidade |
| **Leonardo da Vinci** | Diagramas C4 a partir de fontes verificáveis |
| **Sherlock** | Problema, escopo e critérios de aceite de produto |
| **Zima Blue** | UX/UI, acessibilidade e Figma |
| **Ultron** | Tokens por agente, skill e atividade; propostas semanais |

As definições canônicas estão em [agents/agentes/](agents/agentes/), e os adaptadores em `clientes/`. Detalhes em [agentes e skills](docs/guias/agentes-e-skills.md).

## Skills

As skills são carregadas sob demanda e só a descrição fica sempre no contexto. Grupos principais:

| Grupo | Skills |
|---|---|
| Entender e decidir | `refinar-tarefa`, `mapear-codebase`, `iss-audit`, `grilling`, `deep-research` |
| Documentar | `gerar-prd`, `gerar-hld`, `gerar-adr`, `humanizer` |
| Construir | `padroes-backend`, `tdd-workflow`, `criar-migration`, `e2e-testing`, `agent-browser` |
| Validar e entregar | `entregar-tarefa`, `pr-audit`, `security-audit`, `diagnosticar-ci`, `loop-engineering` |
| Segurança ofensiva | `pentest` (só por invocação explícita, executada pelo Mr. Robot) |
| Projeto e memória | `adequar-projeto`, `ai-memory-retrieval`, `ai-memory-handoff`, `ai-memory-durable-pages` |
| Plugin `fluxo` | `depurar-sistematicamente`, `explorar-ideia`, `planejar-implementacao`, `paralelizar-agentes`, `receber-revisao`, `verificar-antes-de-concluir`, `escrever-skills` |

## Hooks

| Hook | Evento | O que faz |
|---|---|---|
| ai-memory | Sessão, prompt, ferramentas, compactação, subagentes | Captura observações sanitizadas e entrega o handoff pendente |
| `marcar-memoria.sh` | SessionStart | Cria o `.ai-memory.toml` do repositório aberto |
| `guarda-push-gitleaks.sh` | PreToolUse (Bash) | Bloqueia `git push` com segredo nos commits a enviar |
| `guarda-acionamento-pentest.sh` | PreToolUse (Bash) | Impede agentes de autorizar o próprio pentest ou de mexer em `vars`/`secrets` (melhor esforço) |
| `sincronizar-config.sh` | SessionEnd | Só coleta métricas locais de tokens |

Detalhes, servidor de memória e MCPs em [hooks e memória](docs/guias/hooks-e-memoria.md).

## CI/CD

- **CI deste repositório** (`.github/workflows/ci.yml`): `code-review`, `security-review`, `test-review` e `architecture-review` determinísticos, mais um `gate` que bloqueia em falha, cancelamento ou ausência. Não há LLM nos checks.
- **Templates para projetos** ([agents/templates/ci/](agents/templates/ci/)): `ci.yml`, que fecha em falha, e `pentest.yml`, que só roda por disparo manual ou label `pentest` do dono.
  - Sequência do pentest: preflight → gates estáticos → ambiente efêmero com seed → testes pela tela (Playwright) → ZAP com limites → gate com a triagem do Neo → teardown.
  - Os guardrails vêm da base do PR, e os testes são idempotentes e autônomos.
- **CD:** não há publicação por padrão. Ela é configurada por projeto depois de declarar alvo, recuperação e aprovação.

Detalhes em [CI, pentest e arquivos padrão](docs/guias/ci-e-pentest.md).

## Memória, continuidade e vários LLMs

- O ai-memory, compartilhado pelos dois clientes, guarda observações, handoff entre sessões e páginas duráveis por projeto.
- Na mesma tarefa em Claude e Codex: identificador comum (issue, PR ou branch), estado vivo no PR, um escritor por arquivo e aviso entre sessões com `memory_message_send`. Detalhes na skill `paralelizar-agentes`.
- Quem retoma o trabalho consulta `memory_handoff_list` e o PR antes de agir.

## Tokens e Ultron

O custo é **turnos × contexto**. As regras de [economia de contexto](agents/rules.md#economia-de-contexto) pedem:
- leituras e buscas em paralelo;
- leitura por trecho;
- saída longa em arquivo;
- uma sessão por bloco, com handoff;
- exploração ampla em subagente barato.

O coletor local, sem LLM e sem conteúdo de conversa, mede tokens por agente, skill e atividade (código, teste, documentação, configuração e sem escrita). Toda segunda-feira o Ultron prepara um PR com os achados. As metas de acompanhamento são até 6 turnos sem escrita por arquivo escrito e contexto médio de até 120k. Detalhes em [tokens e Ultron](docs/guias/tokens-e-ultron.md).

## Sincronização e segurança da própria configuração

- **Máquina → Git:** a rotina diária exporta numa worktree, passa o gitleaks com a configuração de `origin/main` e abre PR numa branch `sync/<host>`. Nunca envia direto para `main`.
- **Git → máquina:** só `fetch` e aviso. `git pull --ff-only` e `manutencao/instalar.sh` são manuais, depois de revisar.
- Nada do repositório é executado automaticamente; as rotinas rodam das cópias instaladas.
- `main` não tem proteção de branch neste plano. Por isso esses controles ficam do lado da máquina.

## Mais informações

- [Instalação, sincronização e manutenção](docs/guias/instalacao-e-sincronizacao.md)
- [Agentes, skills e plugin](docs/guias/agentes-e-skills.md)
- [Hooks, memória e MCPs](docs/guias/hooks-e-memoria.md)
- [CI, pentest e arquivos padrão](docs/guias/ci-e-pentest.md)
- [Economia de tokens e Ultron](docs/guias/tokens-e-ultron.md)
- [Referências, playbooks e licenças](docs/guias/referencias-e-licencas.md)
- Contrato deste repositório: [docs/rules.md](docs/rules.md) · [docs/lib.md](docs/lib.md) · [docs/verificacao.md](docs/verificacao.md)
