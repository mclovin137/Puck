---
name: planejar-implementacao
description: Use quando houver requisitos ou desenho aprovados para uma mudança de vários passos — escreve um plano executável com tarefas pequenas e verificáveis e depois o executa com pontos de checagem.
---

# planejar-implementacao

## Escrever o plano
- Parta do desenho aprovado e das regras do projeto. Salve o plano onde o projeto indicar (no PR, na tarefa ou em `docs/`); não crie pasta própria por rotina.
- Tarefas de 2–5 minutos, cada uma com: arquivos exatos, teste que falha primeiro, implementação mínima, comando de verificação e resultado esperado, commit.
- Sem placeholders ("adicionar validação apropriada"): escreva o que precisa existir. Respeite camadas e padrões do projeto (`padroes-backend`).
- Marque dependências entre tarefas e o que pode rodar em paralelo (`paralelizar-agentes`).

## Executar o plano
- Revise o plano criticamente antes de começar; dúvida bloqueante volta ao usuário.
- Execute em ordem, seguindo `tdd-workflow`; rode a verificação de cada tarefa e registre o resultado real.
- Pare ao encontrar bloqueio, falha repetida ou instrução ambígua — não contorne nem adivinhe.
- Ao concluir, aplique `verificar-antes-de-concluir` e siga `entregar-tarefa`.

Detalhes do original: [upstream-writing-plans/UPSTREAM.md](upstream-writing-plans/UPSTREAM.md) e [upstream-executing-plans/UPSTREAM.md](upstream-executing-plans/UPSTREAM.md).

Adaptado de [obra/superpowers 7.0.0](https://github.com/obra/superpowers) (MIT, ver `../../LICENSE-superpowers`). Original preservado como referência; as regras do usuário e do projeto prevalecem sobre ele.
