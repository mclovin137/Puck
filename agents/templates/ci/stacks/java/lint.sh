#!/usr/bin/env bash
# javac executado pelo Maven usa -Xlint:all e -Werror configurados e fixados no pom.xml.
set -euo pipefail
command -v mvn >/dev/null || { echo "mvn ausente" >&2; exit 1; }
command -v javac >/dev/null || { echo "javac ausente" >&2; exit 1; }
test -s pom.xml || { echo "pom.xml ausente" >&2; exit 1; }
grep -q '<artifactId>maven-compiler-plugin</artifactId>' pom.xml || { echo "pom.xml sem maven-compiler-plugin fixado" >&2; exit 1; }
mvn -B -ntp -C -DskipTests compile
