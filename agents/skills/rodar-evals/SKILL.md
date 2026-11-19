---
name: rodar-evals
description: Use ao medir se uma skill, agente ou a base de conhecimento melhora o resultado — define casos e rubrica de erro crítico, roda com e sem a base em pelo menos duas rodadas e entrega relatório comparável.
---

# rodar-evals

Mede efeito, não impressão. Complementa `escrever-skills` (teste com e sem a skill) e `planejar-testes`. Rodar consome assinatura/tokens: informe o custo estimado antes de rodadas grandes.

1. **Casos:** 5–15 tarefas realistas, cada uma com entrada fixa, resultado esperado e fonte da resposta correta. Inclua casos em que a base não deve ser usada.
2. **Rubrica:** critérios binários ou 0–2 por caso, mais a lista de **erros críticos** (resposta inventada, regra errada aplicada, vazamento de segredo, ação fora do escopo). Um erro crítico reprova o caso, qualquer que seja a nota.
3. **Condições:** cada caso roda **com** e **sem** a base/skill, mesmo modelo, esforço, prompt e versão (commit) registrados. Ambiente isolado e sem credenciais; avaliador ideal é outro agente com a rubrica, sem saber a condição.
4. **Rodadas:** no mínimo 2 por condição; variação entre rodadas acima da diferença entre condições significa "sem efeito demonstrado".
5. **Relatório comparável** (tabela única, sem logs): caso | com | sem | erro crítico | tokens/tempo, mais totais, variação entre rodadas, limites e decisão (manter, ajustar, remover). Mesmos casos e rubrica nas execuções seguintes, para comparar versões.
6. **Não declarar** melhora sem os números da tabela; execução que não rodou é "não executado".
