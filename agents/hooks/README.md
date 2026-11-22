# hooks

Scripts executados pelos clientes (registrados em `clientes/*/settings.json` e `hooks.json`). Detalhes em [docs/guias/hooks-e-memoria.md](../../docs/guias/hooks-e-memoria.md).

| Arquivo | Evento | Função |
|---|---|---|
| `guarda-push-gitleaks.sh` | PreToolUse | Bloqueia `git push` com segredo nos commits não enviados |
| `gitleaks.toml` | (config) | Regras fixas usadas pela guarda de push |
| `guarda-acionamento-pentest.sh` | PreToolUse | Impede agente de autorizar pentest ou mexer nos controles do GitHub |
| `guarda-escrita-papel.py` | PreToolUse (Claude) | Fronteira de escrita por papel de subagente (`agent_type`): Yoda, Neo, Sherlock em diretórios fixos; McQueen e Spock sem escrita (atlas e horus ficam restritos por compatibilidade até a v1.4.0); Bash livre só para Neo e Spock; Yoda só `python3 scripts/acervo.py buscar|ler|inicio` sem metacaracteres de shell e com cwd na raiz (script regular, `.acervo.json` presente); esse Bash depende só do hook, que falha aberto em timeout, python ausente ou SyntaxError, e o `scripts/acervo.py` do projeto revisado roda como está (código do próprio repositório). Allowlist de ferramentas para esses papéis (Monitor, PowerShell, `mcp__*` negados). Fail-closed só para erro dentro do Python (timeout, python ausente ou SyntaxError passam); Bash de Neo/Spock não é confinado. `.contexto/.docflow` é negado; escrita sob `.contexto/` passa por checagem de segredo (regex de `contexto-tarefa.py`) só sobre o texto novo de cada chamada: edição fracionada, `github_pat_`, base64 e `content` não-string escapam, e a barreira final é o gitleaks no push |
| `../scripts/alerta-sessao-longa.py` | UserPromptSubmit (Claude) | Alerta escalonado de sessão longa (lembrete ≥120k; handoff e sessão nova ≥150k), uma vez por faixa; nunca bloqueia |
| `marcar-memoria.sh` | SessionStart | Cria `.ai-memory.toml` para captura de memória |
| `sincronizar-config.sh` | SessionEnd | Coleta metadados locais de tokens, sem exportar nem commitar |
