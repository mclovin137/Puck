# Gemini CLI (cliente acompanhado, INC-05)

O Gemini entra como terceiro cliente, por decisão do dono de 12/12/2026. O cliente de referência continua sendo o Claude Code. Por enquanto, nada desta pasta foi validado com o Gemini CLI real.

## Situação

- **Adaptadores de papel:** nenhum. A pasta `agents/` só deve ser criada depois de validar subagentes no Gemini.
- **Hooks:** nenhum registrado. Não há `settings.json` porque os hooks do Puck leem `tool_name` e `tool_input` no formato do Claude e do Codex. O Gemini usa outros nomes de ferramenta (`run_shell_command`, `write_file`, `replace`), então ligar os hooks sem adaptar a leitura deixaria guardas sem efeito.
- **Tokens:** a coleta está no `monitor-tokens.py --gemini-dir` (v1.14.0, ainda não validada com o Gemini CLI real).

## Eventos equivalentes

A matriz de [paridade](../../docs/guias/paridade-clientes.md) traduz os eventos assim, conforme a documentação de hooks do gemini-cli:

| Claude/Codex | Gemini |
|---|---|
| `SessionStart` | `SessionStart` |
| `PreToolUse` | `BeforeTool` |
| `UserPromptSubmit` | `BeforeAgent` |
| `Stop` | `AfterAgent` |
| `SessionEnd` | `SessionEnd` |
| `SubagentStart` e `SubagentStop` | sem evento: a matriz mostra "sem evento" |

## Para validar

1. Rodar o Gemini CLI numa máquina descartável e capturar um payload de `BeforeTool` para `run_shell_command` e para `write_file`, sem conteúdo do projeto.
2. Adaptar a leitura de `tool_name`/`tool_input` no `guarda-gate` e no `guarda-push-gitleaks.sh`, com testes de payload.
3. Só então criar `settings.json` com os registros e regenerar a matriz.
