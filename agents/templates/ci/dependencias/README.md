# Rotina diária de dependências

Busca vulnerabilidades e atualizações nas bibliotecas do projeto e abre PR, sem LLM. Prioridade: segurança > desempenho > qualidade > tempo.

| Origem (neste repo) | Destino no projeto |
| --- | --- |
| `agents/templates/ci/dependencias/dependabot.yml` | `.github/dependabot.yml` |
| `agents/templates/ci/dependencias/auditoria-dependencias.yml` | `.github/workflows/auditoria-dependencias.yml` |
| `agents/templates/ci/dependencias/scripts/atualizar-dependencias.py` | `scripts/atualizar-dependencias.py` |

## Peças

- **dependabot.yml**: `github-actions` sempre ativo; npm, pip, maven/gradle, docker, gomod, cargo e composer como blocos comentados. `target-branch: dev`, schedule diário, minor/patch agrupados (major fica em PR individual), limite de PRs abertos, labels `dependencias` e `seguranca`, prefixo `chore(deps)`, reviewers/assignees como `<...>`.
- **auditoria-dependencias.yml**: diário, manual (`workflow_dispatch`) e em PR para `dev` que mude manifests/lockfiles. Roda `npm audit`, `pip-audit` e OSV-Scanner conforme o que existir, resume em `GITHUB_STEP_SUMMARY`, publica o JSON como artefato (7 dias) e **falha com severidade alta ou crítica**. Permissões: `contents: read` no topo e no job de auditoria; `contents/pull-requests/issues: write` somente no job `corrigir`, que não roda em `pull_request`.
- **scripts/atualizar-dependencias.py** (stdlib): `severidade` (maior severidade dos JSONs), `bases` e `atualizar` (aplica `npm audit fix` / `pip-audit --fix`, sem major nem `--force`, em `deps/<data>`, atualiza o carimbo em `docs/lib.md` e abre PR com `gh`). Sem `gh`, sem `GH_TOKEN` ou fora de repositório git: sai com 2 sem fazer nada.

## Escolha da base do PR

- Severidade **crítica**: PR para `dev` **e** PR para `main` (parametrizável por `--producao`), este com label `seguranca-critica`, mais issue única com a mesma label.
- Demais severidades (moderada/alta): somente `dev`.
- Sem correção automática disponível, nenhum PR é aberto; o workflow continua falhando (alta/crítica) e a issue crítica sinaliza.

## Segurança do Dependabot e a branch `dev`

O Dependabot **security updates** (PRs motivados por alerta) ignoram `target-branch` e abrem PR contra a branch **padrão** do repositório. Para mirar `dev`: (a) tornar `dev` a branch padrão do repositório, ou (b) desligar security updates e usar este workflow, que escolhe a base. Os *version updates* do `dependabot.yml` respeitam `target-branch: dev`. Limitação registrada: com `main` como padrão e security updates ligados, PRs de segurança chegam em `main` fora desta regra.

## Pré-requisitos e limitações

- Habilitar "Allow GitHub Actions to create and approve pull requests" ou fornecer o segredo `DEPS_TOKEN` (PAT/App com escopo mínimo). PRs criados com `GITHUB_TOKEN` não disparam outros workflows; o `DEPS_TOKEN` resolve isso.
- OSV-Scanner usa a imagem oficial por tag; fixe também o digest ao adotar. A rotina exige rede para as bases de vulnerabilidade.
- `pip-audit` não informa severidade: qualquer achado conta como alta. Criar labels e branches `dev`/`main` é responsabilidade do projeto.
- Atualização automática é conservadora (sem major); majors seguem pelo Dependabot, com revisão. Todo PR passa pela CI do projeto antes de merge, que continua dependendo de autorização.
