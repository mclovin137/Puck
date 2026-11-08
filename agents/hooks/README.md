# hooks

Scripts executados pelos clientes (registrados em `clientes/*/settings.json` e `hooks.json`). Detalhes em [docs/guias/hooks-e-memoria.md](../../docs/guias/hooks-e-memoria.md).

| Arquivo | Evento | Função |
|---|---|---|
| `guarda-push-gitleaks.sh` | PreToolUse | Bloqueia `git push` com segredo nos commits não enviados |
| `gitleaks.toml` | (config) | Regras fixas usadas pela guarda de push |
| `guarda-acionamento-pentest.sh` | PreToolUse | Impede agente de autorizar pentest ou mexer nos controles do GitHub |
| `../scripts/alerta-sessao-longa.py` | UserPromptSubmit (Claude) | Avisa sessão longa (≥200 respostas ou ≥150k de contexto) e pede handoff; nunca bloqueia |
| `marcar-memoria.sh` | SessionStart | Cria `.ai-memory.toml` para captura de memória |
| `sincronizar-config.sh` | SessionEnd | Coleta metadados locais de tokens, sem exportar nem commitar |
