# Adaptadores de CI por stack

Exemplos prontos de `scripts/ci/*.sh` para o consumidor copiar e ajustar (o template base fecha em falha até existir adaptador). Todos usam `set -euo pipefail`, **falham se a ferramenta não existir** e não usam `|| true`.

| Stack | Pasta | `code-review.sh` | `test-review.sh` | `security-review.sh` |
|---|---|---|---|---|
| Python | `python/` | ruff (lint e formato) | pytest com cobertura mínima (`COBERTURA_MIN`, padrão 70), gera `coverage.xml` | bandit e pip-audit |
| Java (Maven) | `java/` | compila e checkstyle (config versionada) | `mvn verify` com regra JaCoCo no pom | OWASP dependency-check (CVSS ≥ 7) |
| Node | `node/` | eslint e `tsc --noEmit` se houver tsconfig | `npm test` com cobertura mínima | `npm audit --audit-level=high` |

Java: versões dos plugins vêm de variáveis obrigatórias (`CHECKSTYLE_PLUGIN_VERSION`, `DEPCHECK_VERSION`) para o projeto fixar conscientemente; não foram executados contra um projeto real.

Notas: o limite de cobertura é ponto de partida, não verdade; mudar exige decisão do projeto. SAST adicional (semgrep, CodeQL) entra no `security-review.sh` quando o projeto aprovar o custo. `architecture-review.sh` continua específico do projeto. Atualize `docs/verificacao.md` ao adotar.

Cobertura nas métricas informativas do `ci.yml` (`scripts/ci/metricas-qualidade.py`): o `test-review.sh` de Python já gera `coverage.xml` (`--cov-report=xml`). Node: configure o reporter Cobertura (ex.: `c8 --reporter=cobertura` ou `jest --coverageReporters=cobertura`), que grava `coverage/cobertura-coverage.xml`. Java: o goal `report` do JaCoCo grava `target/site/jacoco/jacoco.xml`. Sem relatório, a métrica sai como "sem relatório" e o passo segue.
