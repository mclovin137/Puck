#!/usr/bin/env bash
#
# Testes do guard anti-destrutivo (task 0016, CA04/CA05).
# Sem framework: bash puro, fixtures em diretório temporário. Roda local e no CI.
#
# Uso: .github/scripts/guard-migrations-destrutivas_test.sh
set -uo pipefail

aqui="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
guard="$aqui/guard-migrations-destrutivas.sh"
raiz="$(cd "$aqui/../.." && pwd)"

falhas=0
total=0

# espera_falha <descricao> <versao_atual> <dir>
espera_falha() {
  total=$((total + 1))
  if "$guard" "$2" "$3" >/dev/null 2>&1; then
    echo "FALHOU: $1 — o guard deveria ter reprovado e passou"
    falhas=$((falhas + 1))
  else
    echo "ok: $1"
  fi
}

# espera_sucesso <descricao> <versao_atual> <dir>
espera_sucesso() {
  total=$((total + 1))
  if "$guard" "$2" "$3" >/dev/null 2>&1; then
    echo "ok: $1"
  else
    echo "FALHOU: $1 — o guard reprovou indevidamente:"
    "$guard" "$2" "$3" 2>&1 | sed 's/^/    /' | head -5
    falhas=$((falhas + 1))
  fi
}

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

# ---------- CA04: comandos destrutivos são barrados ----------
mkdir -p "$tmp/drop_table"
cat > "$tmp/drop_table/000002_x.up.sql" <<'SQL'
DROP TABLE consulta;
SQL
espera_falha "CA04 — DROP TABLE" 1 "$tmp/drop_table"

mkdir -p "$tmp/drop_column"
cat > "$tmp/drop_column/000002_x.up.sql" <<'SQL'
ALTER TABLE doenca DROP COLUMN categoria;
SQL
espera_falha "CA04 — DROP COLUMN" 1 "$tmp/drop_column"

mkdir -p "$tmp/truncate"
cat > "$tmp/truncate/000002_x.up.sql" <<'SQL'
TRUNCATE TABLE raca;
SQL
espera_falha "CA04 — TRUNCATE" 1 "$tmp/truncate"

mkdir -p "$tmp/drop_view"
cat > "$tmp/drop_view/000002_x.up.sql" <<'SQL'
DROP VIEW doenca_validada;
SQL
espera_falha "CA04 — DROP VIEW (derrubaria o gate clínico do ADR-0005)" 1 "$tmp/drop_view"

mkdir -p "$tmp/drop_constraint"
cat > "$tmp/drop_constraint/000002_x.up.sql" <<'SQL'
ALTER TABLE doenca_sinal DROP CONSTRAINT doenca_sinal_peso_check;
SQL
espera_falha "CA04 — DROP CONSTRAINT" 1 "$tmp/drop_constraint"

mkdir -p "$tmp/minusculo"
cat > "$tmp/minusculo/000002_x.up.sql" <<'SQL'
drop table consulta;
SQL
espera_falha "CA04 — case-insensitive (sql em minúsculo)" 1 "$tmp/minusculo"

# ---------- CA05: falsos positivos NÃO podem reprovar ----------
mkdir -p "$tmp/comentario_linha"
cat > "$tmp/comentario_linha/000002_x.up.sql" <<'SQL'
-- Antes fazíamos DROP TABLE consulta aqui; hoje a tabela é preservada.
ALTER TABLE consulta ADD COLUMN raca TEXT;
SQL
espera_sucesso "CA05 — DROP em comentário de linha" 1 "$tmp/comentario_linha"

mkdir -p "$tmp/comentario_bloco"
cat > "$tmp/comentario_bloco/000002_x.up.sql" <<'SQL'
/* Histórico:
   DROP TABLE raca;
   TRUNCATE especie;
*/
CREATE INDEX idx_raca_nome ON raca(nome);
SQL
espera_sucesso "CA05 — DROP/TRUNCATE em comentário de bloco multilinha" 1 "$tmp/comentario_bloco"

mkdir -p "$tmp/apenas_down"
cat > "$tmp/apenas_down/000002_x.up.sql" <<'SQL'
CREATE TABLE nova (id INT);
SQL
cat > "$tmp/apenas_down/000002_x.down.sql" <<'SQL'
DROP TABLE IF EXISTS nova;
SQL
espera_sucesso "CA05 — DROP em .down.sql (não roda no up)" 1 "$tmp/apenas_down"

mkdir -p "$tmp/ja_aplicada"
cat > "$tmp/ja_aplicada/000001_x.up.sql" <<'SQL'
DROP TABLE legado;
SQL
espera_sucesso "CA05 — migration já aplicada não é reanalisada" 1 "$tmp/ja_aplicada"

mkdir -p "$tmp/afrouxa"
cat > "$tmp/afrouxa/000002_x.up.sql" <<'SQL'
ALTER TABLE doenca ALTER COLUMN sistema DROP NOT NULL;
ALTER TABLE doenca ALTER COLUMN fonte DROP DEFAULT;
SQL
espera_sucesso "CA05 — DROP NOT NULL/DEFAULT afrouxam, não destroem" 1 "$tmp/afrouxa"

# ---------- CA05 (regressão): as migrations reais do repo passam ----------
espera_sucesso "CA05 — migrations reais do repo (nenhuma pendente sobre v6)" 6 "$raiz/backend/migrations"
espera_sucesso "CA05 — migrations reais do repo analisadas desde o zero" 0 "$raiz/backend/migrations"

# ---------- CA04 (regressão): furos encontrados atacando o próprio guard, 2026-07-21 ----------
# Estes cinco PASSAVAM na primeira versão. Cada um vira teste para não voltar.
mkdir -p "$tmp/quebra_linha"
printf 'DROP\nTABLE consulta;\n' > "$tmp/quebra_linha/000002_x.up.sql"
espera_falha "CA04 — DROP com quebra de linha entre as palavras (grep casa linha a linha)" 1 "$tmp/quebra_linha"

mkdir -p "$tmp/truncate_quebrado"
printf 'TRUNCATE\nTABLE raca;\n' > "$tmp/truncate_quebrado/000002_x.up.sql"
espera_falha "CA04 — TRUNCATE com quebra de linha" 1 "$tmp/truncate_quebrado"

mkdir -p "$tmp/delete_from"
cat > "$tmp/delete_from/000002_x.up.sql" <<'SQL'
DELETE FROM doenca WHERE validado = false;
SQL
espera_falha "CA04 — DELETE FROM apaga dado sem ser DROP" 1 "$tmp/delete_from"

mkdir -p "$tmp/alter_type"
cat > "$tmp/alter_type/000002_x.up.sql" <<'SQL'
ALTER TABLE doenca ALTER COLUMN peso TYPE INTEGER;
SQL
espera_falha "CA04 — ALTER COLUMN ... TYPE pode truncar dado" 1 "$tmp/alter_type"

mkdir -p "$tmp/alter_set_data_type"
cat > "$tmp/alter_set_data_type/000002_x.up.sql" <<'SQL'
ALTER TABLE doenca ALTER COLUMN peso SET DATA TYPE INTEGER;
SQL
espera_falha "CA04 — variante SET DATA TYPE" 1 "$tmp/alter_set_data_type"

mkdir -p "$tmp/drop_comentario_meio"
cat > "$tmp/drop_comentario_meio/000002_x.up.sql" <<'SQL'
DROP /* nota */ TABLE consulta;
SQL
espera_falha "CA04 — DROP com comentário entre as palavras" 1 "$tmp/drop_comentario_meio"

# ---------- CA04 (regressão): furos apontados pela auditoria, 2026-07-21 ----------
# No PostgreSQL a palavra COLUMN é OPCIONAL — o guard exigia e deixava passar estes.
mkdir -p "$tmp/drop_sem_column"
cat > "$tmp/drop_sem_column/000002_x.up.sql" <<'SQL'
ALTER TABLE doenca DROP categoria;
SQL
espera_falha "CA04 — ALTER TABLE ... DROP <col> sem a palavra COLUMN" 1 "$tmp/drop_sem_column"

mkdir -p "$tmp/drop_if_exists_col"
cat > "$tmp/drop_if_exists_col/000002_x.up.sql" <<'SQL'
ALTER TABLE doenca DROP IF EXISTS categoria;
SQL
espera_falha "CA04 — DROP IF EXISTS <col>" 1 "$tmp/drop_if_exists_col"

mkdir -p "$tmp/alter_type_sem_column"
cat > "$tmp/alter_type_sem_column/000002_x.up.sql" <<'SQL'
ALTER TABLE doenca ALTER categoria TYPE INTEGER;
SQL
espera_falha "CA04 — ALTER <col> TYPE sem a palavra COLUMN" 1 "$tmp/alter_type_sem_column"

mkdir -p "$tmp/drop_matview"
cat > "$tmp/drop_matview/000002_x.up.sql" <<'SQL'
DROP MATERIALIZED VIEW doenca_validada;
SQL
espera_falha "CA04 — DROP MATERIALIZED VIEW" 1 "$tmp/drop_matview"

# ---------- entrada inválida ----------
total=$((total + 1))
if "$guard" "abc" "$tmp/drop_table" >/dev/null 2>&1; then
  echo "FALHOU: versão não numérica deveria ser rejeitada"
  falhas=$((falhas + 1))
else
  echo "ok: versão não numérica é rejeitada"
fi

total=$((total + 1))
if "$guard" 1 "$tmp/inexistente" >/dev/null 2>&1; then
  echo "FALHOU: diretório inexistente deveria ser rejeitado"
  falhas=$((falhas + 1))
else
  echo "ok: diretório inexistente é rejeitado"
fi

# ─── Falsos positivos que REPROVARAM o PR #47 (épico E07) ────────────────────
#
# A migration da auditoria append-only foi barrada por conter as palavras `TRUNCATE` e `DELETE` em
# construções que ali significam o CONTRÁRIO de destruir: uma lista de privilégios sendo retirada e
# o evento de um trigger que levanta exceção. O guard estava reprovando a própria proteção.
#
# Esta é a pior classe de falso positivo, porque a saída mais fácil é enfraquecer o que protege.
# Os casos abaixo fixam a correção nos dois sentidos: o que passou a passar E o que continua caindo.

mkdir -p "$tmp/revoke_privilegio"
cat > "$tmp/revoke_privilegio/000002_x.up.sql" <<'SQL'
REVOKE UPDATE, DELETE, TRUNCATE ON TABLE auditoria_conteudo FROM PUBLIC;
DO $$ BEGIN
  EXECUTE format('REVOKE UPDATE, DELETE, TRUNCATE ON TABLE auditoria_conteudo FROM %I', current_user);
END $$;
SQL
espera_sucesso "REVOKE de privilégio TRUNCATE não é comando destrutivo" 1 "$tmp/revoke_privilegio"

mkdir -p "$tmp/grant_privilegio"
cat > "$tmp/grant_privilegio/000002_x.up.sql" <<'SQL'
GRANT SELECT, TRUNCATE ON TABLE relatorio TO papel_relatorio;
SQL
espera_sucesso "GRANT de privilégio TRUNCATE também não é" 1 "$tmp/grant_privilegio"

mkdir -p "$tmp/trigger_evento"
cat > "$tmp/trigger_evento/000002_x.up.sql" <<'SQL'
CREATE TRIGGER trg_auditoria_sem_truncate
    BEFORE TRUNCATE ON auditoria_conteudo
    FOR EACH STATEMENT EXECUTE FUNCTION fn_auditoria_imutavel();
CREATE TRIGGER trg_auditoria_imutavel
    BEFORE UPDATE OR DELETE ON auditoria_conteudo
    FOR EACH ROW EXECUTE FUNCTION fn_auditoria_imutavel();
SQL
espera_sucesso "BEFORE TRUNCATE / BEFORE UPDATE OR DELETE são eventos de trigger" 1 "$tmp/trigger_evento"

# ─── E o que NÃO pode ter sido afrouxado junto ───────────────────────────────
#
# Cada caso acima abriu uma exceção; estes provam que a exceção é estreita. Sem eles, "corrigir o
# falso positivo" poderia ter virado "parar de olhar para TRUNCATE".

mkdir -p "$tmp/revoke_e_truncate"
cat > "$tmp/revoke_e_truncate/000002_x.up.sql" <<'SQL'
REVOKE TRUNCATE ON TABLE auditoria FROM PUBLIC;
TRUNCATE TABLE raca;
SQL
espera_falha "TRUNCATE de verdade depois de um REVOKE legítimo ainda reprova" 1 "$tmp/revoke_e_truncate"

mkdir -p "$tmp/revoke_e_drop"
cat > "$tmp/revoke_e_drop/000002_x.up.sql" <<'SQL'
REVOKE UPDATE, DELETE, TRUNCATE ON TABLE auditoria FROM PUBLIC;
DROP TABLE consulta;
SQL
espera_falha "o recorte do REVOKE para no ';' e não engole o DROP seguinte" 1 "$tmp/revoke_e_drop"

mkdir -p "$tmp/trigger_e_truncate"
cat > "$tmp/trigger_e_truncate/000002_x.up.sql" <<'SQL'
CREATE TRIGGER t AFTER DELETE ON a FOR EACH ROW EXECUTE FUNCTION f();
TRUNCATE a;
SQL
espera_falha "evento de trigger não esconde um TRUNCATE no mesmo arquivo" 1 "$tmp/trigger_e_truncate"

# ─── Literal de texto não é comando (falso positivo do PR #47, migration 000015) ──────────────
#
# `COMMENT ON ... IS '...'` documenta, na própria tabela, como se revoga um acesso — e o texto
# precisa dizer `DELETE FROM papel_permissao`, porque é literalmente o comando que o operador vai
# digitar. O guard lia a prosa como comando e reprovava a migration.
#
# A saída fácil seria reescrever o comentário para não conter as palavras. Seria o guard ditando
# como se escreve documentação, e o próximo a documentar cairia no mesmo buraco sem entender por quê.

mkdir -p "$tmp/literal_prosa"
cat > "$tmp/literal_prosa/000002_x.up.sql" <<'SQL'
COMMENT ON TABLE papel_permissao IS
    'Concessões por papel. Revogar: DELETE FROM papel_permissao WHERE papel = ...';
INSERT INTO permissao (chave) VALUES ('conteudo.editar');
SQL
espera_sucesso "literal de texto com DELETE FROM é prosa, não comando" 1 "$tmp/literal_prosa"

mkdir -p "$tmp/literal_aspa_escapada"
cat > "$tmp/literal_aspa_escapada/000002_x.up.sql" <<'SQL'
COMMENT ON COLUMN doenca.fonte IS 'a fonte do dado; o d''Alembert do modelo. DROP TABLE doenca';
CREATE INDEX idx_doenca_fonte ON doenca (fonte);
SQL
espera_sucesso "aspa escapada ('') não fecha o literal cedo demais" 1 "$tmp/literal_aspa_escapada"

# ─── E o que a exceção do literal NÃO pode ter afrouxado ─────────────────────
#
# Apagar literais é a mudança mais arriscada já feita neste guard: se o scanner perder o
# sincronismo, comando de verdade vira "texto" e passa calado. Estes três fixam o limite.

mkdir -p "$tmp/literal_e_drop"
cat > "$tmp/literal_e_drop/000002_x.up.sql" <<'SQL'
COMMENT ON TABLE t IS 'histórico: aqui havia um DELETE FROM t';
DROP TABLE consulta;
SQL
espera_falha "o literal fecha na aspa e não engole o DROP seguinte" 1 "$tmp/literal_e_drop"

mkdir -p "$tmp/apostrofe_em_comentario"
cat > "$tmp/apostrofe_em_comentario/000002_x.up.sql" <<'SQL'
-- A tabela d'origem sai de cena nesta migration.
DROP TABLE legado;
-- Fim d'operação.
SQL
espera_falha "apóstrofe em comentário não abre string que esconda o DROP" 1 "$tmp/apostrofe_em_comentario"

mkdir -p "$tmp/do_block_destrutivo"
cat > "$tmp/do_block_destrutivo/000002_x.up.sql" <<'SQL'
DO $$ BEGIN
  -- roda de verdade durante a migration
  DELETE FROM doenca WHERE validado = false;
END $$;
SQL
espera_falha "corpo de DO \$\$...\$\$ é código que executa, não texto" 1 "$tmp/do_block_destrutivo"


# ─── Falso positivo que REPROVOU o E13 (migration 000016) ────────────────────
#
# Ampliar o CHECK de `auditoria_conteudo.entidade` para aceitar `trilha_versao` exige derrubar e
# recriar a constraint — não existe "ALTER CONSTRAINT ... CHECK" no PostgreSQL. O guard via um
# `DROP CONSTRAINT` e reprovava. A saída fácil seria NÃO ampliar o CHECK, o que significaria gravar
# um valor que a constraint não cobre: enfraquecer a garantia para agradar a ferramenta.

mkdir -p "$tmp/amplia_check"
cat > "$tmp/amplia_check/000002_x.up.sql" <<'SQL'
ALTER TABLE auditoria_conteudo DROP CONSTRAINT auditoria_conteudo_entidade_check;
ALTER TABLE auditoria_conteudo ADD CONSTRAINT auditoria_conteudo_entidade_check
    CHECK (entidade IN ('doenca', 'doenca_sinal', 'trilha_versao'));
SQL
espera_sucesso "ampliar um CHECK (drop + add do MESMO nome) não é destrutivo" 1 "$tmp/amplia_check"

# ─── E o que NÃO pode ter sido afrouxado junto ───────────────────────────────

mkdir -p "$tmp/drop_check_sem_repor"
cat > "$tmp/drop_check_sem_repor/000002_x.up.sql" <<'SQL'
ALTER TABLE auditoria_conteudo DROP CONSTRAINT auditoria_conteudo_entidade_check;
SQL
espera_falha "derrubar um CHECK sem repor continua reprovando" 1 "$tmp/drop_check_sem_repor"

mkdir -p "$tmp/drop_check_outro_nome"
cat > "$tmp/drop_check_outro_nome/000002_x.up.sql" <<'SQL'
ALTER TABLE doenca DROP CONSTRAINT ck_doenca_validado;
ALTER TABLE doenca ADD CONSTRAINT ck_doenca_outro CHECK (validado IN (TRUE, FALSE));
SQL
espera_falha "repor com nome DIFERENTE não é ampliação — continua reprovando" 1 "$tmp/drop_check_outro_nome"

mkdir -p "$tmp/drop_fk_reposta"
cat > "$tmp/drop_fk_reposta/000002_x.up.sql" <<'SQL'
ALTER TABLE tentativa DROP CONSTRAINT fk_tentativa_usuario;
ALTER TABLE tentativa ADD CONSTRAINT fk_tentativa_usuario FOREIGN KEY (usuario_id) REFERENCES usuario(id);
SQL
espera_falha "derrubar FK (mesmo repondo) NÃO entra na exceção: só CHECK entra" 1 "$tmp/drop_fk_reposta"

mkdir -p "$tmp/amplia_check_e_drop"
cat > "$tmp/amplia_check_e_drop/000002_x.up.sql" <<'SQL'
ALTER TABLE auditoria_conteudo DROP CONSTRAINT auditoria_conteudo_entidade_check;
ALTER TABLE auditoria_conteudo ADD CONSTRAINT auditoria_conteudo_entidade_check CHECK (entidade IN ('a','b'));
DROP TABLE consulta;
SQL
espera_falha "ampliação legítima no mesmo arquivo não esconde um DROP TABLE" 1 "$tmp/amplia_check_e_drop"


echo
if (( falhas > 0 )); then
  echo "RESULTADO: $falhas de $total falharam"
  exit 1
fi
echo "RESULTADO: $total/$total ok"