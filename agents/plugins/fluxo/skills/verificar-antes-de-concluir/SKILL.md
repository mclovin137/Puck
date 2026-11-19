---
name: verificar-antes-de-concluir
description: Use antes de afirmar conclusão, correção ou sucesso de testes; conferir evidências pertinentes, atuais no escopo e sem extrapolar resultado.
---

# Evidência antes da afirmação

Aplicar a política global em `~/.agents/rules.md` e regras locais explícitas.

1. Identificar qual verificação prova a afirmação e executá-la quando faltar evidência válida; testes via `testar-afetados.py`/`testar-resumido.py` (resumo no contexto, log em arquivo).
2. Ler saída e código de saída. Evidência existente pode ser reutilizada se código, entradas e dependências relevantes não mudaram; registrar origem e limite quando necessário.
3. Afirmar somente o que foi comprovado. Falha, cancelamento, pendência e escopo não verificado ficam explícitos.

Não repetir suíte completa por mudança documental ou para trocar o executor. Não tratar fixture como sistema real, scanner falho como ausência de vulnerabilidade, classificador como teste ou autoinspeção como revisão independente.

Origem: [obra/superpowers 7.0.0](https://github.com/obra/superpowers), MIT ([licença](../../LICENSE-superpowers)); [upstream](UPSTREAM.md) preservado como referência.

