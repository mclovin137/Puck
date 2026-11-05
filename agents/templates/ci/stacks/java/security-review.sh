#!/usr/bin/env bash
# security-review (Java/Maven): vulnerabilidades de dependências (OWASP). Defina NVD_API_KEY no CI (sem ela a base demora e falha).
set -euo pipefail
command -v mvn >/dev/null || { echo "mvn ausente" >&2; exit 1; }
: "${DEPCHECK_VERSION:?fixe a versão do dependency-check-maven}" "${NVD_API_KEY:?defina NVD_API_KEY como secret}"
# Aviso: -DnvdApiKey fica visível na lista de processos e em `mvn -X`; prefira settings.xml/variável de ambiente suportada pela sua versão.
mvn -B -ntp "org.owasp:dependency-check-maven:${DEPCHECK_VERSION}:check" -DfailBuildOnCVSS=7 -DnvdApiKey="$NVD_API_KEY"
