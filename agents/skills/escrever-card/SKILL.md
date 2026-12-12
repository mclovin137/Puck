---
name: escrever-card
description: Use ao decompor um PRD em cards verificáveis para `docs/cards/`, com requisitos rastreáveis, casos de teste e critérios de aceite; inclui proposta de roadmap em `.contexto/`.
---

# escrever-card

Produza Markdown para revisão do Oráculo. O destino é `docs/cards/<T-NNN>.md`; não escreva no Plane nem altere `docs/roadmap.md`. Aplique as regras do projeto e use o molde único [card.md](../../templates/docs/card.md). A skill não aprova o card nem a implementação.

## Preparar

1. Leia o PRD pertinente, as regras do projeto, os ADRs/HLDs que delimitam o escopo e o molde do card. Confira o estado atual do código quando isso ajudar a distinguir o existente do proposto.
2. Preserve os IDs e termos do PRD. Cada requisito do card aponta para um requisito existente, como `RF-001`; não invente requisitos, métricas, decisões nem aceite. Dúvida que muda escopo ou comportamento vira pergunta curta ao Sherlock/Oráculo.
3. Confira a forma esperada pelo `validar-card.py`: nome `T-001.md` compatível com o título `T-001`, linha `PRD: <caminho relativo>`, dez seções do molde, IDs de teste `TC-001` e requisitos `RF-001`. IDs de teste devem ser únicos entre cards do mesmo PRD.

## Escrever

- Mantenha um resultado coeso por card: resumo, exclusões, requisitos, fluxo principal e erros, layout (ou motivo para não se aplicar), testes, aceite, prova, dependências/riscos/decisões e responsáveis.
- Por padrão (v1.15.0), a seção de testes nasce da skill `planejar-testes`: casos `TC-xxx`, categorias, massa e aceite justificados. Só dispense com motivo escrito no próprio card.
- Preencha todas as dez seções do molde. Para cada teste, informe requisito coberto, categoria, partida, roteiro, resultado esperado e evidência; se ainda não executado, escreva `pendente`.
- Cada critério de aceite cita um `TC-001` da tabela ou um comando entre crases. Os comandos descrevem provas a executar, não resultados já obtidos.
- Quando não houver informação, registre a lacuna ou pergunte; não use placeholder como se fosse decisão. Marque explicitamente o que é hipótese.
- Salve somente a proposta de card no escopo autorizado. Registre a proposta de roadmap em `.contexto/`; o Oráculo decide eventuais alterações em `docs/roadmap.md`.

## Seção planejar-roadmap

Ao decompor um PRD em cards, proponha no máximo 10 cards, em ordem de entrega, com IDs, resultado, dependências e motivo de precedência. Agrupe trabalho que possa ser entregue e verificado junto; cada dependência deve apontar para um card listado. Registre a proposta em `.contexto/` para decisão do Oráculo; não edite `docs/roadmap.md`.

## Conferir

Execute, quando o ambiente disponibilizar o validador instalado:

```text
python3 ~/.agents/scripts/validar-card.py docs/cards/T-001.md
python3 ~/.agents/scripts/verificar-rastreabilidade.py --prd <PRD> --cards docs/cards
```

Relate o que foi validado e o que ficou pendente. A existência de um comando no card não prova sua execução. Quem implementa não aprova a própria contribuição.
