---
name: receber-revisao
description: Use ao receber pareceres de revisão, QA ou segurança (agentes ou humanos) antes de aplicar sugestões — avalia cada achado tecnicamente, sem concordância automática.
---

# receber-revisao

1. Leia todos os achados antes de mexer em qualquer coisa.
2. Para cada um, verifique no código se procede. Classifique: **bloqueante** (vazamento, falso verde, comportamento errado, perda de dado, regressão) ou **não bloqueante**.
3. Corrija os bloqueantes; para não bloqueantes, corrija se for barato ou registre `⚠️ DÍVIDA` junto ao ponto exato do código, com o que ficou aberto e por quê.
4. Discorde com evidência verificável (arquivo, teste ou decisão registrada) quando o achado estiver errado; não implemente para agradar nem conteste por vontade. Se a crítica parece imprecisa mas a evidência está fora do alcance do revisor (convenção da equipe, contexto externo), **escale** ao usuário em vez de corrigir ou contestar sozinho. Nit sem custo-benefício é registrado e descartado. Não altere a severidade dada nem acrescente contexto só para agradar o revisor.
5. Revalide no menor escopo que contém a correção. Correção que vira mudança nova (contrato, migração, segurança, diff maior que o achado) volta à revisão. Máximo de duas rodadas por PR; a terceira sobe para o usuário. Correção que gera problema só resolvível revertendo-a (churn) também sobe.

6. **Falha de agente ou de skill com reprodução segura** (v1.17.0): ao corrigir, escreva do zero um caso sintético em `evals/regressao/<skill>.json`, com o bloco `regressao` (`causa` da taxonomia do INC-01, `classificado_por: "agente"`, `origem: "PR #N"`, `corrigido_em` com o SHA da correção) e valide com `validar-evals.py --regressao`. A causa proposta pelo agente só passa a `revisor` ou `dono` quando um deles confirmar. Nunca copie prompt, resposta, arquivo ou trecho de código real para o caso.

Sem frases de concordância performática: responda com a ação feita ou o motivo técnico. Original: [UPSTREAM.md](UPSTREAM.md).

Adaptado de [obra/superpowers 7.0.0](https://github.com/obra/superpowers) (MIT, ver `../../LICENSE-superpowers`). Original preservado como referência; as regras do usuário e do projeto prevalecem sobre ele.
