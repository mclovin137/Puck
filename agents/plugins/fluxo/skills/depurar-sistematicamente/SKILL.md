---
name: depurar-sistematicamente
description: Use diante de qualquer bug, teste falhando, falha intermitente de CI ou comportamento inesperado, antes de propor correção — encontra a causa raiz por evidência.
---

# depurar-sistematicamente

**Sem causa raiz, sem correção.** Corrigir sintoma é falha.

1. **Investigar:** leia o erro inteiro, reproduza de forma confiável, veja o que mudou (`git diff`/log) e colete evidência em cada fronteira do fluxo. Em falha de CI, comece por `diagnosticar-ci`.
2. **Comparar padrões:** ache um caso parecido que funciona e liste as diferenças.
3. **Hipótese única e teste mínimo:** formule uma hipótese, mude uma variável por vez, confirme ou descarte. Separe fato, inferência e hipótese.
4. **Corrigir:** escreva primeiro o teste que reproduz a falha (`tdd-workflow`), aplique uma única correção na causa e verifique.
5. Três tentativas fracassadas no mesmo caminho = pare e questione a arquitetura ou a hipótese (`loop-engineering`); não empilhe remendos.

Sinais de alerta: "vou só tentar…", várias mudanças juntas, correção sem reprodução, "repetiu verde, então resolveu". Problemas de rede/processo distribuído podem ir para o agente Neo.

Técnicas de apoio: [root-cause-tracing.md](root-cause-tracing.md), [defense-in-depth.md](defense-in-depth.md), [condition-based-waiting.md](condition-based-waiting.md), [find-polluter.sh](find-polluter.sh). Original: [UPSTREAM.md](UPSTREAM.md).

Adaptado de [obra/superpowers 7.0.0](https://github.com/obra/superpowers) (MIT, ver `../../LICENSE-superpowers`). Original preservado como referência; as regras do usuário e do projeto prevalecem sobre ele.
