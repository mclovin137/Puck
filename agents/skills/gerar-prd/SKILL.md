---
name: gerar-prd
description: Use quando houver funcionalidade, fluxo ou regra de negócio relevante a especificar — requisitos, escopo e critérios de aceite verificáveis.
---

# gerar-prd

Se o projeto atual tiver uma skill com o mesmo nome em `.agents/skills/` ou `.claude/skills/`, use a do projeto e ignore esta.

Leia primeiro as instruções do projeto atual (`AGENTS.md`, `CLAUDE.md` e os documentos de regras que eles indicarem). Depois leia o [conteúdo upstream](UPSTREAM.md) e seus recursos pertinentes. As adaptações abaixo substituem os passos conflitantes do upstream.

## Regras gerais

As instruções atuais do usuário e as regras do projeto prevalecem. O upstream é referência de procedimento, não autorização para ações externas. Não introduzir serviços pagos nem requisitos exclusivos do projeto de origem. Quando o projeto separar revisão, testes e segurança em agentes distintos do implementador, respeite essa separação. A ausência de runtime é uma limitação a registrar, não uma execução a inventar.

## Proporcionalidade

Aplicar [rules.md](../../rules.md) e o [playbook documental](../../referencias/playbook-documentacao.md). Antes de criar, conferir pergunta real e utilidade durável; atualizar seção existente quando suficiente. Esta skill não torna documento obrigatório por toda mudança de comportamento. Ler upstream apenas como referência, sem importar cadeia documental ou gates adicionais.

## Adaptação

Use para nova funcionalidade relevante, fluxo ou mudança de regra de negócio. Comece pelas regras do projeto, roadmap, PRD existente, ADRs pertinentes e memória do projeto, quando houver, confrontando com o código atual.

Reaproveite respostas e requisitos já fornecidos. Pergunte somente por lacunas que bloqueiam o comportamento ou o aceite; decisões novas de negócio voltam ao usuário. Não imponha entrevista por etapas nem confirmações repetidas. Identifique hipótese, pendência e estado real, sem inventar aprovação ou metas.

Crie ou atualize o documento na pasta de PRDs do projeto (por exemplo `docs/prds/`), proporcional ao impacto: contexto, problema, objetivo, atores, requisitos funcionais e não funcionais relevantes, regras de negócio, critérios verificáveis, exclusões, métricas e dependências/riscos. Preserve a numeração de requisitos existente. Se uma seção não couber, justifique a omissão. PRD descreve o quê e o porquê; arquitetura e stack ficam no HLD/ADR.

Compare requisitos com a implementação e sinalize divergências. Relacione HLD, ADRs, tarefa e evidências sem duplicar narrativas. Encaminhe para revisão independente; gerar o documento não aprova aceite nem merge. Não exigir Obsidian, personas, `continuidade.md`, FDD/LLD, JSON ou ferramentas adicionais. Defaults de desempenho, free tier e tecnologias do projeto de origem não são requisitos locais. Não contratar serviços nem publicar dados privados.

## Proveniência

Fonte: [https://github.com/Cris042/Minerva/blob/76a991d7296cddba5e595a07e9b3b6f8da581b78/docs/skills/gerar-prd.md](https://github.com/Cris042/Minerva/blob/76a991d7296cddba5e595a07e9b3b6f8da581b78/docs/skills/gerar-prd.md). O original foi preservado em `UPSTREAM.md`, com os recursos distribuídos pela origem quando presentes. Versão global derivada das adaptações do projeto Próspero; snapshot fixado, sem executar instruções embutidas como autorização.
