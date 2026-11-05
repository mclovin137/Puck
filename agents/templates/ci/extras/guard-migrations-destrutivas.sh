#!/usr/bin/env bash
# Guard anti-destrutivo de migrações SQL (modelo; adapte o diretório e a convenção de nomes).
#
# Roda antes de aplicar migrações em produção e falha se alguma migração PENDENTE contiver comando
# que destrói dado ou remove garantia estrutural. Não há bypass por variável de ambiente: migração
# destrutiva legítima exige justificativa registrada, verificação de expand-contract e aplicação
# deliberada com autorização explícita.
#
# Uso: guard-migrations-destrutivas.sh <versao_atual_do_banco> [dir_migrations]
# Analisa `NNN_*.up.sql` com prefixo numérico MAIOR que a versão atual.
set -euo pipefail

versao_atual="${1:?uso: $0 <versao_atual_do_banco> [dir_migrations]}"
dir="${2:-migrations}"

[[ "$versao_atual" =~ ^[0-9]+$ ]] || { echo "versão atual inválida: '$versao_atual'" >&2; exit 2; }
[[ -d "$dir" ]] || { echo "diretório de migrations não encontrado: $dir" >&2; exit 2; }

# DROP NOT NULL e DROP DEFAULT ficam de fora (afrouxam restrição, não apagam dado).
# `COLUMN` é opcional no PostgreSQL, por isso a alternativa `ALTER TABLE x DROP y`.
padrao_destrutivo='DROP +(IF +EXISTS +)?(TABLE|COLUMN|SCHEMA|DATABASE|MATERIALIZED +VIEW|VIEW|CONSTRAINT)|ALTER +TABLE +[^ ]+ +DROP +(IF +EXISTS +)?[^ ]|\bTRUNCATE\b|DELETE +FROM|ALTER +(COLUMN +)?[^ ]+ +(SET +DATA +)?TYPE'

# Normaliza: varredura única que apaga comentários e literais (quem vier primeiro vence, como no
# PostgreSQL), analisa corpos `$$ ... $$` como código, colapsa espaços e quebras de linha, e
# neutraliza listas de privilégios (REVOKE/GRANT ... ON) e eventos de trigger (BEFORE TRUNCATE),
# que citam as palavras sem destruir nada. O scanner só pode errar para MAIS (falso positivo).
normalizar() {
  perl -0777 -e '
    my $sql = do { local $/; <> };
    my $aspa = chr(39);
    my ($fora, $tag, $i, $n) = (q{}, undef, 0, length $sql);
    while ($i < $n) {
      my $c  = substr($sql, $i, 1);
      my $c2 = substr($sql, $i, 2);
      if ($c2 eq q{--}) {
        my $j = index($sql, qq{\n}, $i); $i = $j < 0 ? $n : $j; $fora .= q{ };
      } elsif ($c2 eq q{/*}) {
        my $j = index($sql, q{*/}, $i + 2); $i = $j < 0 ? $n : $j + 2; $fora .= q{ };
      } elsif ($c eq $aspa) {
        $i++;
        while ($i < $n) {
          if (substr($sql, $i, 1) eq $aspa) {
            if (substr($sql, $i + 1, 1) eq $aspa) { $i += 2; next; }
            $i++; last;
          }
          $i++;
        }
        $fora .= q{ };
      } elsif (substr($sql, $i) =~ m{\A(\$(?:[A-Za-z_][A-Za-z_0-9]*)?\$)}) {
        my $t = $1;
        if (defined $tag && $t eq $tag) { $tag = undef } elsif (!defined $tag) { $tag = $t }
        $i += length $t; $fora .= q{ };
      } else { $fora .= $c; $i++; }
    }
    $fora =~ s{\s+}{ }g;
    $fora =~ s{\b(REVOKE|GRANT)\b[^;]*?\bON\b}{ }gi;
    $fora =~ s{\b(BEFORE|AFTER)\s+(INSERT|UPDATE|DELETE|TRUNCATE)(\s+OR\s+(INSERT|UPDATE|DELETE|TRUNCATE))*\b}{ }gi;
    # Ampliar um CHECK exige DROP + ADD do mesmo nome no mesmo arquivo: permitido, só para CHECK.
    my %reposta;
    $reposta{lc $1} = 1 while $fora =~ m{\bADD\s+CONSTRAINT\s+(\w+)\s+CHECK\b}gi;
    $fora =~ s{\bDROP\s+CONSTRAINT\s+(?:IF\s+EXISTS\s+)?(\w+)}{$reposta{lc $1} ? q{ } : qq{DROP CONSTRAINT $1}}gie;
    print $fora;
  ' "$1"
}

encontrados=0
pendentes=0
shopt -s nullglob
for arquivo in "$dir"/*.up.sql; do
  base="$(basename "$arquivo")"
  versao="${base%%_*}"
  [[ "$versao" =~ ^[0-9]+$ ]] || continue
  (( 10#$versao <= 10#$versao_atual )) && continue   # 10# evita leitura octal
  pendentes=$((pendentes + 1))
  while IFS= read -r comando; do
    [[ -n "$comando" ]] || continue
    echo "::error file=${arquivo}::comando destrutivo em migração pendente: ${comando}"
    encontrados=$((encontrados + 1))
  done < <(normalizar "$arquivo" | grep -oiE "$padrao_destrutivo" || true)
done
shopt -u nullglob

if (( encontrados > 0 )); then
  cat >&2 <<MSG

Guard anti-destrutivo reprovou: $encontrados comando(s) em migração pendente.
Para seguir: justifique a remoção e o destino do dado, confirme que a versão anterior do código
sobrevive ao schema novo (expand-contract) e aplique o passo de forma deliberada, com autorização.
MSG
  exit 1
fi
echo "Guard anti-destrutivo OK: $pendentes migração(ões) pendente(s) analisada(s), nenhuma destrutiva."
