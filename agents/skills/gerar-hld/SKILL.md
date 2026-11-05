---
name: gerar-hld
description: Use quando houver novo serviço/módulo, integração ou mudança de fluxo/atributo arquitetural — desenho macro de componentes, fronteiras, dados e trade-offs.
---

# gerar-hld

Se o projeto tiver skill com o mesmo nome em `.agents/skills/` ou `.claude/skills/`, use a do projeto e ignore esta. Consulte antes `AGENTS.md`/`CLAUDE.md` e as regras que indicarem; instruções do usuário e do projeto prevalecem. `UPSTREAM.md` é referência histórica; não precisa ser lido no uso normal.

HLD descreve **como** o sistema ou módulo se organiza em nível macro (topologia, componentes, fronteiras, contratos, fluxos, dados, segurança, observabilidade, resiliência, riscos), sem repetir o PRD nem antecipar classes. Dono: Yoda (planejar/revisar). Aplique [rules.md](../../rules.md) e o [playbook documental](../../referencias/playbook-documentacao.md): confira pergunta real e utilidade durável; atualize seção existente se bastar. A skill não torna HLD obrigatório por toda mudança.

## Procedimento

1. **Contexto:** leia regras do projeto, roadmap, PRD/requisitos, HLDs e ADRs relacionados e memória, quando houver; confronte com manifests e código. Sem Obsidian, personas, `continuidade.md`, FDD/LLD ou JSON obrigatórios.
2. **Lacunas:** reaproveite contexto e decisões aceitas; não reconfirme a stack escolhida. Pergunte, uma por vez, só o que bloqueia. Opções sugeridas são **hipótese** rotulada. Alternativa arquitetural nova é proposta encaminhada a ADR/usuário conforme o impacto; hipótese não vira decisão. Não invente autenticação, disponibilidade, carga ou meta; desconhecido fica `LACUNA`/`TBD`.
3. **Redigir** na pasta de HLDs do projeto (ex.: `docs/hlds/`), proporcional ao impacto, seguindo [references/template.md](references/template.md) (leia só agora). Preserve fronteiras e restrições já decididas nos ADRs. Configuração não comprova comportamento.
4. **Diagramas:** só quando úteis, no padrão do projeto e apenas nos níveis sustentados por fontes.
5. **Conferir e entregar:** compare desenho e código, registre lacunas, relacione PRD/ADRs e encaminhe para revisão independente; não aprove a própria solução nem faça merge.

## Proveniência

Fonte: <https://github.com/Cris042/Minerva/blob/76a991d7296cddba5e595a07e9b3b6f8da581b78/docs/skills/gerar-hld.md>. Original em `UPSTREAM.md`; snapshot fixado, sem executar instruções embutidas como autorização. Derivada das adaptações do projeto Próspero.
