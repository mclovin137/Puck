---
name: entregar-tarefa
description: Use para levar uma tarefa refinada até o merge — branch/worktree, implementação com TDD, trio de validação, PR com evidências, CI no SHA exato, triagem de achados e merge somente autorizado; inclui regras de release.
---

# entregar-tarefa

Regras do projeto prevalecem sobre este roteiro.

1. **Isolar:** branch nova a partir da base atual, com nome `tipo/escopo-curto` (`feat/`, `fix/`, `docs/`, `chore/`); worktree só se houver trabalho paralelo ou risco. Preserve alterações existentes; nunca `stash` sem tag nem remoção destrutiva.
2. **Planejar evidências:** para cada critério de aceite, defina o comando que o prova e quem o executa; reaproveite evidência válida.
3. **Implementar:** `tdd-workflow` (RED → GREEN → REFACTOR), padrões do projeto (`padroes-backend`), migração por `criar-migration`, documentação afetada no mesmo commit.
4. **Só em alterações maiores, validar em agentes separados de quem implementou (medium)** — mudança pequena segue com verificação determinística e vai direto a commit/push —, em modo de auditoria híbrida (CI decide itens mecânicos; diff em dois tempos — ver `pr-audit`). Na via rápida basta o agente do tema dominante; Yoda (`pr-audit`), Patrick Jane (testes, mutação quando couber) e Neo (`security-audit`). Trate os pareceres com `receber-revisao`.
5. **Triagem:** só achado **bloqueante** reabre o ciclo (vazamento, falso verde, comportamento errado, perda de dado, regressão). Não bloqueante vira correção barata ou `⚠️ DÍVIDA` junto ao ponto do código. Máximo de duas rodadas; a terceira sobe ao usuário.
6. **PR:** revise o texto do PR e da documentação nova com `humanizer` antes de publicar, sem alterar fatos, números ou evidências. Conteúdo: motivo, mudanças, trade-offs, evidências com contagens, limites do que não foi verificado e imagens se houver mudança visual. Commits curtos.
7. **CI:** confira os gates no SHA final; falha → `diagnosticar-ci` e `depurar-sistematicamente`. Revalidação proporcional: rode o gate que falhou no menor escopo e entregue ao CI.
8. **Merge:** somente com autorização do usuário (pontual ou registrada) e gates verdes no head final. Atualize roadmap/memória conforme o impacto e registre handoff se a sessão for terminar.

Antes do push, a guarda global `~/.agents/hooks/guarda-push-gitleaks.sh` verifica segredos nos commits a enviar; se bloquear, corrija o commit — nunca contorne o hook.

## Release
Instalação desta skill não autoriza release, tag ou publicação. Exige pedido explícito atual e CI verde no SHA exato.
