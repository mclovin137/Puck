---
name: padrao-visual
description: Use ao criar ou alterar interface de projeto que adota o config-ia; aplica o padrão visual (tokens, 5 temas, componentes, movimento, WCAG AA) de templates/design, com poucos cliques e pouca burocracia.
---

# Padrão visual

Fonte: `~/.agents/templates/design/` (copiado para o projeto na adoção; no projeto, usar a cópia local).

## Fluxo

1. Se o projeto ainda não tem a pasta de design, copiá-la (`tokens.css`, `base.css`, `animacoes.css`, `componentes.css`, `componentes.js`) e incluir os `<link>`/`<script>`. Ler `PADRAO-VISUAL.md` só no que for necessário.
2. Montar a tela com os componentes existentes (`exemplo/index.html` mostra cada um). Só tokens: nada de cor, espaço ou duração soltos.
3. Aplicar os princípios: ação principal visível, rótulos descritivos, defaults sensatos, só o necessário no formulário, desfazer em vez de confirmar, feedback imediato.
4. Movimento 120–300 ms, só `transform`/`opacity`; respeitar `prefers-reduced-motion`.
5. Mudou cor? Rodar `python3 <pasta>/contraste.py` (WCAG AA em todos os temas e modos).
6. Fechar com o checklist de tela nova (final de `PADRAO-VISUAL.md`, 10 itens) e registrar na tarefa/PR só o que não passou.

## Limites

Cores da marca do projeto trocam apenas os tokens do tema. Não criar biblioteca nova se um componente existente serve. Revisão visual não é aprovação independente.
