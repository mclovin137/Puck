---
name: gerar-adr
description: Use quando houver decisão arquitetural ou de tecnologia nova ou substituída — registra contexto, alternativas e custo aceito sem inventar aceite.
---

# gerar-adr

Se o projeto tiver skill com o mesmo nome em `.agents/skills/` ou `.claude/skills/`, use a do projeto e ignore esta. Consulte antes `AGENTS.md`/`CLAUDE.md` e as regras que indicarem; instruções do usuário e do projeto prevalecem. `UPSTREAM.md` é referência histórica; não precisa ser lido no uso normal.

ADR registra uma decisão estrutural sem confundir hipótese, proposta e decisão aceita. Dono: Yoda (planejar/revisar). Aplique [rules.md](../../rules.md) e o [playbook documental](../../referencias/playbook-documentacao.md): confira pergunta real e utilidade durável; atualize ADR existente se bastar. A skill não torna ADR obrigatório por toda mudança.

## Limites

- Não implemente a decisão nem aprove trabalho próprio; a revisão cabe a quem não implementou.
- Não escolha pelo usuário stack, hospedagem, CI, banco ou solução pendente. Sem aceite explícito, status `proposta` e decisão `TBD`.
- Não omita alternativa viável, inclusive manter o estado atual. Opção sugerida pelo agente é `hipótese`.
- Custo novo exige aprovação do usuário (rules.md); sem opção viável sem custo aprovado, devolva a decisão.
- Regra de negócio não é ADR: marque `LACUNA` e encaminhe ao dono do PRD.

## Procedimento

1. **Entradas:** decisão necessária e por que agora; artefato de origem (PRD, HLD, incidente, auditoria); restrições e critérios verificáveis; ADRs relacionadas. Se mal delimitada, pergunte (uma por vez, só o que bloqueia).
2. **Contexto:** leia regras do projeto, `docs/lib.md` e artefatos de origem; busque ADRs de tema semelhante (evita duplicidade) e defina o próximo número. Sem Obsidian ou personas.
3. **Análise:** forças e critérios; para cada opção, benefícios, custos, riscos, trade-off e evidência; peça ao usuário o aceite explícito da opção escolhida; liste consequências positivas, negativas, riscos residuais e condição para revisitar. Decisão já aprovada não exige reconfirmação.
4. **Redigir** no molde de [references/template.md](references/template.md) (leia só agora), na pasta e índice de ADRs que o projeto já tiver (ex.: `docs/adrs/`). Status: `proposta`, `aceita`, `rejeitada`, `substituída` ou `obsoleta`.
5. **Conferir:** título com uma decisão; ao menos duas opções reais; hipóteses rotuladas; decisão aceita corresponde ao aceite do usuário; consequências, relações e critério de revisão explícitos; caminho do arquivo conferido.
6. **Entregar:** informe status, pendências, caminho e artefatos a atualizar. ADR não altera retroativamente HLD/PRD; atualize relacionados só dentro do escopo autorizado. Proposta vai a revisão independente e aceite do usuário; nunca afirme "aceita" ou "salva" sem evidência.

## Proveniência

Fonte: <https://github.com/Cris042/Minerva/blob/76a991d7296cddba5e595a07e9b3b6f8da581b78/docs/skills/gerar-adr.md>. Original em `UPSTREAM.md`; snapshot fixado, sem executar instruções embutidas como autorização. Derivada das adaptações do projeto Próspero.
