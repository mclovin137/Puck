---
name: refinar-tarefa
description: Use antes de implementar qualquer bloco de tarefas, em mudança crítica, com dependências, três ou mais passos relevantes ou ambiguidade material — classifica o risco, fecha aceite e testes por bloco e planeja a sequência por resultado verificável; ajuste leve e local dispensa.
---

# Refinar e planejar tarefa

Aplicar [rules.md](../../rules.md), sobretudo classificação, especialistas e documentação. Skill local explícita prevalece.

1. Ler regras, tarefa, código e contratos pertinentes; consultar memória para trabalho não trivial. Não ler PRD/HLD/roadmap inteiro por rotina.
2. Bloco de tarefas: refinar antes de implementar, mesmo sem ambiguidade aparente (regra do Puck); a tarefa só fica pronta para iniciar com escopo, aceite, testes, dependências e exclusões registrados. Registrar nível e motivo; confrontar com pisos do classificador. Pedido leve e definido segue direto à implementação/verificação.
3. Fechar resultado observável, limites e provas. Normal pode usar brief curto na tarefa/PR; crítica explicita invariantes e recuperação aplicáveis.
3b. **Teste de prontidão** (normal com mais de um arquivo, ou crítica): releia o aceite como quem vai codar sem contexto. Sei exatamente quais arquivos mudar, quais estruturas e contratos criar, quais testes provam e como migrar ou reverter? Toda decisão de desenho que sobraria ao implementador vira decisão registrada (ou pergunta ao usuário) antes de implementar. Em crítica, um Severino novo, só leitura e sem o histórico da conversa, aplica o teste ao brief e devolve só as lacunas.
3c. **Back-end:** listar as regras do [contrato de back-end](../../templates/docs/padrao-backend.md) que a tarefa toca e a prova de cada uma. Rota nova define versão, DTOs, paginação e OpenAPI; tabela nova define índices e volume; efeito externo define outbox, inbox ou saga. Lacuna aqui impede a tarefa de ficar pronta.
4. Consultar somente especialistas com gatilho. Em repositório ativado (`.puck/gates.json`), todo briefing a um papel leva a ficha no formato exato de [ficha-delegacao.md](../../templates/docs/ficha-delegacao.md). Não exigir trio, ausência de gatilho registrada, parecer formal ou consenso para toda tarefa.
5. Resolver lacunas bloqueantes; decisão nova de negócio/arquitetura material vai ao usuário conforme autorização. Não repetir pergunta respondida.
6. Refinar uma vez por bloco; complementar só com mudança material. Registrar decisões e próxima ação na tarefa/PR. Plano separado e documento novo só por necessidade.

## Plano do fluxo (repositório ativado)

No fluxo `desenvolvimento`, gravar `.contexto/<T>-plano.json` antes do gate `plano-valido` (`conduzir-fluxo`):

```json
{"versao_esquema":1,"task_id":"<T>","objetivo":"...","subtarefas":[{"id":"S1","papel":"severino","skill":"tdd-workflow","depende_de":[],"arquivos":["src/x.py","tests/**"],"pronto":"critério verificável"}]}
```

- Chaves exatas. Id `S1` a `S999`, único; dependências existentes e sem ciclo; até 30 subtarefas e 30 entradas de arquivos no total.
- Caminho POSIX relativo; glob só `dir/**`; sem sobreposição; `.git` e `.puck/estado` são proibidos; papel restrito só recebe a própria fronteira.
- Caminho sensível (`.github/`, `.puck/`, `clientes/`, `agents/hooks/`, `.claude`, `.codex`, `AGENTS.md`, `CLAUDE.md`) é listado um a um e torna a tarefa crítica.
- Listar todos os arquivos que o diff vai tocar, inclusive testes e documentação: `escopo-do-plano` reprova o resto. O plano não muda depois de `refinar`.

Conferir com `python3 ~/.agents/scripts/validar-plano.py .contexto/<T>-plano.json --task <T>`.

## Planejar a sequência

Quando houver dependências ou vários passos relevantes (plano não aumenta o nível da mudança):

- Reutilizar objetivo, aceite e decisões existentes. Listar resultados, dependências, arquivos/áreas e o comando que verifica cada resultado.
- Dimensionar passos por resultado verificável; sem intervalos de 2–5 minutos, commit por passo ou teste novo para toda alteração.
- Registrar na tarefa/PR ou no plano da sessão; documento separado só com utilidade durável.
- Executar, ler os resultados e tratar bloqueios; reutilizar evidência válida e ampliar testes por impacto. Revisar o plano só no que mudar materialmente.
- Concluir com `verificar-antes-de-concluir` e `entregar-tarefa`, conforme o nível e a autorização.

Origem do trecho de planejamento: [obra/superpowers 7.0.0](https://github.com/obra/superpowers), MIT ([licença](../../plugins/fluxo/LICENSE-superpowers)). Detalhes preservados, como referência, em [writing plans](upstream-writing-plans/UPSTREAM.md) e [executing plans](upstream-executing-plans/UPSTREAM.md).
