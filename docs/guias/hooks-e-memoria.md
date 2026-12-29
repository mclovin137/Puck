# Hooks, memória e MCPs

Guia detalhado; o resumo do projeto está no [README](../../README.md). Regras normativas: [agents/rules.md](../../agents/rules.md).

## Hooks

Em árvores grandes sob `/mnt/c`, a composição pode exceder o prazo de 9 s; prefira o sistema de arquivos do WSL. O aviso de prazo esgotado não aprova o perfil. [Medição e limites](../../agents/hooks/README.md#prazo-da-composição-em-árvores-grandes).

| Hook | Eventos | Claude | Codex | O que faz |
|---|---|---|---|---|
| ai-memory | SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, PreCompact, Stop, SessionEnd (+ SubagentStart/Stop no Claude) | ✅ binário fixado em `3.1.0` | ✅ binário fixado em `3.1.0` | Captura observações sanitizadas e entrega o handoff pendente ao iniciar |
| registrar-autoria-parecer | SubagentStart e SubagentStop | ✅ | ausente | Opt-in `autoria_parecer: true` congelado na base da tarefa. Registra somente papel, tarefa, HEAD e hash da saída em estado protegido; o gate estrito recusa hash ou recibo ausente/incompatível. Codex não captura autoria de subagente nesta configuração. |
| marcar-memoria | SessionStart (antes do ai-memory) | ✅ | ✅ | Cria `.ai-memory.toml` na raiz do repositório Git aberto que ainda não tem marcador, com workspace e projeto tirados do remote (`upstream` ou `origin`). Não sobrescreve marcador existente e ignora pastas fora de Git e a home. Com isso, o modo allowlist do ai-memory passa a capturar todo projeto novo |
| expor-composicao | SessionStart (depois do marcar-memoria) | ✅ | ✅ | Só em repositório Git com `.puck/` real (link é ignorado). A pasta aberta precisa estar dentro da raiz Git. Roda `~/.agents/scripts/verificar-perfil.py --composicao` sem shell e com prazo de até 9 s e põe no contexto uma linha: o hash completo da composição (com skills locais e sobrescritas, se houver), o motivo da recusa do perfil entre aspas e marcado como dado do repositório (só letras e números ASCII e `._/:,()-`, até 300 caracteres) ou "composição indisponível" com a causa. Sempre sai 0 e não grava nada |
| guarda-orcamento-sessao | UserPromptSubmit, PreToolUse e Stop | Pedido e ferramentas | Pedido, ferramentas e parada | Avisa a partir de 80 mil tokens de entrada e restringe operações acima de 100 mil. O contrato abaixo descreve o handoff e os limites da medição. |
| sincronizar-config | SessionEnd | ✅ | ✅ | Ao fim de cada sessão, em segundo plano, só coleta metadados de tokens (`monitor-tokens.py`). Não exporta, não commita e não faz push; a proposta de mudanças vai por PR na rotina diária. Log em `~/.local/state/Puck/sincronizar.log` |
| guarda-push-gitleaks | PreToolUse (Claude: `Bash\|Monitor\|PowerShell`; Codex: `Bash`) | ✅ | ✅ | Em `git push` (inclusive `git -C` e `git -c … push`), roda o gitleaks só nos commits ainda não enviados (`@{u}..HEAD`), com a configuração fixa `hooks/gitleaks.toml` e ignorando o `.gitleaks.toml` do repositório auditado; bloqueia (exit 2) se achar segredo. Respeita o `cwd` do hook. |
| guarda-acionamento-pentest | PreToolUse (Claude: `Bash\|Monitor\|PowerShell`; Codex: `Bash`) | ✅ | ✅ | Bloqueia (exit 2) agentes de alterar `vars`/`secrets`, disparar ou reexecutar workflows, aplicar a label `pentest`, criar alias do `gh`, extrair o token e chamar a API do GitHub direto; entrada ilegível bloqueia. **Melhor esforço**: o controle forte é um token de agente sem essas permissões e environment com aprovação |
| guarda-escrita-papel | PreToolUse (matcher vazio: todas as ferramentas) | ✅ | n/a | Usa `agent_type` do payload (dentro de subagente ou em sessão com `--agent`). Sessão principal e papéis livres (Severino, Jarvis, Patrick Jane, Zima Blue, Mr. Robot, Oráculo) passam. Yoda escreve só em `docs/adr`, `docs/arquitetura`, `.contexto`; Neo só em `.contexto`; Sherlock em `docs/prd`, `docs/cards`, `.contexto`; Tyrion em `docs` (exceto `docs/agentes/` e `docs/rules.md`), `.contexto`, `README.md` e `CHANGELOG.md` da raiz; McQueen e Spock não escrevem. Bash: Neo livre; demais restritos só `python3 scripts/acervo.py` com os subcomandos do papel (cwd na raiz, script regular, `.acervo.json`, sem metacaracteres de shell); Spock também `monitor-tokens.py --somente-relatorio` instalado, com `--json` e `--dias 1..90`. Leitura do ai-memory liberada por nome, sem `answer`, `global`, `scopes` ou `any_owner` e com `reasoning` só ausente ou `minimal`; o restante fora da allowlist é negado. Papel desconhecido (qualquer outro nome, inclusive agentes genéricos) fica somente leitura. Todos os campos de caminho são validados e o destino permitido não pode ser symlink. Erro dentro do Python nega para papel não livre identificável (fail-closed); timeout, python ausente ou SyntaxError deixam passar, inclusive o Bash confinado. A raiz vem de `CLAUDE_PROJECT_DIR` ou do `cwd`; caminhos diferenciam caixa (em /mnt/c isso é um limite). No Codex a fronteira é o sandbox. No Figma (v1.13.0): escrita e `generate_diagram` exigem `fileKey` registrado em `docs/design/figma.json`, para todo chamador; Tyrion lê e gera diagramas apenas em arquivos registrados. |
| guarda-gate | PreToolUse (Claude: `Bash\|Monitor\|PowerShell\|Write\|Edit\|MultiEdit\|NotebookEdit`; Codex: `^Bash$`) | ✅ | ✅ parcial | Análises completas sem repositório ativado (`.puck/gates.json`) passam; análise necessária incompleta por complexidade nega, mesmo sem confirmar ativação ([B2](../../agents/hooks/README.md#orçamento-do-guarda-gate-b2)). Nega (exit 2) push, abertura e merge de PR que não cumpram a etapa e os gates do fluxo; em repositório ativado, comandos com push, `gh pr`, `rm`, `git clean` ou citação de `.puck` precisam ser um comando único, sem glob, chaves ou `$'` (`2>&1` é aceito); `gh api` de escrita e troca de base de PR são negados. A configuração instalada (`~/.claude/settings*.json`, `~/.codex/**`, `~/.agents/**`) é só leitura para o agente, fora a execução de `~/.agents/scripts` e `~/.agents/skills/**`. Argumentos não literais em `git`/`gh` e texto citando `git`/`gh` entregue a outro programa são negados. Sem tarefa na branch, só diff leve passa: `git push` sem argumentos vale com upstream `origin/<branch atual>`, `gh pr create --head` só com a branch atual, e o agente mescla em `dev` com `--match-head-commit` quando o PR está aberto e todos os checks estão verdes (autorização do dono de 10/12/2026); PR a partir de `dev`/`main`/`master` e merge de promoção ficam com o dono. O agente não executa `manutencao/instalar.sh`, `exportar.sh` nem `sincronizar-diario.sh` de repositório ativado (caminho real, inclusive `bash -n`); ler e editar continua livre. Vale só depois de o dono instalar a versão correspondente; execução indireta (cópia, variáveis, outras linguagens, caminhos de PowerShell com `\`) não é coberta ([detalhes](../../agents/hooks/README.md)). No Codex não há `agent_type` nem cobertura de `apply_patch`. |
| guarda-ficha-delegacao | PreToolUse (Claude: `Agent\|Task`) | ✅ | ❌ | Sem efeito fora de repositório ativado. Nega (exit 2) delegação a um papel sem a ficha completa ([modelo](../../agents/templates/docs/ficha-delegacao.md)) ou com tarefa diferente da ativa na branch. Agentes genéricos e `SendMessage` não são cobertos. |
| documentar-projeto | Stop | ✅ | ✅ | Com opt-in explícito da raiz, reserva uma solicitação para a sessão principal com contexto fechado útil e pede à sessão ativa que execute a skill; usa `session_id` do payload comum dos dois clientes, nunca `thread_id` nem variável herdada. [Contrato Codex](https://learn.chatgpt.com/docs/hooks#common-input-fields) |

### Orçamento de sessão (RF22 e RNF06)

O hook usa a entrada da última resposta observada, com cache incluído. No Claude soma entrada nova, cache lido e cache escrito da resposta principal. No Codex lê a entrada do registro da thread ou do evento legado de uso. O aviso vai de 80.000 a 100.000 tokens, inclusive. Acima disso, o Claude permite o pedido que aciona o handoff e os dois clientes restringem as ferramentas cobertas pelo `PreToolUse`. O Codex também recusa novos pedidos acima do teto. No `Stop`, orienta o usuário a continuar em outra sessão por meio de `systemMessage`, sem forçar outro turno nem conferir o registro do handoff.

A leitura nativa (`Read`, `Grep`, `Glob`) e as ferramentas `memory_handoff_begin` e `memory_handoff_list` do ai-memory passam quando disponíveis. No Claude, as skills `ai-memory-handoff` e `contexto-tarefa` podem ser abertas sem argumentos. Em Bash, cabem apenas chamadas literais ao `contexto-tarefa.py` instalado, com `python3 -I`, caminho absoluto e os subcomandos `ler` ou `anotar`. Os demais hooks ainda decidem sobre essas chamadas.

O hook lê até 4 MiB finais de um arquivo regular do usuário e descarta a medida anterior à compactação registrada. Métrica indisponível passa sem decisão. O script não grava estado nem publica o conteúdo da transcrição. No ensaio com Claude Code 2.1.337, o evento PreToolUse ocorreu antes de o cliente gravar a medida do turno atual. O bloqueio ocorreu no turno seguinte, quando a medida acima do teto já estava disponível. Chamadas fora da cobertura do cliente e processos já iniciados ficam fora desse controle. Encerramento pela proxy, separação de sessões críticas e a meta média de contexto seguem como critérios do bloco da v1.10.0.

O script substitui o registro de `alerta-sessao-longa` nos templates. A configuração ativa muda quando o dono instala esta versão. Para voltar, o dono reinstala a configuração anterior. Referências de evento e cobertura dos clientes: [Claude Code](https://code.claude.com/docs/en/hooks) e [Codex](https://developers.openai.com/codex/hooks).

### Medição por tarefa e backup do banco de tokens

`contexto-tarefa.py novo <id> --task-id <T-n> --fase <fase>` grava o início e `encerrar --registrar` envia fase, início, fim e duração ao coletor. Trabalho que não entrega a mudança (infra, gates, avaliação, coordenação) usa `--fase overhead --categoria <categoria>`; o relatório `monitor-tokens.py --somente-relatorio --json` separa o overhead da implementação, alerta acima de 40% dos tokens da versão e alerta quando menos de 90% das respostas têm fase conhecida. `por_skill` informa os tokens da resposta que invocou cada skill (log do Claude). Pendência: o Codex só detecta skill por caminho `SKILL.md`; um hook PostToolUse da ferramenta Skill não foi criado.

O banco do coletor tem backup verificável: `monitor-tokens.py --backup <dir>` copia com a API de backup do SQLite (consistente mesmo com o banco em uso), grava `usage-<data>.sqlite3` com permissão 0600 e o `.sha256` ao lado; `--verificar-backup <arquivo>` confere o hash e o `integrity_check` (saída diferente de zero se falhar). Para restaurar, copie o arquivo verificado para `~/.local/state/puck/tokens/usage.sqlite3`. O agendamento fica a cargo do timer da rotina existente: basta incluir `--backup <dir>` seguido de `--verificar-backup` na unidade; esta versão não instala nem altera timer.

### Documentação ao encerrar uma tarefa

Escolhemos `Stop` porque ele pode pedir continuação na sessão ativa; `SessionEnd` encerra o ciclo e não oferece esse caminho para produzir o texto. Assim, o contexto curto chega ao mesmo agente, sem abrir outra CLI ou contratar uma API. Contratos: [Codex](https://learn.chatgpt.com/docs/hooks#stop) e [Claude Code](https://code.claude.com/docs/en/hooks#stop).

O opt-in é um arquivo declarativo na raiz Git do projeto: `.puck-documentacao.json` com exatamente `{"version":1,"enabled":true}`. Sem o arquivo, com JSON inválido ou em outra raiz, o hook não solicita nada. O recurso permanece desligado para os demais projetos.

Antes da tarefa, habilite o opt-in na raiz conforme o contrato acima. Para vincular uma tarefa nova à sessão principal, crie o quadro com identidade explícita; o helper não associa quadros que já existiam e não infere identidade por mtime ou variável herdada:

```sh
python3 ~/.agents/scripts/contexto-tarefa.py novo T-123 --principal --cliente codex --sessao <id-da-sessao>
```

No encerramento, passe os mesmos valores para preservar uma projeção breve das seções de objetivo, decisões, evidências e lacunas antes de apagar o quadro:

```sh
python3 ~/.agents/scripts/contexto-tarefa.py encerrar T-123 --resultado aceito --cliente codex --sessao <id-da-sessao>
```

O estado fica em `.contexto/.docflow/`, ignorado pelo Git e com permissão `0700`; guarda IDs de tarefa, hashes (incluindo hash da sessão), projeção útil e estado do ciclo, sem transcript. A identidade é local à raiz, cliente, sessão, tarefa e hash útil da revisão. Ao parar, o hook valida o payload do cliente, o opt-in, a raiz e o vínculo explícito, e reserva atomicamente uma única solicitação (`solicitado`). O texto fixo pede a skill e aponta para o helper instalado. A sessão consulta o contexto fechado assim:

```sh
python3 ~/.agents/scripts/contexto-tarefa.py documentacao-contexto T-123 --cliente codex --sessao <id-da-sessao> --revisao <sha256-da-revisao>
```

Concluir exige Markdown rastreado pelo índice Git (até 1 MiB), ou o ponteiro `.acervo.json` rastreado, com formato estrito do projeto (até 256 KiB). O helper registra o SHA-256 dos bytes, tipo e caminho; isso comprova a identidade do artefato, não revisão semântica. Não faz `git add` automático. Para `.acervo.json`, a sessão deve primeiro ler a fonte pelo leitor fixado e só então confirmar essa verificação:

```sh
python3 ~/.agents/scripts/contexto-tarefa.py documentacao-ack T-123 --cliente codex --sessao <id-da-sessao> --revisao <sha256-da-revisao> --artefato docs/guia.md
# Para o ponteiro externo: primeiro python3 scripts/acervo.py ler "<documento fixado>"
python3 ~/.agents/scripts/contexto-tarefa.py documentacao-ack T-123 --cliente codex --sessao <id-da-sessao> --revisao <sha256-da-revisao> --artefato .acervo.json --fonte-acervo-verificada
```

Use os mesmos `--cliente`, `--sessao` e `--revisao` que o hook colocou no comando de consulta; IDs de sessão devem ser UUID nativo ou `thread_...` ASCII, e a revisão é o SHA-256 completo exibido pelo hook. Não os recupere de variáveis herdadas nem substitua por um ID de outra tarefa/sessão. Ou dispense com uma justificativa limitada: `sem-atualizacao-util`, `sem-documentacao-versionada` ou `sem-evidencia-suficiente`, mantendo os mesmos três campos. O helper relê e confere o vínculo sob lock antes de consultar ou concluir. Isso evita misturar sessões e revisões; não autentica contra um processo malicioso com todas as permissões do mesmo usuário. A emissão do `block` significa apenas que a solicitação foi reservada; só `documentacao-ack` registra conclusão/dispensa e remove a projeção útil. Falhas e retomadas não criam solicitação repetida para a mesma revisão. Para reprocessar, a tarefa precisa ter novo contexto útil e novo vínculo explícito.

O hook ignora evento diferente de `Stop`, `stop_hook_active`, identidade ausente/ambígua, subagente, raiz ou configuração não confiável. Ele não chama modelo, rede, CLI de cliente ou comandos da configuração. Fixtures automatizadas não comprovam carregamento/execução real nos clientes; esse smoke depende das CLIs instaladas.

### Servidor de memória

O servidor ai-memory roda em Docker a partir de `infra/memoria/compose.yml` (projeto `ia-memoria`, imagem `akitaonrails/ai-memory:3.1.0` fixada por digest, porta `127.0.0.1:49374`, `restart: unless-stopped`, 192 MiB). Os dados ficam no host em `~/.local/share/ai-memory` (variável `AI_MEMORY_DIR`) e não entram no repositório. O `instalar.sh` sobe o container; manualmente: `docker compose -f infra/memoria/compose.yml up -d --wait`.

A captura funciona em modo allowlist: só repositórios com `.ai-memory.toml` gravam memória, e o hook `marcar-memoria` cria esse arquivo na primeira sessão. O marcador fica fora do `.gitignore` de propósito, para você decidir se faz commit dele. Como o hook roda em paralelo ao do ai-memory, o primeiro evento da primeira sessão de um projeto pode não ser gravado; os seguintes são.

## MCPs e plugins de terceiros

| Item | Claude Code | Codex | Observação |
|---|---|---|---|
| MCP `ai-memory` (local) | ✅ | ✅ | Exige token (MCP e API respondem 401 sem ele) e recusa Host externo (403); token em `AI_MEMORY_AUTH_TOKEN`, fora do repositório |
| MCP `context7` | ✅ pelo claude.ai | ✅ via `npx -y @upstash/context7-mcp` | Documentação atualizada de bibliotecas |
| MCP `iris` (por projeto) | opcional, `--com-iris` | manual | Leitura de perfis, rota e uso do gateway (loopback fixo por padrão; validação ponta a ponta pendente em IR2). Chave em `IRIS_MCP_TOKEN` ([ADR 005](../adr/005-iris-por-mcp.md)) |
| MCP `neon` | não | ✅ | Postgres remoto; token em `NEON_API_KEY` |
| Google Drive, Claude Docs | ✅ pelo claude.ai | não | Conectores da conta |
| Plugin `github@openai-curated` | não | ✅ | No Claude, usa-se o `gh` CLI |
| Plugins `superpowers` e `humanizer` | instalados e desativados | não | Substituídos pelo plugin `fluxo` e pela skill `humanizer` |
