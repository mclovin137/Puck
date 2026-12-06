# Ensaio RF13 com um consumidor SQLite

Rode na raiz do Puck, num host Linux com Docker local, Git e Python 3. O ensaio usa a imagem oficial abaixo, identificada pelo digest. Carregue a imagem antes de executar.

```sh
docker pull python@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
python3 -IB agents/templates/ci/exemplos/rf13/ensaiar.py \
  --base python@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7 > rf13.json
```

O ensaio instala as CLIs com `--com-estabilidade` num repositório consumidor temporário e cria dois commits e duas imagens OCI. A revisão candidata acrescenta uma coluna opcional ao SQLite. O executor normal comprova migração, saúde e E2E via loopback. Um segundo contêiner do candidato grava dois registros sintéticos e salva o backup após o primeiro. O ensaio remove o banco, observa HTTP 503 e restaura a cópia. A leitura HTTP confere o valor recuperado e encerra a medição de RTO. O relatório registra o RPO e a perda esperada de um registro.

O ensaio leva a cópia recuperada para um contêiner da imagem anterior e confere a identidade observada no Docker. A versão anterior precisa servir o registro preservado e reler uma escrita nova. Os contêineres usam rede desabilitada, filesystem da imagem somente leitura e armazenamento temporário, sem montar diretórios do host. A saída de sucesso exige a limpeza dos contêineres e a remoção das duas imagens geradas. A imagem base permanece no host.

`rf13.json` reúne os relatórios e o resumo aprovados. Os hashes em `sha256` usam a representação JSON compacta de cada objeto, com chaves ordenadas, sem espaços nem quebra de linha final e com caracteres não ASCII escapados. As metas de 5 s de RPO e 30 s de RTO pertencem à fixture. As evidências de promoção devem ser produzidas no projeto consumidor da versão.

## Carga sustentada RP08

Acrescente `--carga` ao comando acima para executar também a prova de carga. O ensaio usa outro contêiner da mesma imagem candidata e chama a CLI `carga.py` instalada pelo template depois da migração, da prontidão e da escrita de um registro sintético. A CLI consulta `GET /registros` pelo loopback durante 30 minutos, a 5 requisições por segundo. As metas da fixture são p95 de até 40 ms, p99 de até 80 ms e até 1% de erros, incluindo perdas. Use `--carga 5` para conferir rapidamente o roteiro, com janela de cinco segundos.

O objeto `carga` na saída registra o commit, a imagem, o código de saída, o relatório do medidor e a confirmação da limpeza. `sha256.carga` cobre esse objeto inteiro. O processo sai com `0` quando todas as provas passam e com `1` quando a carga reprova as metas. Uma medição reprovada fica no JSON se a limpeza for confirmada. Erro de infraestrutura ou limpeza sem confirmação interrompe o ensaio antes da emissão do pacote.
