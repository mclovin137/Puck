---
date: 2026-12-10
status: aceita
---
# ADR 004 — Obsidian como fonte dos playbooks de consulta

## Contexto

O [roadmap da v1.12.0](../roadmap.md#base-de-conhecimento--alimentar-o-acervo-t-155--status-em-andamento-na-v1120-refinada-e-lote-1-validado-em-08122026) prevê consolidar referências de backend, coesão e acoplamento, banco relacional, segurança e SRE na Base do Puck. Os cartões do lote 1 foram promovidos no vault. A migração também precisa preservar os controles locais e a consulta em projetos com lock próprio.

## Opções consideradas

- Manter duas cópias das referências facilita a consulta sem vault, mas exige manter conteúdo e correções em dois lugares.
- Usar a base do Obsidian como fonte das referências permite consultar guias e cartões no mesmo snapshot. O operador precisa manter o lock e o checkout local e as sessões sem esse acesso recebem um diagnóstico explícito.

## Proposta

Manter as instruções executáveis e a taxonomia documental no Puck. Revisar os guias no vault, migrar o conteúdo útil dos cinco playbooks e fixar o snapshot revisado em um lock. A consulta lê somente objetos locais do snapshot aprovado. O leitor instalado usa o lock do projeto quando há uma entrada local e a configuração global do operador quando ela está ausente. Lock inválido encerra a consulta com diagnóstico.

As referências locais podem ser retiradas após validar os caminhos de consulta e a ausência de regressão nos evals. O resultado comparativo e a revisão dos guias ainda determinam o aceite da retirada.

**Retirada (PR B, aceita pelo dono em 28/12/2026):** remove `agents/playbooks/`, as descrições da pasta e os 7 arquivos gerenciados em `~/.agents/playbooks` (preservando arquivos locais extras do operador). Pendência mantida: comparativo de evals sem/com base e promoção do lock do vault pelo dono.

## Consequências e revisão

CI e sandbox podem operar com o contrato local e informar a indisponibilidade da base. O operador recupera a consulta restaurando a configuração, o lock e o checkout fixado. Reavaliar a decisão se um consumidor obrigatório depender dos playbooks sem acesso ao snapshot ou se o comparativo apontar regressão após a migração.
