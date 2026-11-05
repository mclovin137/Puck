# Instalação, sincronização e manutenção

Guia detalhado; o resumo do projeto está no [README](../../README.md). Regras normativas: [agents/rules.md](../../agents/rules.md).

## Como funciona

A fonte de verdade na máquina é `~/.agents/`. As duas ferramentas leem dela, diretamente ou por links (as três skills `ai-memory-*` são exceção: o instalador do ai-memory mantém uma cópia própria em cada ferramenta; `~/.claude/skills/synced/` traz as skills da conta claude.ai):

```text
~/.agents/
├── AGENTS.md              ← instruções globais únicas
│     ├── ~/.claude/CLAUDE.md   (link)
│     └── ~/.codex/AGENTS.md    (link)
├── agentes/               ← definições canônicas dos 11 papéis (neo/ e ultron/ com material de apoio)
│     ├── ~/.claude/agents/*.md      (adaptadores finos)
│     └── ~/.codex/agents/*.toml     (adaptadores finos + [agents.*] no config.toml)
├── skills/                ← 25 skills globais
│     ├── ~/.claude/skills/<nome>    (links)
│     └── Codex lê ~/.agents/skills diretamente
├── plugins/fluxo/         ← plugin com 7 skills, instalado nos dois como fluxo@pessoal
├── hooks/                 ← guarda de push (gitleaks), guarda de acionamento do pentest, memória e coleta
├── templates/             ← modelos copiáveis: CI, pentest e docs/ padrão
├── scripts/               ← runtime instalado: classificador, coletor de tokens, auditoria semanal
├── templates/             ← CI, pentest e modelos de docs para projetos
└── referencias/           ← playbook documental e doadores (Minerva, Freya)
```

Precedência, da maior para a menor: instruções atuais do usuário → regras do projeto (`AGENTS.md`/`CLAUDE.md` do repositório) → skill ou agente do projeto com o mesmo nome → esta configuração global. Cada skill global começa dizendo para usar a versão do projeto, se existir.

| Pasta do repositório | Destino | Conteúdo |
|---|---|---|
| `agents/` | `~/.agents/` | Tudo acima |
| `clientes/claude/settings.json` | `~/.claude/settings.json` | Plugins habilitados, hooks e preferências |
| `clientes/claude/agents/` | `~/.claude/agents/` | Adaptadores dos agentes (modelo, esforço `medium` e ferramentas) |
| `clientes/codex/config.toml` | `~/.codex/config.toml` | Modelo, plugins, agentes, MCPs e marketplace local (sem a confiança de projetos) |
| `clientes/codex/hooks.json` | `~/.codex/hooks.json` | Hooks do ai-memory e a guarda de push |
| `clientes/codex/agents/` | `~/.codex/agents/` | Adaptadores dos agentes (esforço `medium`, sandbox) |
| `manutencao/` | fica no repositório | `exportar.sh` e `instalar.sh` |

## Instalação e sincronização

Pré-requisitos: `claude`, `codex`, `gh`, `jq`, `rsync`, `python3`, `git`, `gitleaks` (em `PATH` ou `~/.local/bin`), o servidor ai-memory local (hooks e MCP de memória) e, para a skill `agent-browser`, o CLI `agent-browser` (`npm i -g agent-browser && agent-browser install`).

```bash
git clone https://github.com/mclovin137/config-ia.git && cd config-ia
manutencao/instalar.sh      # repositório → máquina
```

O `instalar.sh`:
1. guarda uma cópia do que já existir em `~/.config-ia-backup/<data>/`;
2. copia `agents/`, `clientes/claude/` e `clientes/codex/`, trocando o marcador `__HOME__` pelo `$HOME` real;
3. preserva no `config.toml` os blocos locais `[projects.*]`, `[hooks.state.*]`, `[notice]` e `[tui]`;
4. recria os links de `CLAUDE.md`, `AGENTS.md` e das skills do Claude;
5. versiona o plugin `fluxo` com Git (o marketplace local do Codex exige isso) e o instala nos dois.

Depois, reinicie o Claude Code e o Codex. Na primeira execução, o Codex pode pedir aprovação do hook novo.

O `instalar.sh` também ativa o timer systemd de usuário `config-ia-sincronizar.timer`, que roda uma vez por dia a **cópia instalada** `~/.local/lib/config-ia/sincronizar-diario.sh` (com `Persistent=true`, recupera a execução perdida se o WSL estava desligado). **Nada do repositório é executado nem instalado automaticamente**, porque `main` não tem proteção de branch garantida. A rotina só faz `fetch` e avisa quando `origin/main` tem commits novos; você revisa, faz `git pull --ff-only` e roda `manutencao/instalar.sh`. Só quando a máquina está instalada no SHA de `origin/main` (`~/.local/state/config-ia/instalado.sha`) ela exporta a máquina numa worktree isolada com o exportador instalado e, se houver diferença, passa o gitleaks (configuração de `origin/main`), commita na branch `sync/<host>-<data>` e abre PR. Nada é enviado direto para `main`, e um PR de sincronização pendente impede outro. Log em `~/.local/state/config-ia/sincronizar-diario.log`; estado com `systemctl --user list-timers config-ia-sincronizar.timer`; execução manual com `systemctl --user start config-ia-sincronizar.service`.

### Sincronização local ↔ Git

| Sentido | Como acontece | O que conferir |
| --- | --- | --- |
| Máquina → repositório local | `manutencao/exportar.sh` copia `~/.agents`, adaptadores e configurações gerenciadas | O exportador usa `rsync --delete` nos diretórios gerenciados: revise o diff; não execute sobre mudanças do repositório que ainda quer preservar |
| Repositório local → GitHub | Commit e push explícitos em branch própria; ou rotina diária, que só envia a branch `sync/<host>-<data>` e abre PR | Gitleaks antes do commit e guarda antes do push; nada vai direto para `main`; sem force-push nem merge automático |
| GitHub → repositório local | `git fetch` e integração da `main` | A rotina diária só faz `fetch` e avisa; a integração é manual, com `pull --ff-only` e árvore limpa, seguida de `manutencao/instalar.sh` |
| Repositório local → clientes | `manutencao/instalar.sh` | Backup por caminho, preservação das seções locais do Codex, links e atualização do cache do plugin; reinicie os clientes |

O hook de fim de sessão só coleta métricas, em qualquer branch: não exporta, não commita e não envia nada.

A rotina diária coleta métricas com o coletor instalado, faz `fetch` de `origin/main` sem integrar e, se a máquina estiver instalada nesse SHA, exporta numa worktree isolada, commita após o scanner na branch `sync/<host>-<data>` e abre PR. Só roda com a cópia de trabalho em `main`, nunca envia para `main` e nunca executa código vindo do repositório.

Para enviar uma mudança local de configuração, dentro deste repositório e em branch própria:

```bash
manutencao/exportar.sh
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
manutencao/instalar.sh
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

## Manutenção

- Nova skill: use `escrever-skills`. Primeiro veja se uma existente cobre o caso; crie em `~/.agents/skills/<nome>/`, crie o link em `~/.claude/skills/` e rode `exportar.sh`.
- Plugin `fluxo`: edite em `~/.agents/plugins/fluxo`, aumente a `version` nos dois `plugin.json`, faça commit no repositório do plugin e depois rode `claude plugin marketplace update pessoal && claude plugin update fluxo@pessoal` e `codex plugin add fluxo@pessoal`.
- Agentes: edite o canônico em `~/.agents/agentes/`. Adaptadores só mudam se mudar descrição, ferramentas ou sandbox.
- Referências: são cópias fixadas por commit. Atualize de propósito, nunca no meio de uma tarefa.
- O que foi removido: fica em `~/.agents/_arquivo/<data>/`, fora do repositório, para quem quiser reverter.

## O que fica fora do repositório

Credenciais (`~/.codex/auth.json` e os valores de `AI_MEMORY_AUTH_TOKEN`, `NEON_API_KEY` e similares), históricos de sessão, caches de plugins, a confiança de projetos e o estado de hooks do Codex, `~/.agents/_arquivo/`, `.git` internos e o binário e os dados do ai-memory. Antes de cada commit, o gitleaks verifica o diretório e a guarda de push verifica os commits.
