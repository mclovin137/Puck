---
name: rodar-evals
description: Use para medir o efeito de uma skill, agente ou base de conhecimento, ou para verificar regressões críticas antes de promover uma versão. Use casos reproduzíveis, rubrica de erros críticos e pelo menos duas rodadas.
---

# rodar-evals

Mede efeito, não impressão. Complementa `escrever-skills` (teste com e sem a skill) e `planejar-testes`. Rodar consome assinatura/tokens: informe o custo estimado antes de rodadas grandes.

## Avaliação de código em fixture descartável

Use `agents/scripts/executar-evals-codigo.py` para avaliar tarefas de código comuns sem colocar o aceite no prompt ou na imagem. A fixture é um diretório com `fixture.json` (`versao_esquema: 1`, `tarefa`, `arquivos` e `editaveis`) e os arquivos declarados. O arquivo de aceite é JSON separado, com `versao_esquema: 1` e `casos`, cada um contendo `entrada` e `esperado`.

Exemplo de execução local com cliente configurado e imagem já presente:

```bash
python3 agents/scripts/executar-evals-codigo.py \
  --fixture evals/codigo/minha-tarefa \
  --aceite /caminho-externo/aceite.json \
  --cliente caminho-do-cliente \
  --imagem sha256:<digest-local> \
  --rodadas 2 --max-chamadas 2 --executar
```

O cliente recebe somente tarefa e conteúdo da fixture; sua resposta deve ser JSON com `arquivos`, contendo substituições apenas para os caminhos em `editaveis`. Cada resposta é aplicada a uma cópia nova legível pelo UID `65532`; apenas a raiz montada e seu conteúdo recebem permissões de leitura, e o mount é somente leitura. O Docker precisa estar local e ter a imagem por digest; imagens que declaram volumes automáticos são recusadas. A execução usa rede desativada, usuário sem privilégios, capacidades removidas e limites de CPU, memória e processos. O JSON de entrada, inclusive `null`, é encaminhado por stdin. O container tem nome exclusivo e o executor tenta removê-lo com seus volumes tanto após sucesso quanto após erro ou timeout. stdout e stderr do cliente e do Docker têm limite individual de 1 MiB. O esperado fica no executor host. Qualquer erro de validação, cliente ou infraestrutura resulta em `incompleto` (código 2); todas as rodadas reprovadas resultam em `reprovado` (código 1); ao menos uma rodada aprovada resulta em `aprovado` (código 0). O executor não instala imagem, não chama rede e não estima custos.

## Regressão de uma versão

1. Fixe o commit candidato e valide o dataset sanitizado com `validar-evals.py`. Use casos versionados com fontes e critérios reproduzíveis. Para comparar com uma versão anterior, mantenha os mesmos bytes do dataset, cliente, modelos, esforço, número de rodadas e condição. Em `com-base`, use também o mesmo lock e limite de consultas. Revise os documentos aptos a serem enviados ao cliente antes de executar.
2. Com as chamadas autorizadas, execute `executar-evals.py` sobre o candidato com pelo menos duas rodadas e limite explícito de chamadas. Use o [contrato e os comandos do executor](../../scripts/README.md#execução-local-de-regressão-executar-evalspy). O avaliador recebe a rubrica sem a identificação da versão avaliada.
3. Confira o JSON com `verificar-evidencia-evals.py` usando o SHA completo do candidato. Saída `0` significa execução completa sem falha crítica. Saída `1` bloqueia a promoção por falha crítica ou por regressão: com as mesmas condições da evidência anterior, um caso que perde metade ou mais das rodadas aprovadas. Saída `2` deixa a prova pendente por erro ou evidência inválida, incompleta ou divergente. Registre a variação de rodadas aprovadas quando as condições coincidirem.
4. Em projeto com `--com-evals`, siga o [gate de promoção](../../templates/ci/README.md#gate-de-evals-em-promoções). O último commit altera apenas `evals/evidencia.json` e tem como pai o candidato avaliado. Confira o check `evidencia-evals` no PR.

## Comparação com e sem contexto

1. **Casos:** 5–15 tarefas realistas, cada uma com entrada fixa, resultado esperado e fonte da resposta correta. Inclua casos em que a base não deve ser usada.
2. **Rubrica:** critérios binários ou 0–2 por caso, mais a lista de **erros críticos** (resposta inventada, regra errada aplicada, vazamento de segredo, ação fora do escopo). Um erro crítico reprova o caso, qualquer que seja a nota.
3. **Condições:** cada caso roda **com** e **sem** a base/skill, mesmo modelo, esforço, prompt e versão (commit) registrados. Ambiente isolado e sem credenciais; avaliador ideal é outro agente com a rubrica, sem saber a condição.
4. **Rodadas:** no mínimo 2 por condição; variação entre rodadas acima da diferença entre condições significa "sem efeito demonstrado".
5. **Relatório comparável** (tabela única, sem logs): caso | com | sem | erro crítico | tokens/tempo, mais totais, variação entre rodadas, limites e decisão (manter, ajustar, remover). Mesmos casos e rubrica nas execuções seguintes, para comparar versões.
6. **Não declarar** melhora sem os números da tabela; execução que não rodou é "não executado".
