---
name: refinar-tarefa
description: Use só em mudança crítica, com três ou mais passos dependentes ou com ambiguidade material; classificar risco e fechar aceite/testes por bloco, sem refinamento obrigatório para ajuste leve.
---

# Refinar tarefa

Aplicar [rules.md](../../rules.md), sobretudo classificação, especialistas e documentação. Skill local explícita prevalece.

1. Ler regras, tarefa, código e contratos pertinentes; consultar memória para trabalho não trivial. Não ler PRD/HLD/roadmap inteiro por rotina.
2. Registrar nível e motivo; confrontar com pisos do classificador. Pedido leve e definido segue direto à implementação/verificação.
3. Fechar resultado observável, limites e provas. Normal pode usar brief curto na tarefa/PR; crítica explicita invariantes e recuperação aplicáveis.
3b. **Teste de prontidão** (normal com mais de um arquivo, ou crítica): releia o aceite como quem vai codar sem contexto. Sei exatamente quais arquivos mudar, quais estruturas e contratos criar, quais testes provam e como migrar ou reverter? Toda decisão de desenho que sobraria ao implementador vira decisão registrada (ou pergunta ao usuário) antes de implementar. Em crítica, um Severino novo, só leitura e sem o histórico da conversa, aplica o teste ao brief e devolve só as lacunas.
4. Consultar somente especialistas com gatilho. Não exigir trio, ausência de gatilho registrada, parecer formal ou consenso para toda tarefa.
5. Resolver lacunas bloqueantes; decisão nova de negócio/arquitetura material vai ao usuário conforme autorização. Não repetir pergunta respondida.
6. Refinar uma vez por bloco; complementar só com mudança material. Registrar decisões e próxima ação na tarefa/PR. Plano separado e documento novo só por necessidade.

