# hooks

Scripts executados pelos clientes (registrados em `clientes/*/settings.json` e `hooks.json`). Detalhes em [docs/guias/hooks-e-memoria.md](../../docs/guias/hooks-e-memoria.md).

| Arquivo | Evento | Função |
|---|---|---|
| `guarda-push-gitleaks.sh` | PreToolUse | Bloqueia `git push` com segredo nos commits não enviados |
| `gitleaks.toml` | (config) | Regras fixas usadas pela guarda de push |
| `guarda-acionamento-pentest.sh` | PreToolUse | Impede agente de autorizar pentest ou mexer nos controles do GitHub |
| `guarda-escrita-papel.py` | PreToolUse (Claude) | Fronteira por papel de subagente ou de `--agent` (`agent_type`), em três grupos: livres e sessão principal sem decisão; restritos (Yoda, Neo, Sherlock, McQueen, Tyrion, Spock) com allowlist de leitura, escrita confinada, Bash por papel (Neo livre; demais só acervo; Spock também o coletor em modo relatório) e leitura do ai-memory (`reasoning` só ausente ou `minimal`); Tyrion não escreve em `docs/agentes/` nem em `docs/rules.md`; qualquer outro papel somente leitura. Detalhes em [agentes/README.md](../agentes/README.md#decisões-desta-configuração). Fail-closed só para erro dentro do Python (timeout, python ausente ou SyntaxError passam, inclusive o Bash confinado); com payload ilegível nega se o texto trouxer um `agent_type` que não seja livre; o `scripts/acervo.py` do projeto roda como está; Bash do Neo não é confinado; prefixo de plugin é descartado; `workspace`/`project` das consultas à memória não são restringidos. `.contexto/.docflow` é negado; escrita sob `.contexto/` passa por checagem de segredo (regex de `contexto-tarefa.py`) só sobre o texto novo de cada chamada: edição fracionada, `github_pat_`, base64 e `content` não-string escapam, e a barreira final é o gitleaks no push |
| `guarda-gate.py` | PreToolUse (Claude: `Bash`, escrita; Codex: `Bash`) | Só em repositório com `.puck/gates.json` (árvore, HEAD ou origin): push, `gh pr create` e `gh pr merge` dependem dos gates do fluxo; protege `.puck/estado` e o desligamento das guardas; condução do fluxo só na sessão principal (Claude). Desligar: `PUCK_GUARDAS_FLUXO=0` no ambiente do cliente (só o dono). Melhor esforço: variáveis, aliases do git/gh, scripts intermediários, texto enviado a um shell por pipe, outras linguagens, timeout e python ausente passam; `apply_patch` do Codex não é coberto |
| `../scripts/alerta-sessao-longa.py` | UserPromptSubmit (Claude) | Alerta escalonado de sessão longa (lembrete ≥120k; handoff e sessão nova ≥150k), uma vez por faixa; nunca bloqueia |
| `marcar-memoria.sh` | SessionStart | Cria `.ai-memory.toml` para captura de memória |
| `sincronizar-config.sh` | SessionEnd | Coleta metadados locais de tokens, sem exportar nem commitar |
