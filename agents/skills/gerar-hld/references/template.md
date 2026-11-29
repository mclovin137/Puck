# Molde de HLD

Omita seção que não couber e justifique em uma linha. Distinga decidido, implementado, planejado e comprovado. Decisão estrutural não aprovada é pendência para ADR.

```markdown
# HLD: <sistema ou módulo>
Versão: <v> | Data: <AAAA-MM-DD> | Responsável: <nome>

## Objetivo técnico (problema que resolve; dependências com outros sistemas; link aos requisitos/PRD)
## Arquitetura geral (topologia, camadas, ambiente de implantação, tecnologias e padrões já decididos)
### Contexto C4 — nível 1 (sistema e atores)
### Contexto C4 — nível 2 (contêineres e responsabilidades)
## Componentes e responsabilidades
| Componente | Responsabilidades | Dependências |
## Fluxos de requisição e de dados (ponta a ponta: validações, transformações, eventos, persistência)
## Modelo de dados em alto nível (entidades, relações, fonte de verdade, retenção)
## Interfaces públicas
| Nome | Tipo | Protocolo | Exposição | Limites/SLAs |
## Escalabilidade e disponibilidade (estratégia, técnicas, meta mensurável)
## Segurança (autenticação, autorização, proteção de dados, segredos e metas aplicáveis)
## Observabilidade (logs, métricas, tracing, painéis, alertas e metas aplicáveis)
## Riscos arquiteturais (probabilidade, impacto, mitigações, contingência)
## Restrições verificáveis
| ID | Regra | Como verificar |
|---|---|---|
| RA-001 | <restrição verificável> | <comando, teste ou inspeção observável> |
## ADRs e próximos passos (ADRs aprovados; decisões pendentes com critério; passos técnicos)
```

## Checagens antes de entregar
- Objetivo técnico, sem repetir a narrativa de negócio do PRD.
- Arquitetura suporta os requisitos não funcionais declarados; custo financeiro novo é zero ou foi aprovado.
- Componentes, dependências, fluxos e fonte de verdade explícitos; interfaces com protocolo, exposição e limites.
- Segurança e observabilidade mensuráveis; cada risco com probabilidade, impacto, mitigação e contingência.
- Stack, hospedagem, CI, banco e sistema base não presumidos; desconhecido fica `LACUNA`/`TBD`.
