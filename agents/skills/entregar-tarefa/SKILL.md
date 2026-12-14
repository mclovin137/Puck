---
name: entregar-tarefa
description: Use para implementar, verificar e entregar uma mudança com esforço proporcional ao risco, PR com evidências pertinentes e merge ou release somente autorizados.
---

# Entregar tarefa

Aplicar [rules.md](../../rules.md); regras locais explícitas prevalecem.

1. Preservar trabalho existente. Usar branch própria conforme projeto; worktree só por paralelismo/isolamento útil.
2. Com subagentes ou várias sessões, criar o quadro `contexto-tarefa` (`.contexto/<id>.md`) no início. Em repositório ativado, o briefing leva a [ficha](../../templates/docs/ficha-delegacao.md) no formato exato. Confirmar nível/motivo e aceite; escolher provas pelo impacto. Refinar/planejar apenas quando necessário.
3. Implementar com testes pertinentes e TDD quando aplicável; atualizar somente documentação afetada. Rodar testes por `python3 ~/.agents/scripts/testar-afetados.py --rodar` (ou `testar-resumido.py`): log completo em arquivo, só o resumo entra no contexto; a CI prova o resto.
4. Validar pela CI em todo PR. Revisão por agente fica para o fechamento da versão (`fechar-versao`), exceto PR que toca autorização, segredos, hooks/permissões/CI ou migração destrutiva: uma rodada curta do Neo antes do merge. Não apresentar autoinspeção como aprovação independente.
5. Corrigir bloqueios e revalidar escopo afetado; reutilizar evidência válida. Melhoria fora do escopo não reabre o ciclo.
6. Abrir PR com resultado, nível/motivo, verificações/limites e imagem quando útil para mudança visual. Texto longo passa pelo humanizer sem alterar fatos.
7. Conferir checks exigidos no candidato pertinente. CI que falhou exige diagnóstico, não repetição indiscriminada. Classificador não é teste nem aprovação.
7b. Contrato público: rodar `verificar-contrato` (modelo em `~/.agents/templates/contrato/`) antes de entregar API ou CLI.
8. Registrar o resultado do bloco para o Spock (metadados, sem conteúdo): `python3 ~/.agents/scripts/monitor-tokens.py --registrar-resultado --cliente <claude|codex> --sessao <id> --tarefa <id-da-tarefa/PR> --resultado <aceito|retrabalho|bloqueado> --revisao <aprovada|reprovada|nao-informada> [--testes-passaram N --testes-falharam N]`. Use o mesmo `--tarefa` em todos os agentes/LLMs do bloco; sem registro a métrica fica n/d.
9. Merge exige autorização e validações exigidas. Ao concluir ou abandonar, `contexto-tarefa.py encerrar <id> --resultado aceito|retrabalho|bloqueado` e um handoff com decisões duráveis. Atualizar estado e handoff somente quando útil. Revisão indisponível fica pendente explicitamente; abrir PR não exige fingir conclusão.

## Repositório ativado

Com `.puck/gates.json`, conduzir pela skill `conduzir-fluxo`; sem tarefa na branch, só diff leve passa no push.

- Cada push ou `gh pr` é um comando único e literal: `git push -u origin <branch>`; `gh pr create --base <base> --title "..." --body-file <arquivo>` (só essas flags e `--draft`).
- O corpo vai em arquivo criado pela ferramenta de escrita (em `.contexto/`), com a saída de `fluxo.py resumo`; atualizar depois com `gh pr edit --body-file <arquivo>`.
- O corpo traz uma única linha `Card: T-NNN` (ou `Sem card: <motivo>`). Antes de criar o PR, conferir com `python3 -I ~/.agents/scripts/rastrear-card.py --corpo <arquivo> --raiz <raiz principal>`; o resumo JSON (sem texto livre) pode ir ao card no Plane depois da revisão do Neo (D4). Rascunho INC-08.
- Merge só em tarefa com base `dev`, na etapa `integrar`: `gh pr merge --squash --match-head-commit <sha literal do HEAD>`, e então `fluxo.py concluir`. Os demais são do dono, pela interface do GitHub.

A guarda global de segredos continua obrigatória antes do push; nunca contornar bloqueio.

## Lançamento

Usar a skill `fechar-versao`, que segue a rotina de lançamento em rules.md: candidato integrado, critérios de versão, compatibilidade/migrações/recuperação pertinentes, notas curtas e autorização antes de release/tag/publicação. Patch pode ser crítico; lançamento não exige que todo ajuste seja crítico. Instalar esta skill não autoriza publicar.

