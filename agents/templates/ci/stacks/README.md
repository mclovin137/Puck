# Adaptadores de CI por stack

Exemplos prontos de `scripts/ci/*.sh` para o consumidor copiar e ajustar (o template base fecha em falha até existir adaptador). Todos usam `set -euo pipefail`, **falham se a ferramenta não existir** e não usam `|| true`.

| Stack | Pasta | `code-review.sh` | `test-review.sh` | `security-review.sh` |
|---|---|---|---|---|
| Python | `python/` | ruff (lint e formato) | pytest com cobertura mínima (`COBERTURA_MIN`, padrão 70), gera `coverage.xml` | bandit e pip-audit |
| Java (Maven) | `java/` | compila e checkstyle (config versionada) | `mvn verify` com regra JaCoCo no pom | OWASP dependency-check (CVSS ≥ 7) |
| Node | `node/` | eslint e `tsc --noEmit` se houver tsconfig | `npm test` com cobertura mínima | `npm audit --audit-level=high` |

## Esqueleto mínimo (`--stack`)

`aplicar-template-projeto.py --stack <python|node|java>` instala os três scripts desta pasta e copia `<stack>/esqueleto/` para a raiz do projeto, para o primeiro PR passar na `ci-rapida` sem adaptação (sintaxe e `test-review.sh`). Cada esqueleto tem uma função e um teste que a cobre.

- **Python:** `pyproject.toml` (`app`, `requires-python >=3.10`, pytest com `pythonpath = ["src"]`, `[tool.coverage.run] source = ["src"]`) e `requirements-dev.txt` com pytest e pytest-cov e transitivas fixados por hash (`uv pip compile --generate-hashes --universal --python-version 3.10`). O `test-review.sh` cria o venv num diretório exclusivo (`mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/venv-testes.XXXXXX"`, apagado no `trap` de saída) e instala com `--require-hashes --only-binary :all:`; sem `requirements-dev.txt`, usa o pytest do `PATH`.
- **Node:** `package.json` sem dependências nem scripts de ciclo de vida (`node --test --experimental-test-coverage --test-coverage-lines=70`, `engines.node >=22.8`), `package-lock.json` só com a raiz e `.nvmrc` com `24`. As duas CIs rodam `actions/setup-node` (fixado por SHA) só quando existe `.nvmrc`, depois do checkout e sem cache de gerenciador de pacotes (`package-manager-cache: false`), porque `--test-coverage-lines` exige Node ≥ 22.8. A cobertura sai só no terminal; a métrica fica "sem relatório" até o projeto configurar um reporter Cobertura.
- **Java:** `pom.xml` com versões literais (JUnit, surefire, compiler, JaCoCo com `prepare-agent`, `report` e `check` de linhas ≥ 0,70 em `verify`); o `test-review.sh` roda `mvn -B -ntp -C verify` (checksums estritos). O `-C` só confere o checksum publicado pelo repositório junto do artefato, não fixa o artefato por hash: é risco aceito; quem precisar de mais usa repositório espelho verificado.

Dependabot: os manifests do esqueleto entram pelos exemplos comentados do `dependabot.yml` (`pip`, `npm`, `maven`); descomente o da stack. Code/security review continuam exigindo as ferramentas da stack na CI completa.

Java: versões dos plugins vêm de variáveis obrigatórias (`CHECKSTYLE_PLUGIN_VERSION`, `DEPCHECK_VERSION`) para o projeto fixar conscientemente; não foram executados contra um projeto real.

Notas: o limite de cobertura é ponto de partida, não verdade; mudar exige decisão do projeto. SAST adicional (semgrep, CodeQL) entra no `security-review.sh` quando o projeto aprovar o custo. `architecture-review.sh` continua específico do projeto. Atualize `docs/verificacao.md` ao adotar.

Cobertura nas métricas informativas do `ci.yml` (`scripts/ci/metricas-qualidade.py`): o `test-review.sh` de Python já gera `coverage.xml` (`--cov-report=xml`). Node: configure o reporter Cobertura (ex.: `c8 --reporter=cobertura` ou `jest --coverageReporters=cobertura`), que grava `coverage/cobertura-coverage.xml`. Java: o goal `report` do JaCoCo grava `target/site/jacoco/jacoco.xml`. Sem relatório, a métrica sai como "sem relatório" e o passo segue.
