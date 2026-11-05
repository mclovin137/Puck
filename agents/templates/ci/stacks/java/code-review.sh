#!/usr/bin/env bash
# code-review (Java/Maven): compila e roda checkstyle com configuração versionada. Falha se faltar mvn, checkstyle.xml ou versão.
set -euo pipefail
command -v mvn >/dev/null || { echo "mvn ausente" >&2; exit 1; }
test -f checkstyle.xml || { echo "checkstyle.xml ausente (versione a regra do projeto)" >&2; exit 1; }
: "${CHECKSTYLE_PLUGIN_VERSION:?fixe a versão do maven-checkstyle-plugin}"
mvn -B -ntp -DskipTests compile
mvn -B -ntp "org.apache.maven.plugins:maven-checkstyle-plugin:${CHECKSTYLE_PLUGIN_VERSION}:check" -Dcheckstyle.config.location=checkstyle.xml -Dcheckstyle.violationSeverity=warning
