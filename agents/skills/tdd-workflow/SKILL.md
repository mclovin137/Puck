---
name: tdd-workflow
description: Use ao implementar funcionalidade, corrigir bug ou refatorar código — ciclos RED, GREEN e REFACTOR com teste que falha pelo motivo certo antes do código, sem meta de cobertura fixa.
---

# tdd-workflow

Se o projeto tiver skill própria com o mesmo nome, use a do projeto.

1. **RED:** escreva o menor teste que descreve o comportamento e rode-o; ele precisa falhar **pelo motivo esperado** (não por erro de compilação ou setup). Registre a saída.
2. **GREEN:** a implementação mínima que faz o teste passar; rode o teste e o conjunto afetado.
3. **REFACTOR:** melhore nomes e estrutura sem mudar comportamento, com os testes verdes; respeite `padroes-backend`.
4. Repita por comportamento. Bug começa por teste que o reproduz.

- Cobertura é avaliada por fluxo e regra de negócio (sucesso, validação, autorização, erro, borda, concorrência), não por percentual.
- Testes idempotentes e isolados: criam e limpam os próprios dados, esperam condição observável, sem `sleep` fixo.
- Quando o projeto atribuir QA exclusivo (Patrick Jane), o QA escreve o RED e o implementador faz o GREEN.
- Não declare RED/GREEN que não executou; teste escrito depois do código não é apresentado como RED.

Original: [UPSTREAM.md](UPSTREAM.md).
