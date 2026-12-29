# Templates

Modelos copiáveis para projetos consumidores. São ponto de partida: adapte à stack e ao risco do projeto antes de adotar; nada aqui cria obrigação por existir. Instalados em `~/.agents/templates/`.

| Pasta | Conteúdo | Como usar |
|---|---|---|
| `ci/` | `ci.yml` (code/security/test/architecture review com gate fail-closed), `metricas-fluxo.yml` (eficiência do fluxo) e `pentest.yml` com scripts de escopo e plano ZAP; `extras/` traz guarda de migração destrutiva e validação local do pipeline | Ler `ci/README.md`; o aplicador copia para o projeto |
| `docs/` | Modelos curtos de `docs/rules.md`, `docs/lib.md`, `docs/verificacao.md` e `docs/roadmap.md` | Substituir os campos entre `<...>` e remover o que não se aplica |
| `contrato/` | `verificar-contrato.py` (runner de casos públicos de contrato contra API/CLI local, só biblioteca padrão) e `casos.exemplo.json` | Copiar para o projeto e reescrever os casos conforme o contrato; ver `contrato/README.md` |
| `iris/` | `.mcp.json` que liga o projeto ao MCP de leitura da Íris, com o bloco equivalente do Codex | `--com-iris`; ver [`iris/README.md`](iris/README.md) |
| `projeto/` | Arquivos base para Claude e Codex (`AGENTS.md`, `CLAUDE.md`, `.claude/`, `.codex/`, `.agents/skills/`, `.gitleaks.toml`, `.gitignore`, `scripts/ci/*`) | `python3 ~/.agents/scripts/aplicar-template-projeto.py <projeto> [--com-pentest]` aplica tudo sem sobrescrever |
| `sandbox/` | Devcontainer opcional da sessão orquestradora (RNF03): usuário `dev`, firewall de saída por allowlist, credenciais das CLIs em volumes nomeados e `verificar-sandbox.py`, que reprova configuração que quebre o isolamento; garantias e riscos residuais no [README](sandbox/README.md) | `--com-sandbox` copia para `.devcontainer/` e `scripts/ci/verificar-sandbox.py` |

Guias de consulta ficam na base global (`consultar-base`, `Engenharia/Guias/`); extras opcionais de CI em [`ci/extras/`](ci/extras/README.md).

## Leitor de acervo opcional

Use `aplicar-template-projeto.py --com-acervo` para instalar `scripts/acervo.py`.
Providencie o lock versionado `.acervo.json` e um checkout do acervo aprovado em
`PUCK_ACERVO_DIR` (caminho absoluto). O leitor confere o snapshot imutável e serve
apenas o índice e os documentos do lock.

Para a Base do Puck (schema 3), informe a origem HTTPS aprovada com
`--repositorio-acervo https://github.com/ORGANIZACAO/BASE.git` antes do subcomando.
O lock precisa declarar a mesma origem, a branch `main`, o manifesto
`manifesto.json` e o índice `00 - Puck.md`. Os documentos canônicos ficam sob
`Engenharia/` ou `Caderno/`. Passe a mesma opção ao executor de evals em
`--condicao com-base`. Os locks legados continuam com a origem já definida.

```bash
python3 scripts/acervo.py verificar
python3 scripts/acervo.py buscar "restauração"
python3 scripts/acervo.py ler "Projeto/Roadmap.md" --sumario
python3 scripts/acervo.py ler "Projeto/Roadmap.md" --secao "Objetivo"
```

### Base global configurada pelo operador

Na raiz do projeto, execute o leitor instalado com Python em modo isolado. Use
o caminho absoluto da instalação no lugar de `/home/operador`.

```bash
python3 -I /home/operador/.agents/templates/acervo/acervo.py --global verificar
python3 -I /home/operador/.agents/templates/acervo/acervo.py --global buscar "restauração"
```

Com `.acervo.json` presente, o leitor usa `PUCK_ACERVO_DIR` e, para schema 3,
`PUCK_ACERVO_REPOSITORIO`. Se a entrada local estiver ausente, a sessão usa a configuração
global fornecida pelo operador.

| Variável | Valor |
| --- | --- |
| `PUCK_ACERVO_GLOBAL_LOCK` | Caminho absoluto do lock aprovado |
| `PUCK_ACERVO_GLOBAL_DIR` | Caminho absoluto do checkout local do acervo |
| `PUCK_ACERVO_GLOBAL_REPOSITORIO` | Origem HTTPS aprovada do lock schema 3 |

Lock local inválido ou symlink de lock encerra a consulta. Em CI ou sandbox,
configuração ausente ou checkout indisponível retorna erro sem acessar a rede.
Restaure a configuração e o snapshot fixado para voltar a consultar.
