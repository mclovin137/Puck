#!/usr/bin/env bash
# Testes mínimos do guard (bash puro, fixtures em diretório temporário).
set -uo pipefail
guard="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/guard-migrations-destrutivas.sh"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
falhas=0

caso() { # <descricao> <esperado: falha|ok> <sql>
  local d="$tmp/$RANDOM"; mkdir -p "$d"; printf '%s\n' "$3" > "$d/000002_x.up.sql"
  if "$guard" 1 "$d" >/dev/null 2>&1; then r=ok; else r=falha; fi
  if [[ "$r" == "$2" ]]; then echo "ok: $1"; else echo "FALHOU: $1 (esperado $2, obtido $r)"; falhas=$((falhas+1)); fi
}

caso "DROP TABLE" falha "DROP TABLE cliente;"
caso "DROP em linhas separadas" falha $'DROP\nTABLE cliente;'
caso "DROP COLUMN sem a palavra COLUMN" falha "ALTER TABLE cliente DROP nome;"
caso "TRUNCATE" falha "TRUNCATE cliente;"
caso "ALTER TYPE" falha "ALTER TABLE cliente ALTER COLUMN idade TYPE bigint;"
caso "comentário não conta" ok "-- DROP TABLE cliente
CREATE TABLE novo (id int);"
caso "literal não conta" ok "COMMENT ON TABLE cliente IS 'revogar: DELETE FROM cliente';"
caso "REVOKE de privilégios não conta" ok "REVOKE UPDATE, DELETE, TRUNCATE ON TABLE log FROM PUBLIC;"
caso "DROP NOT NULL é permitido" ok "ALTER TABLE cliente ALTER COLUMN nome DROP NOT NULL;"
caso "ampliar CHECK é permitido" ok "ALTER TABLE t DROP CONSTRAINT ck; ALTER TABLE t ADD CONSTRAINT ck CHECK (a > 0);"
caso "DROP de FK continua barrado" falha "ALTER TABLE t DROP CONSTRAINT fk_t;"

(( falhas == 0 )) && echo "todos os testes passaram" || { echo "$falhas falha(s)"; exit 1; }
