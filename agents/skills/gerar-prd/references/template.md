# Molde de PRD

Omita seção que não couber e justifique em uma linha. `Arquitetura` e `Decisões` só registram contexto existente, restrições, hipóteses rotuladas, `TBD` ou referência a HLD/ADR; o PRD nunca decide tecnologia.

```markdown
# PRD: <produto> <feature>
Versão: <v> | Data de emissão: <AAAA-MM-DD> | Responsável: <nome>

## Resumo
## Contexto e problema
- Público-alvo; cenários de uso; onde será implantada (sistema existente ou novo); problemas priorizados (impacto, prioridade)
## Objetivos e métricas
| Objetivo | Métrica | Meta |
## Escopo
- Incluso / Fora de escopo
## Requisitos funcionais
### RF-001 <nome>
<descrição>. Fluxo principal; fluxos alternativos e exceções; erros previstos; prioridade (alta|média|baixa)
## Requisitos não funcionais (os que se aplicam)
Performance; disponibilidade; segurança e autorização; observabilidade; confiabilidade e integridade; compatibilidade; compliance; acessibilidade. Metas mensuráveis ou hipóteses rotuladas.
## Restrições para HLD/ADR (contexto de implantação, integrações obrigatórias, decisões já registradas)
## Dependências (tipo: título; quem entrega o quê e por quê)
## Riscos (probabilidade, impacto, mitigações, contingência)
## Critérios de aceitação (checklist objetivo e verificável)
## Testes e validação (tipos exigidos pelas regras do projeto; estratégia e evidências)
```

## Checagens antes de entregar
- Cada objetivo tem métrica e meta; cada requisito tem nome, descrição, fluxo principal e prioridade.
- Incluso não contradiz fora de escopo; sem arquitetura, stack, hospedagem, CI ou banco escolhidos.
- Dependências específicas; riscos com probabilidade, impacto, mitigação e contingência.
- Critérios verificáveis; sem cronograma ou prazo; data de emissão presente.
- Lacuna de negócio ou de sistema base permanece explícita (`TBD`/`LACUNA`).
