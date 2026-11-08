# Hooks, memória e MCPs

Guia detalhado; o resumo do projeto está no [README](../../README.md). Regras normativas: [agents/rules.md](../../agents/rules.md).

## Hooks

| Hook | Eventos | Claude | Codex | O que faz |
|---|---|---|---|---|
| ai-memory | SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, PreCompact, Stop, SessionEnd (+ SubagentStart/Stop no Claude) | ✅ binário fixado em `3.1.0` | ✅ binário fixado em `3.1.0` | Captura observações sanitizadas e entrega o handoff pendente ao iniciar |
| marcar-memoria | SessionStart (antes do ai-memory) | ✅ | ✅ | Cria `.ai-memory.toml` na raiz do repositório Git aberto que ainda não tem marcador, com workspace e projeto tirados do remote (`upstream` ou `origin`). Não sobrescreve marcador existente e ignora pastas fora de Git e a home. Com isso, o modo allowlist do ai-memory passa a capturar todo projeto novo |
| alerta-sessao-longa | UserPromptSubmit | ✅ | — | Avisa quando a sessão passa de 200 respostas ou 150k de contexto (no máximo uma vez a cada 25 respostas) e pede handoff e compactação da conversa, sem parar o trabalho; nunca bloqueia. Só a sessão principal do Claude; subagentes seguem o orçamento da ficha de delegação |
| sincronizar-config | SessionEnd | ✅ | ✅ | Ao fim de cada sessão, em segundo plano, só coleta metadados de tokens (`monitor-tokens.py`). Não exporta, não commita e não faz push; a proposta de mudanças vai por PR na rotina diária. Log em `~/.local/state/Puck/sincronizar.log` |
| guarda-push-gitleaks | PreToolUse (matcher `Bash` nos dois clientes) | ✅ | ✅ | Em `git push` (inclusive `git -C` e `git -c … push`), roda o gitleaks só nos commits ainda não enviados (`@{u}..HEAD`), com a configuração fixa `hooks/gitleaks.toml` e ignorando o `.gitleaks.toml` do repositório auditado; bloqueia (exit 2) se achar segredo. Respeita o `cwd` do hook. |
| guarda-acionamento-pentest | PreToolUse (matcher `Bash`) | ✅ | ✅ | Bloqueia (exit 2) agentes de alterar `vars`/`secrets`, disparar ou reexecutar workflows, aplicar a label `pentest`, criar alias do `gh`, extrair o token e chamar a API do GitHub direto; entrada ilegível bloqueia. **Melhor esforço**: o controle forte é um token de agente sem essas permissões e environment com aprovação |

### Servidor de memória

O servidor ai-memory roda em Docker a partir de `infra/memoria/compose.yml` (projeto `ia-memoria`, imagem `akitaonrails/ai-memory:3.1.0` fixada por digest, porta `127.0.0.1:49374`, `restart: unless-stopped`, 192 MiB). Os dados ficam no host em `~/.local/share/ai-memory` (variável `AI_MEMORY_DIR`) e não entram no repositório. O `instalar.sh` sobe o container; manualmente: `docker compose -f infra/memoria/compose.yml up -d --wait`.

A captura funciona em modo allowlist: só repositórios com `.ai-memory.toml` gravam memória, e o hook `marcar-memoria` cria esse arquivo na primeira sessão. O marcador fica fora do `.gitignore` de propósito, para você decidir se faz commit dele. Como o hook roda em paralelo ao do ai-memory, o primeiro evento da primeira sessão de um projeto pode não ser gravado; os seguintes são.

## MCPs e plugins de terceiros

| Item | Claude Code | Codex | Observação |
|---|---|---|---|
| MCP `ai-memory` (local) | ✅ | ✅ | Exige token (MCP e API respondem 401 sem ele) e recusa Host externo (403); token em `AI_MEMORY_AUTH_TOKEN`, fora do repositório |
| MCP `context7` | ✅ pelo claude.ai | ✅ via `npx -y @upstash/context7-mcp` | Documentação atualizada de bibliotecas |
| MCP `neon` | não | ✅ | Postgres remoto; token em `NEON_API_KEY` |
| Google Drive, Claude Docs | ✅ pelo claude.ai | não | Conectores da conta |
| Plugin `github@openai-curated` | não | ✅ | No Claude, usa-se o `gh` CLI |
| Plugins `superpowers` e `humanizer` | instalados e desativados | não | Substituídos pelo plugin `fluxo` e pela skill `humanizer` |
