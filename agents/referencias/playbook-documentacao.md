# Playbook: escolher documentação

Referência seletiva, sem criar obrigações adicionais. A política normativa está em [rules.md](../rules.md).

Origem: adaptação de [Cris042/Minerva, playbook-documentacao.md](https://github.com/Cris042/Minerva/blob/76a991d7296cddba5e595a07e9b3b6f8da581b78/docs/playbooks/playbook-documentacao.md), de Cristóvão Augusto. Commit consultado: `76a991d7296cddba5e595a07e9b3b6f8da581b78`. O contrato de agentes, o Obsidian e a cadeia documental do Minerva não são importados como etapas obrigatórias.

## Decidir antes de criar

Criar somente quando existir pergunta real, dono e utilidade depois da entrega. Procurar seção existente antes de abrir arquivo. A tarefa/PR pode bastar para aceite, plano curto, testes e execução.

| Categoria | Artefato e pergunta | Quando cabe |
| --- | --- | --- |
| Produto | PRD: problema, valor, escopo e aceite | Requisito de produto precisar de referência durável; story/épico pode bastar para escopo pequeno |
| Arquitetura | HLD/C4: organização, fronteiras e fluxos | Desenho estrutural necessário; diagrama só quando esclarecer |
| Implementação | FDD/LLD: detalhe de feature ou mecanismo | Complexidade não resolvida por tarefa, contrato e código; sem cadeia automática |
| Discussão | RFC: alternativas ainda abertas | Alinhamento material entre alternativas; não criar após decisão apenas para cumprir rito |
| Decisão | ADR: escolha, motivos e consequências | Decisão material duradoura; registrar proposta como proposta até aceite |
| Referência | Guidelines, skill, playbook | Prática reutilizável; não duplicar regra normativa |
| Segurança | Security Design Doc | Risco exigir desenho próprio além das fontes existentes |
| IA no produto | AI Design Doc, Prompt Spec e avaliação | Capacidade de IA embarcada precisar de entradas/saídas, limites, métricas, regressões e revisão humana |
| Operação | Runbook, incidente, observabilidade, capacidade ou CI/CD | Mudança afetar operação ou exigir procedimento reproduzível |

Programar com ajuda de IA não exige Prompt Spec. Um arquivo de CI não exige um documento paralelo que o transcreva. Plano/caso de teste formal separado cabe por auditoria, contrato externo ou complexidade comprovada; estratégia e evidência continuam necessárias no nível apropriado.

## Atualidade e rastreabilidade

Declarar fontes e responsabilidade brevemente; manter links recíprocos em decisões estruturais. Documento errado/obsoleto deve ser corrigido, substituído ou marcado com seu estado. FRD/TRD e formatos RUP são legado contextual; não criar uma segunda cadeia com os mesmos fatos.

PRD informa o quê/por quê; HLD informa organização; código/manifests/scripts informam detalhes executáveis; ADR preserva decisão; PR guarda execução; Git guarda histórico. Evitar repetir a mesma narrativa em todos.
