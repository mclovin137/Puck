# Paridade dos clientes

Esta matriz compara os adaptadores versionados de Claude Code, Codex e, como cliente acompanhado ainda não validado, Gemini CLI ([situação](../../clientes/gemini/README.md)), sem definir um cliente primário. `registrado` indica um comando reconhecido no evento informado; o matcher condiciona seu acionamento. `ausente` indica que o registro falta ou usa um formato que o verificador não reconhece.

Antes de preparar uma versão minor, execute da raiz do Puck:

```bash
python3 -I agents/scripts/verificar-paridade-clientes.py --conferir
```

Sem `--conferir`, a saída é a matriz Markdown. `--json` produz o relatório estruturado, inclusive ao conferir. `--raiz DIR` permite examinar outra cópia do Puck. O comando só lê arquivos; não altera a instalação nem executa hooks, clientes, configurações ou chamadas de rede. Saídas: `0` leitura/conferência bem-sucedida; `1` bloco documental divergente ou sem marcadores únicos; `2` argumentos, arquivos ou estruturas inválidos. Uma diferença entre clientes é informativa e não provoca falha por si só.

Para atualizar a matriz, revise a saída sem `--conferir` e substitua o bloco entre os marcadores abaixo. A conferência cobre o inventário, as associações alias→adaptador e os registros reconhecidos. Matchers fora da lista conhecida aparecem pelo SHA-256, sem expor seu conteúdo.

<!-- paridade:inicio -->
| Inventário | Claude | Codex | Gemini |
| --- | --- | --- | --- |
| Adaptadores | 11 | 11 | 0 |
| Papéis normalizados | jarvis, mcqueen, mr-robot, neo, patrick-jane, severino, sherlock, spock, tyrion, yoda, zima-blue | jarvis, mcqueen, mr-robot, neo, patrick-jane, severino, sherlock, spock, tyrion, yoda, zima-blue | nenhum |
| Aliases com alvo válido | não se aplica | 11 | não se aplica |

| Alias Codex | Adaptador |
| --- | --- |
| jarvis | clientes/codex/agents/jarvis.toml |
| mcqueen | clientes/codex/agents/mcqueen.toml |
| mr-robot | clientes/codex/agents/mr_robot.toml |
| neo | clientes/codex/agents/neo.toml |
| patrick-jane | clientes/codex/agents/patrick_jane.toml |
| severino | clientes/codex/agents/severino.toml |
| sherlock | clientes/codex/agents/sherlock.toml |
| spock | clientes/codex/agents/spock.toml |
| tyrion | clientes/codex/agents/tyrion.toml |
| yoda | clientes/codex/agents/yoda.toml |
| zima-blue | clientes/codex/agents/zima_blue.toml |

| Capacidade | Claude | Codex | Gemini |
| --- | --- | --- | --- |
| composição | registrado: clientes/claude/settings.json:SessionStart (matcher=todos) | registrado: clientes/codex/hooks.json:SessionStart (matcher=todos) | ausente |
| guarda do fluxo | registrado: clientes/claude/settings.json:PreToolUse (matcher=Bash&#124;Monitor&#124;PowerShell&#124;Write&#124;Edit&#124;MultiEdit&#124;NotebookEdit) | registrado: clientes/codex/hooks.json:PreToolUse (matcher=^Bash$) | ausente |
| segredos no push | registrado: clientes/claude/settings.json:PreToolUse (matcher=Bash&#124;Monitor&#124;PowerShell) | registrado: clientes/codex/hooks.json:PreToolUse (matcher=^Bash$) | ausente |
| acionamento de pentest | registrado: clientes/claude/settings.json:PreToolUse (matcher=Bash&#124;Monitor&#124;PowerShell) | registrado: clientes/codex/hooks.json:PreToolUse (matcher=^Bash$) | ausente |
| ficha de delegação | registrado: clientes/claude/settings.json:PreToolUse (matcher=Agent&#124;Task) | ausente | ausente |
| escrita por papel | registrado: clientes/claude/settings.json:PreToolUse (matcher=todos) | ausente | ausente |
| alerta de sessão legado | ausente | ausente | ausente |
| orçamento no pedido | registrado: clientes/claude/settings.json:UserPromptSubmit (matcher=todos) | registrado: clientes/codex/hooks.json:UserPromptSubmit (matcher=todos) | ausente |
| orçamento nas ferramentas | registrado: clientes/claude/settings.json:PreToolUse (matcher=todos) | registrado: clientes/codex/hooks.json:PreToolUse (matcher=todos) | ausente |
| handoff por orçamento | ausente | registrado: clientes/codex/hooks.json:Stop (matcher=todos) | ausente |
| documentação | registrado: clientes/claude/settings.json:Stop (matcher=todos) | registrado: clientes/codex/hooks.json:Stop (matcher=todos) | ausente |
| coleta | registrado: clientes/claude/settings.json:SessionEnd (matcher=todos) | registrado: clientes/codex/hooks.json:SessionEnd (matcher=todos) | ausente |
| memória ao iniciar subagente | registrado: clientes/claude/settings.json:SubagentStart (matcher=todos) | ausente | sem evento |
| memória ao encerrar subagente | registrado: clientes/claude/settings.json:SubagentStop (matcher=todos) | ausente | sem evento |
| autoria do parecer | registrado: clientes/claude/settings.json:SubagentStop (matcher=todos) | ausente | sem evento |
<!-- paridade:fim -->

## Limites e pendências

- Os dois clientes têm adaptadores para os mesmos 11 papéis nesta configuração. A lista normaliza hífen e sublinhado; ferramentas e permissões precisam de conferência própria.
- O Codex tem diferenças nos registros de ficha de delegação, escrita por papel e eventos de subagentes. Os dois templates registram o orçamento no pedido e nas ferramentas. O registro de parada é próprio do Codex. A matriz confere a configuração estática.
- O reconhecimento aceita comandos diretos do catálogo com o marcador `__HOME__`, `python3` com `-I` opcional e eventos de memória identificados. Wrappers, expansões e comandos compostos ficam fora. Somente registros `type=command` são reconhecidos.
- Configuração registrada não comprova carregamento pelo cliente, correspondência dos matchers às ferramentas reais, bloqueio efetivo ou execução. Plugins, MCPs, autenticação e fronteiras de escrita em runtime exigem provas próprias nos clientes instalados.
- MCP do Figma (v1.13.0): no Claude Code a escrita exige `fileKey` presente em `docs/design/figma.json` via `guarda-escrita-papel.py`; no Codex (`clientes/codex/config.toml`) não há `guarda-escrita-papel.py`, portanto `[mcp_servers.figma]` permanece com `default_tools_approval_mode = "prompt"` (confirmação humana em toda chamada, leitura e escrita) até o smoke real com `codex mcp login figma`.
- A conferência é um comando local para a preparação da minor; não está ligada automaticamente a workflow ou release. A decisão sobre cliente primário permanece aberta.
