# Governança de agentes de IA

A política canônica está em [agents/rules.md](../agents/rules.md). O [AGENTS.md](../agents/AGENTS.md) aponta para ela; este documento e o SVG servem à navegação.

![Mapa da governança](../assets/governanca-agentes.svg)

## Classificação e execução

O Oráculo recebe a demanda, classifica o risco e pode implementar. O script calcula pisos por caminhos; prevalece o maior rigor. Especialistas entram por gatilho. O autor nunca apresenta sua verificação como revisão independente.

| Papel | Uso |
| --- | --- |
| Oráculo | Contexto, classificação, execução ou delegação |
| Severino | Código, testes e documentação afetada |
| Yoda | Arquitetura, contratos e governança material |
| Patrick Jane | Estratégia e suficiência dos testes |
| Neo | Diagnóstico e segurança contextual |
| Jarvis | Operação, recuperação e liberação |
| Produto | Problema, valor, recorte e aceite |
| Designer | UX/UI, Figma, estados e acessibilidade |
| C4 | Diagramas necessários e fundamentados |

| Nível | Validação |
| --- | --- |
| Leve | Prova pertinente, sem agentes obrigatórios |
| Normal | Testes afetados e uma revisão independente |
| Crítica | Invariantes/provas integradas pertinentes, revisão e QA independentes; segurança/operação por gatilho |

## Documentação e rotina

Criar documento somente para pergunta real e utilidade durável; consultar [playbook](../agents/referencias/playbook-documentacao.md). Tarefa/PR guarda execução, Git guarda histórico e memória guarda continuidade útil.

Ajuste, incidente e lançamento são rotinas distintas do risco. Lançamento valida o candidato integrado, compatibilidade e recuperação pertinentes e exige autorização para publicar.

Segredos, integridade, independência da revisão e evidência verdadeira permanecem obrigatórios. Merge, release, custo novo e ações destrutivas respeitam autorização explícita.

Para projetos com regras antigas, seguir o [guia de migração](migracao-rules.md); instalação global não modifica regras nem CI locais. Atualizar este mapa/SVG quando mudar a política ou o conjunto de papéis.
