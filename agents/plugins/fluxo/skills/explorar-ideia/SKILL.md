---
name: explorar-ideia
description: Use antes de construir algo novo ou mudar comportamento quando a solução ainda não está definida — explora intenção, requisitos e alternativas com o usuário e fecha um desenho aprovado antes de qualquer código.
---

# explorar-ideia

1. Leia o contexto real: regras do projeto, roadmap, documentos e código pertinentes, e consulte a memória do projeto (`ai-memory-retrieval`). Não pergunte o que os arquivos já respondem.
2. Pergunte **uma coisa por vez**, preferindo múltipla escolha, só sobre lacunas que mudam a solução (propósito, restrições, critério de sucesso).
3. Proponha 2–3 abordagens com trade-offs e recomende uma. Aplique anti-overengineering: a menor solução correta.
4. Apresente o desenho em seções curtas e valide cada uma. Decisão estrutural vira ADR (`gerar-adr`); requisito de produto vai para `gerar-prd`; desenho macro para `gerar-hld`.
5. Com o desenho aprovado, siga para `planejar-implementacao` ou, em tarefa de roadmap, para `refinar-tarefa`.

Não escreva código, não crie arquivos de implementação e não presuma aprovação antes do aceite explícito. Em tarefa trivial e bem definida, pule esta skill.

Detalhes opcionais do original: [UPSTREAM.md](UPSTREAM.md) e [visual-companion.md](visual-companion.md).

Adaptado de [obra/superpowers 7.0.0](https://github.com/obra/superpowers) (MIT, ver `../../LICENSE-superpowers`). Original preservado como referência; as regras do usuário e do projeto prevalecem sobre ele.
