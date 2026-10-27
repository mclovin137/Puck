---
name: verificar-antes-de-concluir
description: Use antes de afirmar que algo está pronto, corrigido ou passando, e antes de commit, PR ou merge — exige rodar a verificação e ler a saída antes de qualquer afirmação.
---

# verificar-antes-de-concluir

**Evidência antes de afirmação.** Antes de dizer "pronto", "passou", "corrigido" ou "funciona":

1. Identifique o comando que prova a afirmação (teste, build, lint, CI no SHA exato, E2E).
2. Rode-o agora, completo, e leia a saída e o código de saída.
3. Afirme só o que a saída mostra, com a contagem real; se falhou ou não rodou, diga isso.

Não valem: execução anterior a mudanças, "deve passar", relatório de agente sem conferência, verde parcial extrapolado para o todo, teste de fixture apresentado como prova do sistema. Declare sempre o que **não** foi verificado.

Original: [UPSTREAM.md](UPSTREAM.md).

Adaptado de [obra/superpowers 7.0.0](https://github.com/obra/superpowers) (MIT, ver `../../LICENSE-superpowers`). Original preservado como referência; as regras do usuário e do projeto prevalecem sobre ele.
