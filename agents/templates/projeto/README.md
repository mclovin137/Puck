# Template de projeto

Arquivos base para um projeto usar o Puck no Claude Code e no Codex. Aplicar com
`python3 ~/.agents/scripts/aplicar-template-projeto.py <projeto> [--com-pentest] [--com-cd] [--stack python|node|java|java-spring|java-quarkus] [--dry-run]`,
que **nunca sobrescreve** arquivo existente (lista o que manteve para revisão manual) e acrescenta
ao `.gitignore` só as linhas que faltam.

| Destino no projeto | Origem | Para quê |
|---|---|---|
| `AGENTS.md`, `CLAUDE.md` (`@AGENTS.md`) | aqui | Entrada para Codex e Claude, apontando para `docs/rules.md` |
| `.claude/settings.json` | aqui | Nega leitura de `.env`, chaves e `secrets/` pelo Claude |
| `.codex/config.toml` | aqui | Ajustes locais do Codex (só com projeto confiável) |
| `.agents/skills/README.md` | aqui | Onde criar skills próprias do projeto |
| `.gitleaks.toml`, linhas do `.gitignore` | aqui | Scanner de segredos e arquivos que não entram no Git |
| `scripts/ci/*-review.sh` | aqui | Revisões determinísticas da CI; **falham até serem adaptadas** |
| `.github/workflows/ci.yml`, `metricas-fluxo.yml` | `../ci/` | CI com gate e métricas de eficiência do fluxo |
| `docs/rules.md`, `docs/lib.md`, `docs/verificacao.md`, `docs/roadmap.md` | `../docs/` | Contrato, inventário de bibliotecas, comandos de verificação e roadmap (cada item = uma versão) |
| `.github/workflows/cd-production.yml`, `rollback.yml`, `scripts/cd/*.sh` (com `--com-cd`) | `../ci/cd/` | CD por tag e rollback manual; stubs falham até adaptar |
| `.github/workflows/pentest.yml`, `scripts/pentest/*`, `security/pentest/{escopo.json,triagem.json,ambiente.env}` (com `--com-pentest`) | `../ci/` | Pentest sob demanda (Mr. Robot); `seed.py`, `browser-security.mjs` e o compose **falham até serem adaptados** |

As opções `java-spring` e `java-quarkus` instalam esqueletos Maven separados em Java 21 e reutilizam os scripts Maven da opção `java`. A opção `java` continua sendo o esqueleto genérico.

Depois de aplicar: preencher os campos `<...>` dos docs, adaptar `scripts/ci/*` à stack e abrir PR. O `.ai-memory.toml` é criado pelo hook `marcar-memoria` ao abrir a sessão.
