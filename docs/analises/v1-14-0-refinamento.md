# v1.14.0 — Refinamento: análise de evals, tokens e retrabalho do fluxo

Rascunho de refinamento de 11/12/2026, feito fora do PC do dono. Não abre a versão nem altera a ordem do roadmap: a v1.14.0 segue depois da v1.13.0. A fatia 1 (abaixo) entra em `dev` por pedido do dono, como adiantamento independente; as demais fatias esperam o aceite deste refinamento.

## 1. O que já existe e não deve ser refeito

O pedido da v1.14.0 pede para "cruzar" fontes. Boa parte da coleta já existe; falta juntar e dar leitura.

| Pergunta da v1.14.0 | Fonte que já responde (parcialmente) | Lacuna |
| --- | --- | --- |
| Destino dos tokens por tipo de trabalho | `monitor-tokens.py` → `por_atividade` (categorias `codigo`, `teste`, `documentacao`, `configuracao`, `mista`, `sem_escrita`, `n/d`, derivadas das ferramentas de escrita, sem guardar caminho) | Não existe "análise/revisão" explícita; hoje é `sem_escrita`. Só Claude e Codex. |
| Tokens por papel | `monitor-tokens.py` → `por_agente` | Sessão principal é inferida; papel de subagente depende do cliente expor. |
| Tokens e retrabalho por skill | `monitor-tokens.py` → `por_skill` (tokens não aditivos; qualidade só com `--registrar-resultado`) | Sem taxa de aprovação de primeira por skill; sem ligação com evals. |
| Tokens por etapa | `monitor-tokens.py` → `fase_por_trace` (RF07, janela do trace) | Turno sem `task_id` fica sem fase até o INC-08. |
| Retrabalho e saúde do fluxo | Traces `.puck/traces/*.jsonl` (INC-01): `gate` com `ok`/`reprovado`/`pendente`, `avancar`, `decidir`, `concluir` | Ninguém agrega: reprovações por etapa, aprovação de primeira, tempo por etapa e escaladas ao dono não aparecem em relatório. |
| Evals por skill e histórico | `evals/evidencia.json` (esquemas 1 e 2) com `uso` e `duracao_ms` por rodada | O verificador só olha aprovação e falha crítica; tokens e latência gravados não são lidos. |

**Decisão proposta (D1):** a v1.14.0 não cria coletor novo. Cria um analisador offline que lê o que os coletores já gravaram. Coletores novos (Gemini, campos do trace preenchidos por hook) entram só quando o analisador mostrar que a falta de dado impede uma conclusão.

## 2. Fatias

| Fatia | Nível | Entrega | Depende de |
| --- | --- | --- | --- |
| **1 — analisador offline** (este PR) | normal | `agents/scripts/analisar-fluxo.py`: lê traces (`--traces-repo`), evidências de evals (`--evidencia`, em ordem) e o JSON do `monitor-tokens` (`--monitor`); emite JSON, Markdown ou CSV com etapas, papéis, skills, clientes, destino dos tokens, histórico de evals e sinais de diagnóstico | Nada além do que está em `dev` |
| 2 — rotina e Spock (rascunho em PR próprio, sobre a fatia 1) | normal | `auditar-tokens-semanal.py` anexa o relatório do analisador ao PR semanal; Spock passa a citar os sinais (associação, não causa). Incluir repositórios de traces no timer fica para uma mudança de infraestrutura | Fatia 1; período de observação acordado (INC-02) |
| 3 — análise/revisão como categoria | crítica | Separar `sem_escrita` em leitura/análise e conversa usando só nomes de ferramenta (Read/Grep/Glob, `gh pr view`), sem ler conteúdo | Fatia 1 mostrar que `sem_escrita` é grande o bastante para importar |
| 4 — cliente Gemini (entra nesta versão, decisão de 12/12/2026) | crítica | Adaptador de coleta (`monitor-tokens`) e de execução de evals (`executar-evals.py --cliente gemini`), com dado ausente ≠ zero | INC-05; decisão de credencial e custo; rodada do Neo |
| 5 — trace com cliente, modelo e tokens | crítica | Hooks preenchem `cliente`, `modelo`, `esforco`, `tokens_in/out` do trace (hoje nulos); analisador soma tokens por etapa e por tipo de trabalho; retenção de 90 dias (decisões 4 e 5) | Pendências N4 e N5 do INC-01 (#186); rodada do Neo |

Fatias 3 a 5 tocam hooks ou adaptadores de CLI e são críticas. Ficam para o PC, com revisão do Neo.

## 3. Definições operacionais (propostas, a confirmar pelo dono)

Todas usam só metadados. Nenhuma lê prompt, resposta, conteúdo de arquivo ou transcrição.

- **Execução de gate:** um evento `gate` do trace. `pendente` conta como execução sem resultado.
- **Aprovação de primeira (por etapa e gate):** fração das tarefas cuja primeira execução daquele gate terminou `ok`. Denominador: tarefas com ao menos uma execução não pendente.
- **Retrabalho (por etapa):** reprovações de gate na etapa. "Tarefas com retrabalho" conta tarefas com ao menos uma reprovação.
- **Escalada:** evento `decidir` (o dono resolveu um `needs_decision`).
- **Duração da etapa:** do evento que entra na etapa (`iniciar` ou o `avancar` da anterior) ao que sai (`avancar` da própria etapa ou `concluir` em `integrar`). Etapa em aberto não entra.
- **Destino dos tokens:** categorias do `por_atividade`, sem rateio. Entrada e cache são contexto, não custo da atividade; a saída é o melhor indicador de geração (ressalva já documentada no `monitor-tokens`).
- **Amostra mínima:** nenhum sinal de diagnóstico sai com menos de 5 amostras no denominador (`--amostra-minima`, padrão 5). Abaixo disso o relatório mostra os números e marca "amostra insuficiente".
- **Sinais (limiares aceitos pelo dono em 12/12/2026):** aprovação de primeira abaixo de 50% numa etapa; etapa com a maior mediana de duração; escaladas ao dono; skill com menos de 50% das rodadas aprovadas nos evals; mais de 20% das respostas com atividade `n/d` (coleta incompleta). Os limiares ficam em constantes nomeadas e só mudam com baseline.
- **Observação antes de consolidar skills (INC-02):** 4 semanas de dados (decisão do dono de 12/12/2026).

## 4. Fronteiras e segurança

- **Entradas:** arquivos locais, lidos com os leitores existentes (`registrar-trace.ler`, `validar-evals.ler_dataset`) e com teto de tamanho. Pasta de traces sem symlink (`registrar-trace.pasta_traces`). Arquivo inválido é contado e pulado, e não derruba o relatório.
- **Saída:** só agregados e identificadores que passam por regex fechada (etapa, papel, skill, gate, cliente, modelo, commit). Valor fora da regex vira `invalido`. Nada de caminho absoluto, `task_id` individual ou texto livre no relatório.
- **Sem rede, sem modelo, sem escrita:** o script só imprime na saída padrão.
- **`guarda-gate`:** o argumento é a raiz do repositório (`--traces-repo RAIZ`), como no `monitor-tokens`, para não citar `.puck` no comando.
- **Não é gate:** o analisador não substitui `verificar-evidencia-evals.py` (que confere a evidência contra o dataset e o commit). Ele não aprova nem reprova versão.

## 5. Aceite da fatia 1

- Testes offline (`python3 -B -m unittest agents.scripts.tests.test_analisar_fluxo -v`) com traces gravados pelo próprio `registrar-trace`, evidências sintéticas e um JSON de `monitor-tokens` sintético.
- Provas: métricas por etapa (aprovação de primeira, retrabalho, duração, escaladas); skills e papéis cruzando as três fontes; comparação de evals só entre evidências nas mesmas condições; dado ausente aparece como `null`/`n/d`, nunca como zero; trace e evidência inválidos são pulados e contados; identificador fora da regex vira `invalido`; sinais respeitam a amostra mínima; os três formatos de saída; nenhum `task_id` nem caminho no relatório.
- Limite declarado: dados sintéticos. O valor real depende de traces e evidências acumulados nos projetos.

## 6. Decisões do dono (12/12/2026)

1. Limiares da seção 3 aceitos como estão.
2. 4 semanas de observação antes de o Spock sugerir consolidar skills.
3. Gemini entra na v1.14.0 (fatia 4), com rodada do Neo e decisão de credencial e custo no refinamento da fatia.
4. **Campos do trace (fatia 5):** modelo, tokens, fluxo de trabalho, nível de esforço, tempo, assertividade, retrabalho com a etapa em que ocorreu e em que etapa os tokens foram gastos (planejamento, implementação, testes, documentação e outras). O trace guarda só fatos; o resto o analisador calcula:
   - **gravado pelos hooks em cada evento:** `cliente`, `modelo`, `esforco`, `tokens_in` e `tokens_out` (os campos já existem no esquema e hoje ficam nulos); `fluxo` e `etapa` já são gravados;
   - **calculado a partir dos eventos:** tempo por etapa (diferença de `ts`, já no analisador), assertividade (aprovação de primeira por gate, já no analisador), retrabalho e etapa (reprovações e escaladas por etapa, já no analisador) e tokens por etapa e por tipo de trabalho (soma de `tokens_in`/`tokens_out` por `etapa`, mapeada em planejamento, implementação, testes, revisão e documentação, cruzada com o `por_atividade` do `monitor-tokens`).
5. **Retenção dos traces:** 3 meses. Um comando do fluxo apaga os traces de tarefas concluídas há mais de 90 dias, pelo descritor da pasta (N5); só a sessão principal ou o dono o executam, e o `guarda-gate` segue negando escrita direta na pasta. Tarefa em aberto não é apagada.
