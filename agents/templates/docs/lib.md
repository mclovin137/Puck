# Bibliotecas e ferramentas do projeto <nome>

Inventário conferido nos manifests/lockfiles. Manifest e lockfile são a fonte de versão; este arquivo explica o que cada dependência faz e é atualizado na mesma alteração que muda esses arquivos. Não listar pacote planejado como usado nem copiar a transitividade inteira.

## Runtime

| Componente | Versão/fonte | Finalidade | Estado |
| --- | --- | --- | --- |
| `<biblioteca>` | `<versão>` em `<manifest>` | <para que serve> | Em uso |

## Ferramentas de desenvolvimento e CI

| Ferramenta | Versão/fonte | Finalidade | Estado |
| --- | --- | --- | --- |
| `<ferramenta>` | `<versão ou arquivo de workflow>` | <para que serve> | Em uso |
| `lizard` (+ `pathspec`, `pygments`) | `1.26.1` por hash em `scripts/ci/requisitos-metricas.txt` | Complexidade e duplicação no passo informativo de métricas do `ci.yml` | Em uso só na CI completa; renovação pelo Dependabot (`pip`, `/scripts/ci`) |

## Referências

Skills, agentes e guias mantêm proveniência e licença em seus arquivos. Referência não é dependência de runtime.

Se o projeto usar só a biblioteca padrão da linguagem, registrar esse fato aqui em vez de deixar a tabela vazia.
