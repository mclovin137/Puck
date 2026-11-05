---
name: fluxo-git
description: Fluxo de versionamento deste projeto, conforme docs/roles.md §6.5 — nomenclatura de branch, regras de push, abertura de PR e rastreabilidade. Usar em todo trabalho com git neste repositório.
---

# Fluxo Git

Garante rastreabilidade e organização: cada task tem branch própria e todo push passou pelo gate de auditoria (docs/roles.md §6.4).

> **Fluxo pleno (a partir de 2026-07-20 — MVP validado):** o modo MVP transitório (direto na `main`) **encerrou** com a validação da veterinária. **Nenhuma alteração na `main` por commit solto — cada task numa branch própria → PR → merge.** As regras abaixo valem integralmente. Gates inalterados: gitleaks pré-push, CI verde e auditoria de julgamento antes do merge.

## Nomenclatura de branch

Depende da classificação da task (docs/roles.md §6.3.5 — rode `.github/scripts/classificar-task.sh`).

**Task de épico** — leva o `NNNN` da linha dela na tabela do PRD do épico:

```
feature/NNNN-nome-da-task      nova funcionalidade
fix/NNNN-nome-do-ajuste        correção
chore/NNNN-nome-da-manutencao  manutenção/tooling
refactor/NNNN-nome-do-refactor refatoração sem mudança de comportamento
```

**Task pontual** — **sem `NNNN`**, porque não há arquivo de task nem PRD:

```
fix/nome-curto
chore/nome-curto
refactor/nome-curto
content/nome-curto             conteúdo clínico (fichas, casos)
```

Os PRs #39, #41 e #42 usaram branch sem `NNNN` porque a regra antiga não previa este caso e a
alternativa era inventar número de task. A nomenclatura agora cobre os dois.

## Regras (docs/roles.md §6.5)

1. **Nunca** misturar múltiplas tasks na mesma branch.
2. **Nenhum push sem o gate pré-push; nenhum merge sem CI verde + revisão de julgamento** (docs/roles.md §6.4.1). O CI existe: a skill `auditoria` cobre o passe de julgamento e os itens mecânicos ainda não automatizados (docs/roles.md §6.4.5).
3. **Task de épico:** nenhum PR sem a linha da task no PRD do épico e sem testes mínimos.
   **Task pontual:** nenhum PR sem o corpo descrevendo o que muda, por quê e como foi testado — o PR
   é o registro que substitui o PRD (docs/roles.md §6.2.5).
4. Arquivo fora do escopo previsto só entra no diff se a linha da task no PRD for atualizada antes.
5. Commits pequenos e descritivos, em PT-BR, no imperativo ("adiciona", "corrige").

## Antes do push — sequência obrigatória

1. `plan.md` reflete o estado final da task; `state.md` atualizado.
2. Auditoria executada e **APROVADA**.
3. Push da branch da task (nunca direto na `main`).

## Abertura de PR

Use o template `.github/pull_request_template.md`. O corpo do PR deve conter:

- **Resumo** da alteração
- **Classificação**: PONTUAL ou ÉPICO (saída de `.github/scripts/classificar-task.sh`)
- **PRD do épico** (`docs/prd/ENN-*.md`) e o nº da linha da task — *só para task de épico*
- **O que muda e por quê** — *para task pontual, esta seção substitui o PRD*
- **ADRs** relacionados (quando existirem)
- **Arquivos principais** alterados
- **Testes executados** (e resultado)
- **Riscos** conhecidos
- **Evidências de validação** (saída de testes, screenshots, logs)
- **Observações para revisão**

Após abrir o PR, o CI/CD executa todos os testes definidos (docs/roles.md §2, etapa 8). PR só merge com pipeline verde.

## Ao concluir a task (pós-merge)

1. Atualizar `state.md` (só se o estado do projeto mudou) e `docs/roadmap.md` (status do item).
   Podar o `plan.md`: o detalhe da task fechada migra para `docs/historico/plan-detalhado.md` e a
   seção corrente passa a ser a task seguinte (teto ~150 linhas).
2. Registrar a sessão no vault Obsidian: `/obsidian-log` + `/obsidian-decide` (docs/roles.md §6.13).

## Skills de apoio

`github-ops` (operações de PR, issues, CI e releases via gh CLI).
