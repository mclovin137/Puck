---
name: escrever-skills
description: Use ao criar, editar ou revisar skills do catálogo pessoal ou do projeto — mantém poucas skills úteis, enxutas e testadas.
---

# escrever-skills

- **Local:** skills globais em `~/.agents/skills/<nome>/` (Claude via link em `~/.claude/skills`); do plugin em `~/.agents/plugins/fluxo/skills/`; do projeto em `.agents/skills/`. Uma única cópia por skill.
- **Antes de criar:** verifique se uma skill existente cobre o caso; prefira ampliar a duplicar. O objetivo é catálogo pequeno.
- **Formato:** frontmatter `name` e `description` (quando usar, em pt-BR, específico o bastante para disparar certo). Corpo curto com o procedimento; detalhes em arquivos de apoio carregados só quando necessários.
- **Teste:** rode um cenário real sem a skill e com ela; confirme que muda o comportamento. Ajuste a descrição se ela não disparar quando deveria.
- **Proveniência:** conteúdo de terceiros fica preservado como `UPSTREAM.md` com link e commit; não baixar branch mutável no meio de uma tarefa.

Guia completo do original: [UPSTREAM.md](UPSTREAM.md), [anthropic-best-practices.md](anthropic-best-practices.md), [testing-skills-with-subagents.md](testing-skills-with-subagents.md).

Adaptado de [obra/superpowers 7.0.0](https://github.com/obra/superpowers) (MIT, ver `../../LICENSE-superpowers`). Original preservado como referência; as regras do usuário e do projeto prevalecem sobre ele.
