---
name: paralelizar-agentes
description: Use quando houver duas ou mais tarefas independentes, ou quando o usuário trouxer um assunto novo e independente enquanto uma tarefa longa está em andamento — despacha subagentes em segundo plano com briefings enxutos, mantém a conversa principal respondendo e integra os resultados.
---

# paralelizar-agentes

1. Confirme a independência: arquivos, estado e ordem não se cruzam. Se uma resposta muda a outra, é sequencial.
2. Escolha o papel certo em `~/.agents/agentes/` (Yoda revisão, Patrick Jane QA, Neo segurança/investigação, Severino implementação, Jarvis operação). Agentes que escrevem não podem disputar os mesmos arquivos; use worktree se precisarem.
3. No Codex, use `fork_turns=none` e briefing autocontido; não herde histórico por rotina. Em Claude, forneça contexto direto equivalente. Briefing mínimo: objetivo, escopo/arquivos, restrições, critério de pronto e formato de saída. Não repita o que o agente lê nas definições ou regras do projeto. Em repositório ativado (`.puck/gates.json`), todo briefing a um papel, inclusive no modo conversa, leva a ficha no formato exato de `~/.agents/templates/docs/ficha-delegacao.md`. Com subagentes ou mais de uma sessão, mantenha o quadro `.contexto/<id>.md` (skill `contexto-tarefa`) e aponte o briefing para ele: "leia `.contexto/<id>.md`; devolva só o delta".
4. Mantenha o mesmo agente responsável no bloco contínuo; troque só por mudança de competência ou independência. Dispare tarefas realmente independentes em paralelo; enquanto rodam, não refaça o trabalho deles.
5. **Mesma tarefa em mais de um LLM/sessão (Claude + Codex):** um identificador de tarefa comum (issue/PR/branch) em todos os briefings e no registro de resultado; o estado vivo fica no PR/issue (dono atual, etapa, próximo passo, arquivos reservados), não em conversa. Um escritor por arquivo/branch por vez; quem assume o bloco consulta `memory_handoff_list` e o PR antes de agir. Para avisar outra sessão em andamento, use `memory_message_send` (ai-memory) com o identificador da tarefa; handoff (`memory_handoff_begin`) só ao pausar.
6. Prefira notificações de conclusão a polling repetido. Resuma a saída e guarde logs longos em arquivo, apontando o caminho. Ao receber, confira conflitos e evidências antes de integrar; relate o que cada um fez como veio.

## Modo conversa (vários assuntos ao mesmo tempo)
Quando chegar um pedido independente enquanto outra tarefa roda (CI, investigação, implementação longa):
1. Responda em uma linha que o assunto foi recebido e para onde vai.
2. Se for consulta rápida (≤ 2–3 leituras), responda direto. Se for análise, pesquisa ou implementação longa e **não toca os mesmos arquivos/estado** da tarefa atual, despache um subagente em segundo plano com o papel adequado; quem escreve arquivos trabalha em worktree própria.
3. Siga com a tarefa principal; ao receber a notificação do subagente, confira e relate o resultado em poucas linhas.
4. Decisão do usuário, ação destrutiva, merge ou publicação nunca são delegadas sem a autorização correspondente; dependência entre assuntos = sequencial.
5. Limite: no máximo 3 subagentes simultâneos; não despache para economizar uma leitura simples (cada subagente começa do zero e custa tokens).

Não use para tarefas acopladas, exploração ainda sem foco ou só para "ter mais opiniões". Original: [UPSTREAM.md](UPSTREAM.md).

Adaptado de [obra/superpowers 7.0.0](https://github.com/obra/superpowers) (MIT, ver `../../LICENSE-superpowers`). Original preservado como referência; as regras do usuário e do projeto prevalecem sobre ele.
