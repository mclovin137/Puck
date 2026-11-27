---
name: explorar-ideia
description: Use quando intenção, alternativas ou aceite ainda tiverem ambiguidade material, ou quando o usuário pedir para estressar um plano, decisão ou ideia ("grill") — esclarece decisões que mudam a solução; pedido claro e local dispensa.
---

# Explorar ideia

Aplicar a política global em `~/.agents/rules.md` e regras locais explícitas.

1. Ler contexto pertinente e decisões existentes; não perguntar o que os arquivos já respondem.
2. Perguntar somente sobre lacunas materiais; agrupar perguntas relacionadas quando reduzir idas e voltas.
3. Comparar alternativas quando houver escolha real. Recomendar a menor solução correta, sem fabricar três opções.
4. Validar decisões novas de negócio/arquitetura material com o usuário; não pedir aceite separado de cada seção nem reconfirmar autorização vigente.
5. Ideia ampla: perguntas abertas em texto simples, resumo da hipótese em 2–3 frases e gate de prontidão com uma única pergunta antes de acionar lentes em subagentes (em repositório ativado, com a ficha de `~/.agents/templates/docs/ficha-delegacao.md`); proposta extensa vai para arquivo, não para o chat (`rules.md#interação-artefato-e-revisão`).
6. Registrar o suficiente na tarefa/PR. Criar PRD/HLD/ADR somente pelos gatilhos documentais; planejar se houver sequência relevante.

**Modo colaborativo:** quando o refinamento exigir várias rodadas com o dono, use a mesma sequência acima como conversa de refinamento (perguntas agrupadas, resumo da hipótese, gate único). Nenhum agente novo.

**Modo estressar decisão** (pedido de testar a fundo um plano, decisão ou ideia): mapear como árvore de decisões, em que cada decisão gera as que dependem dela.

- A **fronteira** são as decisões cujos pré-requisitos já estão resolvidos. Perguntar toda a fronteira numa rodada, com perguntas numeradas, cada uma com resposta recomendada redigida para que "sim" a aceite; esperar as respostas antes da rodada seguinte.
- Pergunta que depende de outra ainda aberta fica para rodada posterior.
- Fatos do ambiente (arquivos, ferramentas) são trabalho do agente, nunca do usuário: buscar sozinho ou por subagente de contexto limpo, sem bloquear a fronteira restante. Decisões são do usuário.
- Termina com a fronteira vazia: nenhum ramo ficou presumido. Não agir antes de o usuário confirmar o entendimento comum.

Pode avançar trabalho independente enquanto uma decisão bloqueante estiver pendente. Não presumir resposta nem implementar o que depende dela. Pedido claro e de baixo risco dispensa esta skill.

Origem: [obra/superpowers 7.0.0](https://github.com/obra/superpowers), MIT ([licença](../../LICENSE-superpowers)); modo estressar decisão adaptado de [mattpocock/skills](https://github.com/mattpocock/skills), commit `4ae2317`, MIT. [Upstream](UPSTREAM.md) é referência opcional.

