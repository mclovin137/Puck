#!/usr/bin/env bash
#
# Guard anti-destrutivo das migrations (task 0016, RF05–RF07).
#
# Roda no `cd-production` ANTES de aplicar migrations em produção e falha se alguma migration
# PENDENTE contiver comando que destrói dado ou remove garantia estrutural. Migration destrutiva
# não fica proibida para sempre: fica proibida de entrar em produção **sem decisão consciente**,
# documentada no PRD da task que a introduzir (RN02). Não há bypass por variável de ambiente —
# se houvesse, viraria hábito.
#
# Uso: guard-migrations-destrutivas.sh <versao_atual_do_banco> [dir_migrations]
#
# Só analisa arquivos `*.up.sql` com prefixo numérico MAIOR que a versão atual: o que já está
# aplicado não adianta barrar, e `*.down.sql` não roda no `up`.
set -euo pipefail

versao_atual="${1:?uso: $0 <versao_atual_do_banco> [dir_migrations]}"
dir="${2:-backend/migrations}"

if ! [[ "$versao_atual" =~ ^[0-9]+$ ]]; then
  echo "::error::versão atual do banco inválida: '$versao_atual' (esperado inteiro)" >&2
  exit 2
fi
[[ -d "$dir" ]] || { echo "::error::diretório de migrations não encontrado: $dir" >&2; exit 2; }

# Comandos barrados: destroem dado ou removem garantia estrutural.
#
# DROP NOT NULL e DROP DEFAULT ficam DE FORA de propósito — afrouxam uma restrição, não apagam
# dado, e barrá-los geraria falso positivo. Guard que grita à toa é guard que as pessoas
# aprendem a ignorar.
#
# DROP VIEW entra porque derrubar `doenca_validada` desmontaria o gate clínico do ADR-0005.
# DELETE FROM e ALTER ... TYPE entram porque apagam/convertem dado existente — raros em
# migration legítima, então exigir decisão consciente custa pouco.
# ATENÇÃO à ausência de `COLUMN`: no PostgreSQL a palavra é OPCIONAL em `ALTER TABLE ... DROP
# [COLUMN] x` e em `ALTER TABLE ... ALTER [COLUMN] x TYPE`. Uma versão anterior deste guard
# exigia `COLUMN` e deixava passar `ALTER TABLE doenca DROP categoria;` — que apaga a coluna e o
# dado. Por isso existe a alternativa `ALTER +TABLE +<algo> +DROP`, que casa com ou sem a palavra.
#
# `\bTRUNCATE\b` com fronteira de palavra, e não `TRUNCATE` solto: sem a fronteira, o nome de um
# objeto que contenha a palavra — como o trigger `trg_auditoria_sem_truncate`, que existe
# justamente para IMPEDIR truncate — era acusado de ser um comando destrutivo. Guard reprovando a
# própria proteção é a pior classe de falso positivo: ele ensina que a resposta certa é enfraquecer
# a proteção. (Achado no PR #47, épico E07.)
padrao_destrutivo='DROP +(IF +EXISTS +)?(TABLE|COLUMN|SCHEMA|DATABASE|MATERIALIZED +VIEW|VIEW|CONSTRAINT)|ALTER +TABLE +[^ ]+ +DROP +(IF +EXISTS +)?[^ ]|\bTRUNCATE\b|DELETE +FROM|ALTER +(COLUMN +)?[^ ]+ +(SET +DATA +)?TYPE'

# Normaliza antes de procurar:
#   1. apaga o que não é comando — comentários e literais de texto;
#   2. **colapsa TODO espaço em branco, inclusive quebras de linha**, em um espaço só;
#   3. neutraliza dois contextos em que as palavras barradas NÃO são comandos.
#
# O passo 2 não é cosmético: sem ele, um `DROP\nTABLE consulta;` escapava do guard, porque o
# grep casa linha a linha e as duas palavras caíam em linhas diferentes. SQL válido, guard cego.
#
# O passo 1 é uma VARREDURA ÚNICA da esquerda para a direita, e não uma sequência de `s///`, porque
# comentário e literal se aninham um no outro e a ordem entre duas passadas está sempre errada de
# um dos dois lados:
#
#   - literais primeiro: uma apóstrofe dentro de comentário (`-- não destrói`) abriria uma string
#     fantasma que engoliria o `DROP TABLE` das linhas seguintes até a próxima apóstrofe. Falso
#     NEGATIVO — o guard cala justamente onde precisava falar;
#   - comentários primeiro: um `--` dentro de um literal apaga o resto da linha, incluindo a aspa
#     que fecha a string, e a partir daí o scanner perde o sincronismo.
#
# Varrendo uma vez, quem vier primeiro no texto vence — que é exatamente a regra do PostgreSQL.
#
# O que cada contexto vira:
#
#   - comentário (`--` e `/* */`)  → espaço. `-- DROP TABLE` não é um DROP TABLE.
#   - literal entre aspas simples  → espaço. É DADO ou PROSA, nunca comando. Nasceu do PR #47:
#     `COMMENT ON TABLE papel_permissao IS '... Revogar: DELETE FROM papel_permissao WHERE ...'`
#     é documentação de como revogar acesso, e o guard a leu como um DELETE.
#   - corpo `$$ ... $$`            → **analisado como código**, não apagado. Um `DO $$ ... $$`
#     EXECUTA durante a migration; apagar o corpo abriria o furo de esconder qualquer destruição
#     dentro de um bloco anônimo. Só os delimitadores somem, e o conteúdo passa pelas mesmas
#     regras (as aspas lá dentro também são literais).
#
# Blindagem do lado perigoso: o scanner só pode errar para MAIS. Se ele fecha um literal antes do
# PostgreSQL (o caso do `E'...\''`, cuja contrabarra ele ignora), o que sobra vira código e é
# analisado — falso positivo, que grita. O contrário exigiria o scanner ver uma aspa que o
# PostgreSQL não vê, e comentário/dollar-quote já são tratados no mesmo passo.
#
# O passo 3 nasceu do PR #47: a migration da auditoria append-only foi REPROVADA por conter, em
# duas construções, palavras que ali significam o contrário de destruir.
#
#   `REVOKE UPDATE, DELETE, TRUNCATE ON TABLE auditoria_conteudo FROM PUBLIC`
#        — uma lista de PRIVILÉGIOS sendo retirada. É o comando que impede truncar a tabela.
#   `CREATE TRIGGER ... BEFORE TRUNCATE ON auditoria_conteudo`
#        — o EVENTO que dispara o trigger, cujo corpo levanta exceção. Também impede truncar.
#
# Os dois recortes são conservadores e não conseguem engolir um comando de verdade:
#
#   - a lista de privilégios é limitada por `[^;]*?` **não-guloso até o `ON`**, e `[^;]` não
#     atravessa o fim do comando. Um `REVOKE ...; DROP TABLE x;` mantém o `DROP TABLE` intacto,
#     porque o recorte para no `;`;
#   - o evento do trigger casa só a sequência `BEFORE|AFTER` seguida dos eventos válidos, unidos
#     por `OR`. `BEFORE TRUNCATE ON t` some; `TRUNCATE t` continua sendo acusado.
normalizar() {
  # `chr(39)` em vez da aspa literal: o programa Perl vive dentro de aspas simples do shell.
  perl -0777 -e '
    my $sql = do { local $/; <> };
    my $aspa = chr(39);
    my $fora = q{};      # o que sobrou depois de apagar comentário e literal
    my $tag;             # delimitador do dollar-quote aberto, se houver
    my $i = 0;
    my $n = length $sql;

    while ($i < $n) {
      my $c  = substr($sql, $i, 1);
      my $c2 = substr($sql, $i, 2);

      if ($c2 eq q{--}) {                       # comentário de linha
        my $j = index($sql, qq{\n}, $i);
        $i = $j < 0 ? $n : $j;
        $fora .= q{ };
      } elsif ($c2 eq q{/*}) {                  # comentário de bloco
        my $j = index($sql, q{*/}, $i + 2);
        $i = $j < 0 ? $n : $j + 2;
        $fora .= q{ };
      } elsif ($c eq $aspa) {                   # literal: aspa dupla ("\x27\x27") escapa
        $i++;
        while ($i < $n) {
          if (substr($sql, $i, 1) eq $aspa) {
            if (substr($sql, $i + 1, 1) eq $aspa) { $i += 2; next; }
            $i++;
            last;
          }
          $i++;
        }
        $fora .= q{ };
      } elsif (substr($sql, $i) =~ m{\A(\$(?:[A-Za-z_][A-Za-z_0-9]*)?\$)}) {
        my $t = $1;                             # abre ou fecha dollar-quote; o corpo segue no scan
        if    (defined $tag && $t eq $tag) { $tag = undef }
        elsif (!defined $tag)              { $tag = $t }
        $i += length $t;
        $fora .= q{ };
      } else {
        $fora .= $c;
        $i++;
      }
    }

    $fora =~ s{\s+}{ }g;                              # colapsa espaço, inclusive quebras de linha
    $fora =~ s{\b(REVOKE|GRANT)\b[^;]*?\bON\b}{ }gi;  # lista de privilégios, não comando
    $fora =~ s{\b(BEFORE|AFTER)\s+(INSERT|UPDATE|DELETE|TRUNCATE)(\s+OR\s+(INSERT|UPDATE|DELETE|TRUNCATE))*\b}{ }gi;

    # Ampliação de CHECK: `DROP CONSTRAINT x` cujo MESMO arquivo traz `ADD CONSTRAINT x CHECK (…)`.
    #
    # No PostgreSQL não existe "ALTER CONSTRAINT ... CHECK": ampliar o conjunto de valores aceitos
    # por um CHECK EXIGE derrubá-lo e recriá-lo com o mesmo nome. Barrar isso é reprovar o artefato
    # correto — e a saída fácil (não ampliar o CHECK) significaria escrever dado que a constraint
    # não cobre, ou seja, enfraquecer a garantia para agradar a ferramenta.
    #
    # É a mesma doutrina que já deixa `DROP NOT NULL` e `DROP DEFAULT` de fora: afrouxa uma
    # restrição, não apaga dado. A exceção é ESTREITA de propósito — exige (a) que o nome derrubado
    # seja re-adicionado, (b) no mesmo arquivo, (c) como CHECK. Derrubar uma FK, uma UNIQUE ou uma
    # PK continua reprovando, porque essas removem garantia estrutural sem repor nada.
    # (Achado no E13, migration 000016, que amplia `auditoria_conteudo.entidade`.)
    my %reposta;
    $reposta{lc $1} = 1 while $fora =~ m{\bADD\s+CONSTRAINT\s+(\w+)\s+CHECK\b}gi;
    $fora =~ s{\bDROP\s+CONSTRAINT\s+(?:IF\s+EXISTS\s+)?(\w+)}
              {$reposta{lc $1} ? q{ } : qq{DROP CONSTRAINT $1}}gie;

    print $fora;
  ' "$1"
}

encontrados=0
pendentes=0

# Ordem numérica estável; nullglob evita o literal do glob quando não há match.
shopt -s nullglob
for arquivo in "$dir"/*.up.sql; do
  base="$(basename "$arquivo")"
  versao="${base%%_*}"
  [[ "$versao" =~ ^[0-9]+$ ]] || continue

  # 10# força base decimal: 000006 sem isso seria lido como octal e explodiria em 000008/000009.
  if (( 10#$versao <= 10#$versao_atual )); then
    continue
  fi
  pendentes=$((pendentes + 1))

  while IFS= read -r comando; do
    [[ -n "$comando" ]] || continue
    echo "::error file=${arquivo}::comando destrutivo em migration pendente: ${comando}"
    encontrados=$((encontrados + 1))
  done < <(normalizar "$arquivo" | grep -oiE "$padrao_destrutivo" || true)
done
shopt -u nullglob

if (( encontrados > 0 )); then
  cat >&2 <<EOF

Guard anti-destrutivo REPROVOU: $encontrados comando(s) destrutivo(s) em migration pendente.

Isto não é um erro de configuração — é o guard fazendo o trabalho dele. Migration destrutiva
não entra em produção por merge automático (RN02 do PRD 0016).

Para seguir, a task que introduziu a migration precisa:
  1. documentar no próprio PRD por que a remoção é necessária e o que acontece com o dado;
  2. confirmar que o código da revisão ANTERIOR sobrevive ao schema novo (expand-contract, RN01)
     — lembre que a migration roda ANTES do deploy, com a revisão antiga ainda servindo tráfego;
  3. aplicar o passo destrutivo de forma deliberada, com autorização explícita.

Remover coluna/tabela em uso quase sempre quer dizer duas tasks: expand agora, contract depois.
EOF
  exit 1
fi

echo "Guard anti-destrutivo OK — $pendentes migration(s) pendente(s) analisada(s), nenhuma destrutiva."
