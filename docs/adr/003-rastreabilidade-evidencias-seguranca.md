---
date: 2026-12-05
status: aceita
---

# ADR 003 — Rastreabilidade documental das evidências de segurança

A saída da auditoria de segurança passa a relacionar cada controle avaliado ao caso e ao commit, à evidência TRACE redigida, à decisão e à revalidação.

## Contexto

A [avaliação do ARTEX](../analises/artex-v1.10.0.md) mostrou que o Puck já registra essas informações. A síntese do relatório deixava ao leitor a tarefa de encontrar os vínculos entre os registros.

## Opções consideradas

- **Manter o relatório atual.** Evita uma tabela adicional e deixa a relação entre caso, evidência e decisão a cargo do leitor.
- **Acrescentar a tabela ao relatório existente.** Facilita conferir o resultado e a revalidação. Exige preencher uma linha por controle e manter as referências disponíveis.

## Decisão

Em 05/12/2026, o dono aprovou adotar só a melhoria documental de rastreabilidade das evidências. A [seção de saída da auditoria](../../agents/skills/security-audit/SKILL.md#saída) usa o [contrato TRACE existente](../../agents/agentes/neo/evidencia-handoff.md#unidade-trace). A avaliação do ARTEX permanece como referência documental.

## Consequências e revisão

Referências apontam para a evidência mínima redigida. Caso, commit e registro original permitem acompanhar a revalidação. Controles inconclusivos ou não avaliados permanecem explícitos, assim como artefatos indisponíveis. O formato entra na orientação de relatório. Instalação de ferramenta, execução de pentest e alteração de gates ficam fora desta decisão.

Revisitar o formato se uma revisão deixar de localizar evidências ou distinguir resultados inconclusivos.
