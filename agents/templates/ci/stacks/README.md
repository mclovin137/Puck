# Adaptadores de CI por stack

Exemplos prontos de `scripts/ci/*.sh` para o consumidor copiar e ajustar (o template base fecha em falha até existir adaptador). Todos usam `set -euo pipefail`, **falham se a ferramenta não existir** e não usam `|| true`.

| Stack | Pasta | `lint.sh` (CI rápida) | `code-review.sh` (CI completa) | `test-review.sh` | `security-review.sh` |
|---|---|---|---|---|---|
| Python | `python/` | Ruff 0.17.6 via lock com hashes; check e formato | ruff (lint e formato) | pytest com cobertura mínima (`COBERTURA_MIN`, padrão 70), gera `coverage.xml` | bandit e pip-audit |
| Java (Maven) | `java/` | `mvn compile` com `javac -Xlint:all -Werror` | compila e roda Checkstyle (configuração e versão exigidas) | `mvn verify` com regra JaCoCo no pom | OWASP dependency-check (CVSS ≥ 7) |
| Node | `node/` | ESLint 10.16.0 via `npm ci` e lockfile | eslint e `tsc --noEmit` se houver tsconfig | `npm test` com cobertura mínima | `npm audit --audit-level=high` |

## Esqueleto mínimo (`--stack`)

`aplicar-template-projeto.py --stack <python|node|java|java-spring|java-quarkus|php|go>` instala os quatro scripts da stack e copia `<stack>/esqueleto/` para a raiz do projeto, preservando arquivos existentes. O template sem `--stack` instala `scripts/ci/lint.sh`, um stub que falha até a adaptação. A CI rápida exige lint e testes executáveis.

PHP e Go incluem lint e testes de saudação sem bibliotecas de runtime externas.
PHP usa PHP CLI 8.2 ou superior, com `php -l` e teste executável. Na revisão de segurança,
o Composer 2 valida o manifesto e audita o lock. Go usa `gofmt`, `go vet` e `go test -cover`.
A revisão de segurança Go exige `govulncheck` provisionado no runner.

Use `--stack php` ou `--stack go` para instalar as duas opções. O aplicador preserva
manifestos e scripts existentes.

- **Python:** `pyproject.toml` (`app`, `requires-python >=3.10`, pytest com `pythonpath = ["src"]`, `[tool.coverage.run] source = ["src"]`) e `requirements-dev.txt` com pytest e pytest-cov e transitivas fixados por hash (`uv pip compile --generate-hashes --universal --python-version 3.10`). `requirements-lint.in` fixa Ruff 0.17.6 e `requirements-lint.txt` contém hashes das wheels; `lint.sh` instala em venv temporário isolado com `--require-hashes --only-binary :all:`. As regras e o alvo Python ficam fixos no `pyproject.toml`; os cinco scripts Python do toolkit copiados pelo template são excluídos para que a CI do consumidor concentre o lint no código e nos testes do projeto. O `test-review.sh` cria seu próprio venv isolado e instala o lock de desenvolvimento da mesma forma.
- **Node:** `package.json` fixa ESLint 10.16.0 e `@eslint/js` 10.0.1, e exige Node 24.x; `package-lock.json` fixa a árvore transitiva e `eslint.config.js` usa as regras recomendadas. `lint.sh` instala com `npm ci --ignore-scripts` e executa o binário local diretamente, sem `npx` nem busca de versão. Na CI rápida o `test-review.sh` reutiliza a instalação feita pelo lint quando o executável local existe; fora desse fluxo instala normalmente. O executor nativo exige 70% de cobertura de linhas, exibe o resumo no terminal e grava `coverage.lcov`. `.nvmrc` fixa a linha Node 24; as CIs usam `actions/setup-node` por SHA e sem cache (`package-manager-cache: false`).
- **Java:** `pom.xml` fixa release 17 e `maven-compiler-plugin` 3.16.0 com `-Xlint:all`, `-Werror` e `failOnWarning`; `lint.sh` exige Maven e JDK já instalados e executa `mvn -B -ntp -C -DskipTests compile`, sem instalar ferramenta implicitamente. O `test-review.sh` roda `mvn -B -ntp -C verify` (checksums estritos). O `-C` só confere o checksum publicado pelo repositório junto do artefato, não fixa o artefato por hash: é risco aceito; quem precisar de mais usa repositório espelho verificado.
- **Java + Spring Boot:** Java 21, Spring Boot `4.0.10`, endpoint `/saudacao`, teste MockMvc e JaCoCo ≥ 0,70 por classe de produção (classe de inicialização excluída). **Java + Quarkus:** Java 21, Quarkus `3.40.2` (LTS), endpoint `/saudacao`, teste Quarkus/REST Assured e JaCoCo ≥ 0,70 no bundle. Ambos fixam o compilador Maven e tratam todos os avisos como erros.

Dependabot: os manifests do esqueleto entram pelos exemplos comentados do `dependabot.yml` (`pip`, `npm`, `maven`); descomente o da stack. Code/security review continuam exigindo as ferramentas da stack na CI completa.

Java: versões dos plugins dos scripts code/security review vêm de variáveis obrigatórias (`CHECKSTYLE_PLUGIN_VERSION`, `DEPCHECK_VERSION`) para o projeto fixar conscientemente; esses dois scripts não foram executados contra as variantes neste trabalho.

Notas: o limite de cobertura é ponto de partida, não verdade; mudar exige decisão do projeto. SAST adicional (semgrep, CodeQL) entra no `security-review.sh` quando o projeto aprovar o custo. `architecture-review.sh` continua específico do projeto. Atualize `docs/verificacao.md` ao adotar.

O coletor de métricas do `ci.yml` lê `coverage.xml` no Python, `coverage.lcov` no esqueleto Node e `target/site/jacoco/jacoco.xml` no Java. Em projetos Node com c8 ou Jest, também aceita `coverage/cobertura-coverage.xml`. Sem um desses arquivos, exibe “sem relatório”.
