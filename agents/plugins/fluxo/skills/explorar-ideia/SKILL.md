---
name: explorar-ideia
description: Use quando intenção, alternativas ou aceite ainda tiverem ambiguidade material; esclarecer decisões que mudam a solução, sem brainstorming para pedido claro e local.
---

# Explorar ideia

Aplicar a política global em `~/.agents/rules.md` e regras locais explícitas.

1. Ler contexto pertinente e decisões existentes; não perguntar o que os arquivos já respondem.
2. Perguntar somente sobre lacunas materiais; agrupar perguntas relacionadas quando reduzir idas e voltas.
3. Comparar alternativas quando houver escolha real. Recomendar a menor solução correta, sem fabricar três opções.
4. Validar decisões novas de negócio/arquitetura material com o usuário; não pedir aceite separado de cada seção nem reconfirmar autorização vigente.
5. Ideia ampla: perguntas abertas em texto simples, resumo da hipótese em 2–3 frases e gate de prontidão com uma única pergunta antes de acionar lentes em subagentes; proposta extensa vai para arquivo, não para o chat (`rules.md#interação-artefato-e-revisão`).
6. Registrar o suficiente na tarefa/PR. Criar PRD/HLD/ADR somente pelos gatilhos documentais; planejar se houver sequência relevante.

**Modo colaborativo (referência):** quando o refinamento exigir várias rodadas com o dono, use a mesma sequência acima como conversa de refinamento (perguntas agrupadas, resumo da hipótese, gate único). O papel Macintyre foi cancelado; nenhum agente novo. A fusão com `refinar-tarefa`/`grilling` é da v1.4.0.

Pode avançar trabalho independente enquanto uma decisão bloqueante estiver pendente. Não presumir resposta nem implementar o que depende dela. Pedido claro e de baixo risco dispensa esta skill.

Origem: [obra/superpowers 7.0.0](https://github.com/obra/superpowers), MIT ([licença](../../LICENSE-superpowers)). [Upstream](UPSTREAM.md) e [apoio visual](visual-companion.md) são referências opcionais.

