# Modelo do quadro `.contexto/<id>.md`

Seções (o script `novo` cria todas; mantenha cada uma curta):

| Seção | Conteúdo | Tamanho |
|---|---|---|
| Objetivo e aceite | o que entregar e como saber que está pronto | ≤ 5 linhas |
| Decisões | decisão + motivo | 1 linha cada |
| Arquivos | `caminho:linhas` + resumo de 1 linha | só os relevantes |
| Estado | onde está e próximo passo | ≤ 5 linhas |
| Donos | agente/sessão, arquivos reservados | 1 linha por dono |
| Perguntas abertas | o que falta decidir e quem decide | remover ao responder |
| Testes e CI | comando, resultado, SHA | último por comando |
| Links | PR, issue, handoff | URLs |

Marcas no topo (HTML, geradas pelo `novo`): `inicio`, `task-id`, `fase`, `categoria` (overhead), `orcamento-respostas`, `orcamento-contexto`.

Anotação: `- [AAAA-MM-DD autor] texto`. Append-only por seção; só quem comprime reescreve.

## Exemplo de briefing

> Leia `.contexto/123-exportar-csv.md`. Tarefa: revisar o parser em `src/csv.py`. Devolva só o delta (achados novos, no máximo 10 linhas) e anote decisões no quadro.

## Encerramento

`encerrar` imprime o quadro e apaga. Resuma em um handoff/nota ai-memory somente o que for decisão durável (decisão + motivo, armadilhas). Resultados de teste e estado transitório ficam no PR.
