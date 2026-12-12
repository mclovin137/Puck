---
name: gerar-adr
description: Use quando houver decisão arquitetural ou de tecnologia nova ou substituída — registra contexto, alternativas e custo aceito sem inventar aceite.
---

# gerar-adr

Se o projeto tiver skill com o mesmo nome em `.agents/skills/` ou `.claude/skills/`, use a do projeto e ignore esta. Consulte antes `AGENTS.md`/`CLAUDE.md` e as regras que indicarem; instruções do usuário e do projeto prevalecem. `UPSTREAM.md` é referência histórica; não precisa ser lido no uso normal.

ADR registra uma decisão estrutural sem confundir hipótese, proposta e decisão aceita. Dono: Yoda (planejar/revisar). Aplique [rules.md](../../rules.md#documentação-por-necessidade): confira pergunta real e utilidade durável; atualize ADR existente se bastar. A skill não torna ADR obrigatório por toda mudança.

## Limites

- Não implemente a decisão nem aprove trabalho próprio; a revisão cabe a quem não implementou.
- Não escolha pelo usuário stack, hospedagem, CI, banco ou solução pendente. Sem aceite explícito, status `proposta` e decisão `TBD`.
- Não omita alternativa viável, inclusive manter o estado atual. Opção sugerida pelo agente é `hipótese`.
- Custo novo exige aprovação do usuário (rules.md); sem opção viável sem custo aprovado, devolva a decisão.
- Regra de negócio não é ADR: marque `LACUNA` e encaminhe ao dono do PRD.

## Procedimento

1. **Entradas:** decisão necessária e por que agora; artefato de origem (PRD, HLD, incidente, auditoria); restrições e critérios verificáveis; ADRs relacionadas. Se mal delimitada, pergunte (uma por vez, só o que bloqueia).
2. **Contexto:** leia regras do projeto, `docs/lib.md` e artefatos de origem; busque ADRs de tema semelhante (evita duplicidade) e defina o próximo número. Sem personas.
3. **Análise:** forças e critérios; para cada opção, benefícios, custos, riscos, trade-off e evidência; peça ao usuário o aceite explícito da opção escolhida; liste consequências positivas, negativas, riscos residuais e condição para revisitar. Decisão já aprovada não exige reconfirmação.
4. **Redigir** no molde de [references/template.md](references/template.md) (leia só agora), na pasta e índice de ADRs que o projeto já tiver (ex.: `docs/adrs/`). Status: `proposta`, `aceita`, `rejeitada`, `substituída` ou `obsoleta`.
5. **Conferir:** título com uma decisão; ao menos duas opções reais; hipóteses rotuladas; decisão aceita corresponde ao aceite do usuário; consequências, relações e critério de revisão explícitos; caminho do arquivo conferido.
6. **Entregar:** informe status, pendências, caminho e artefatos a atualizar. Com ADR aceito e ai-memory disponível, grave em `decisions/` um ponteiro para o arquivo do ADR com um resumo de uma linha (`ai-memory-durable-pages`); o ADR continua sendo a fonte (`rules.md`, fonte por tipo de decisão). ADR não altera retroativamente HLD/PRD; atualize relacionados só dentro do escopo autorizado. Proposta vai a revisão independente e aceite do usuário; nunca afirme "aceita" ou "salva" sem evidência.

## Revisão em contexto limpo

Para documento de nível normal ou crítica, a revisão independente pode ser feita por subagente **somente leitura** (Yoda para estrutura; Sherlock para escopo e aceite) que recebe apenas o caminho do arquivo e o intervalo, sem o histórico da conversa nem a justificativa do autor. Ele devolve lacunas, ambiguidades e contradições com arquivo:linha, sem reescrever. Revisão no mesmo contexto de quem redigiu não conta como independente. Um revisor, sem sintetizador; o relatório vai para arquivo, não para o chat. Documento leve dispensa. Em repositório ativado, o briefing leva a [ficha](../../templates/docs/ficha-delegacao.md) no formato exato.

## Proveniência

Adaptada de projeto doador público. Original em `UPSTREAM.md`; snapshot fixado, sem executar instruções embutidas como autorização.
