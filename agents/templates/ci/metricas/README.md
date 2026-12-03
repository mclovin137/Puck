# metricas

`metricas-fluxo.py`: coletor de métricas do fluxo (etapas, revisões, CI) usado por `metricas-fluxo.yml`, copiado para `scripts/ci/` do projeto.

`metricas-qualidade.py`: métricas de qualidade informativas (complexidade ciclomática, duplicação e cobertura de linhas), chamado pelo passo `Métricas de qualidade (informativo)` do job `test-review` do `ci.yml`. Vai para `scripts/ci/` junto com `requisitos-metricas.txt`.

- Ferramenta: `lizard`, que só lê texto e não executa o código analisado. Roda como `python -m lizard` com cwd num diretório temporário vazio, para que o interpretador não importe nada da raiz analisada (um `lizard.py` do repositório não toma o lugar da ferramenta). As exclusões `-x` são ancoradas na raiz absoluta. Nomes de arquivo e de função entram na tabela escapados (HTML, Markdown, caracteres de controle) e truncados em 200 caracteres. Instalado num venv em `$RUNNER_TEMP` com `pip install --require-hashes --only-binary :all:`. Versão e hashes de `lizard`, `pathspec` e `pygments` ficam em `requisitos-metricas.txt`; o Dependabot (`pip`, `directory: /scripts/ci`) renova, e a `ci-rapida` prova a instalação por hash quando o PR altera o arquivo. Para regenerar à mão: `uv pip compile --generate-hashes requisitos-metricas.in -o requisitos-metricas.txt`.
- Cobertura: primeiro relatório existente entre `coverage.xml`, `coverage/cobertura-coverage.xml` e `target/site/jacoco/jacoco.xml`. Sem relatório imprime "sem relatório"; link simbólico, arquivo acima de 50 MB ou XML malformado imprimem "indisponível".
- Diretórios ignorados: `.git`, `node_modules`, `.venv`, `venv`, `target`, `build`, `dist`, `vendor` e `__pycache__`.
- Saídas: 0 tudo impresso; 1 alguma métrica indisponível (lizard ausente ou com falha, formato não reconhecido, relatório recusado); 2 uso inválido. O passo tem `continue-on-error: true`: não reprova o job nem o `gate`, e não há limiar numérico.
