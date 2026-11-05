# Molde de ADR

Arquivo `<pasta de ADRs do projeto>/adr-NNN-<slug>.md` (ASCII minúsculo, hifens); próximo `NNN` conforme o índice existente.

```markdown
---
date: AAAA-MM-DD
status: proposta|aceita|rejeitada|substituída|obsoleta
---
# ADR NNN: <título: uma única decisão estrutural>

## Para o futuro agente
<O que foi decidido ou segue pendente e quando esta ADR importa.>

## Contexto e escopo
<Problema, origem (PRD/HLD/incidente), por que decidir agora.> Afetado: <itens>. Fora de escopo: <itens>.

## Forças e critérios (verificáveis: funcionais, operacionais, segurança, dados, manutenção, reversibilidade, custo)

## Opções consideradas (inclui manter o estado atual; mínimo duas reais)
### Opção N: <nome> — status: candidata|hipótese|descartada|escolhida
Benefícios; custos e limitações; riscos; trade-off (ganha / aceita perder); evidências ou TBD.

## Decisão
<Opção aceita explicitamente pelo usuário, ou TBD.>

## Consequências
Positivas; negativas; riscos residuais e tratamento.

## Impacto nos artefatos e relações
PRD/HLD/código/operação afetados; origem; ADRs relacionadas; substitui / substituída por.

## Critério para revisitar (condição objetiva)

## Aceite
Decisor: <usuário ou TBD>. Evidência do aceite: <registro ou TBD>.

## Histórico
- AAAA-MM-DD: criada com status <status>.
```
