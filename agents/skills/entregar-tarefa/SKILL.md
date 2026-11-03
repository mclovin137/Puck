---
name: entregar-tarefa
description: Use para implementar, verificar e entregar uma mudança com esforço proporcional ao risco, PR com evidências pertinentes e merge ou release somente autorizados.
---

# Entregar tarefa

Aplicar [rules.md](../../rules.md); regras locais explícitas prevalecem.

1. Preservar trabalho existente. Usar branch própria conforme projeto; worktree só por paralelismo/isolamento útil.
2. Confirmar nível/motivo e aceite; escolher provas pelo impacto. Refinar/planejar apenas quando necessário.
3. Implementar com testes pertinentes e TDD quando aplicável; atualizar somente documentação afetada.
4. Validar pelo nível: leve com verificação do autor; normal com uma revisão independente; crítica com revisão e QA independentes, mais especialistas com gatilho. Não apresentar autoinspeção como aprovação independente.
5. Corrigir bloqueios e revalidar escopo afetado; reutilizar evidência válida. Melhoria fora do escopo não reabre o ciclo.
6. Abrir PR com resultado, nível/motivo, verificações/limites e imagem quando útil para mudança visual. Texto longo passa pelo humanizer sem alterar fatos.
7. Conferir checks exigidos no candidato pertinente. CI que falhou exige diagnóstico, não repetição indiscriminada. Classificador não é teste nem aprovação.
8. Merge exige autorização e validações exigidas. Atualizar estado e handoff somente quando útil. Revisão indisponível fica pendente explicitamente; abrir PR não exige fingir conclusão.

A guarda global de segredos continua obrigatória antes do push; nunca contornar bloqueio.

## Lançamento

Seguir a rotina de lançamento em rules.md: candidato integrado, critérios de versão, compatibilidade/migrações/recuperação pertinentes, notas curtas e autorização antes de release/tag/publicação. Patch pode ser crítico; lançamento não exige que todo ajuste seja crítico. Instalar esta skill não autoriza publicar.

