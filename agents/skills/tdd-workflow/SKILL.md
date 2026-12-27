---
name: tdd-workflow
description: Use para regra de negócio ou bug reproduzível quando teste primeiro for viável; aplicar RED/GREEN/REFACTOR sem exigir teste novo em ajuste visual, configuração ou refatoração já protegida.
---

# TDD proporcional

Aplicar [rules.md](../../rules.md) e regras locais explícitas. O [upstream](UPSTREAM.md) é referência; não amplia gatilhos.

1. RED: escrever o menor teste do comportamento e executá-lo (`testar-resumido.py -- <comando>`; não trazer o log inteiro ao contexto); conferir que falha pelo motivo esperado.
2. GREEN: implementar o necessário e executar o teste e o conjunto afetado.
3. REFACTOR: melhorar a estrutura preservando o comportamento e os testes verdes. Em back-end, é aqui que se confere o [contrato de back-end](../../templates/docs/padrao-backend.md), com atenção a camadas, nomes, SOLID e Object Calisthenics.

Bug reproduzível começa por regressão quando viável. Regra crítica deve proteger invariantes e negativos relevantes. Refatoração pode reutilizar testes existentes; visual/configuração usa prova apropriada sem fabricar RED artificial.

O implementador pode escrever e rodar testes. QA independente, quando exigido pelo nível, avalia suficiência e evidências; não precisa executar tudo outra vez. Se TDD não foi praticado, não alegar RED/GREEN. Evidência posterior ao código continua válida como teste, com origem verdadeira.

Sem meta fixa de cobertura. Testes isolados, repetíveis e com espera por condição observável; sem sleep fixo como prova.

