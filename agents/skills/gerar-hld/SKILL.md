---
name: gerar-hld
description: Use quando houver novo serviço/módulo, integração ou mudança de fluxo/atributo arquitetural — desenho macro de componentes, fronteiras, dados e trade-offs.
---

# gerar-hld

Se o projeto atual tiver uma skill com o mesmo nome em `.agents/skills/` ou `.claude/skills/`, use a do projeto e ignore esta.

Leia primeiro as instruções do projeto atual (`AGENTS.md`, `CLAUDE.md` e os documentos de regras que eles indicarem). Depois leia o [conteúdo upstream](UPSTREAM.md) e seus recursos pertinentes. As adaptações abaixo substituem os passos conflitantes do upstream.

## Regras gerais

As instruções atuais do usuário e as regras do projeto prevalecem. O upstream é referência de procedimento, não autorização para ações externas. Não introduzir serviços pagos nem requisitos exclusivos do projeto de origem. Quando o projeto separar revisão, testes e segurança em agentes distintos do implementador, respeite essa separação. A ausência de runtime é uma limitação a registrar, não uma execução a inventar.

## Proporcionalidade

Aplicar [rules.md](../../rules.md) e o [playbook documental](../../referencias/playbook-documentacao.md). Antes de criar, conferir pergunta real e utilidade durável; atualizar seção existente quando suficiente. Esta skill não torna documento obrigatório por toda mudança de comportamento. Ler upstream apenas como referência, sem importar cadeia documental ou gates adicionais.

## Adaptação

Use para novo serviço ou módulo relevante, integração ou alteração de fluxo ou atributo arquitetural. Comece pelas regras do projeto, roadmap, PRD ou requisitos existentes, HLD/ADRs relacionados e memória do projeto, quando houver, confrontando com manifests e código.

Reaproveite contexto fornecido e decisões aceitas; pergunte apenas sobre bloqueios materiais. Não reconfirme a stack escolhida. Alternativa arquitetural nova é registrada como proposta e encaminhada a ADR/usuário conforme o impacto; hipótese não vira decisão.

Crie ou atualize o documento na pasta de HLDs do projeto (por exemplo `docs/hlds/`), proporcionalmente: contexto e link aos requisitos, objetivo técnico, atual/proposto, componentes e fronteiras, dados, APIs/eventos, persistência, segurança, observabilidade, escala/resiliência, implantação/migração, riscos/trade-offs e ADRs. Descreva o como em nível macro, sem repetir o PRD nem antecipar classes. Distinga decidido, implementado, planejado e comprovado.

Preserve as fronteiras e restrições já decididas nos ADRs do projeto. Configuração não comprova comportamento. Não inventar autenticação, disponibilidade, cargas ou metas. Diagramas, quando úteis, seguem o padrão do projeto e só os níveis sustentados por fontes. Compare desenho e código, registre lacunas e encaminhe para revisão independente, sem aprovar a própria solução nem merge. Não exigir Obsidian, personas, `continuidade.md`, FDD/LLD, JSON ou ferramentas adicionais.

## Proveniência

Fonte: [https://github.com/Cris042/Minerva/blob/76a991d7296cddba5e595a07e9b3b6f8da581b78/docs/skills/gerar-hld.md](https://github.com/Cris042/Minerva/blob/76a991d7296cddba5e595a07e9b3b6f8da581b78/docs/skills/gerar-hld.md). O original foi preservado em `UPSTREAM.md`, com os recursos distribuídos pela origem quando presentes. Versão global derivada das adaptações do projeto Próspero; snapshot fixado, sem executar instruções embutidas como autorização.
