# config-ia

Configuração pessoal de IA compartilhada entre **Claude Code** e **Codex**: instruções globais, agentes, skills, plugin `fluxo`, hooks e referências. Fonte de verdade na máquina: `~/.agents/`.

## Estrutura

| Pasta | Destino | Conteúdo |
|---|---|---|
| `agents/` | `~/.agents/` | `AGENTS.md` (instruções únicas), `agentes/` (Yoda, Severino, Patrick Jane, Neo, Jarvis, c4), `skills/` (20 globais), `plugins/fluxo` (7 skills adaptadas do superpowers), `hooks/` (guarda de push com gitleaks), `referencias/` (MinervaFinancas, Freya) |
| `claude/` | `~/.claude/` | `settings.json` (plugins, hooks) e adaptadores `agents/*.md` |
| `codex/` | `~/.codex/` | `config.toml` (agentes, plugins, MCP; sem confiança de projetos), `hooks.json`, `agents/*.toml` |

`~/.claude/CLAUDE.md` e `~/.codex/AGENTS.md` são links para `~/.agents/AGENTS.md`; as skills do Claude são links para `~/.agents/skills`.

## Uso

```bash
scripts/exportar.sh   # máquina → repo; depois revise o diff e faça commit
scripts/instalar.sh   # repo → máquina, com backup em ~/.config-ia-backup/
```

Caminhos do usuário são gravados como `__HOME__` e restaurados na instalação.

## Fora do repositório (de propósito)

Credenciais (`~/.codex/auth.json`, tokens em variáveis de ambiente como `AI_MEMORY_AUTH_TOKEN` e `NEON_API_KEY`), históricos de sessão, caches de plugins, confiança de projetos do Codex, `~/.agents/_arquivo/` e o binário/dados do ai-memory. Dependências externas: `gh`, `jq`, `rsync`, `python3`, `gitleaks` e o servidor ai-memory local.
