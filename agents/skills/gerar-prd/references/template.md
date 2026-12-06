# Molde de PRD

Omita seção que não couber e justifique em uma linha; Resumo, Escopo, Requisitos funcionais, Requisitos não funcionais e Critérios de aceitação são obrigatórias. `Arquitetura` e `Decisões` só registram contexto existente, restrições, hipóteses rotuladas, `TBD` ou referência a HLD/ADR; o PRD nunca decide tecnologia.

```markdown
# PRD: <produto> <feature>
Versão: <v> | Data de emissão: <AAAA-MM-DD> | Responsável: <nome>

## Resumo
## Contexto e problema
- Público-alvo; atores e casos de uso; onde será implantada (sistema existente ou novo); problemas priorizados (impacto, prioridade)
## Objetivos e métricas
| Objetivo | Métrica | Meta |
## Escopo
- Incluso:
- Fora de escopo:
## Requisitos funcionais
### RF-001 <nome>
<descrição>. Fluxo principal; fluxos alternativos e exceções; erros previstos.
- Prioridade:
## Requisitos não funcionais <!-- os que se aplicam; nenhum: troque os itens por "não se aplica: <motivo>" -->
<!-- Performance; disponibilidade; segurança e autorização; observabilidade; confiabilidade e integridade; compatibilidade; compliance; acessibilidade. A meta é mensurável, com número; LACUNA ou TBD reprova. -->
### RNF-001 <nome>
- Meta:
## Restrições para HLD/ADR <!-- contexto de implantação, integrações obrigatórias, decisões já registradas -->
## Dependências <!-- tipo: título; quem entrega o quê e por quê -->
## Riscos <!-- probabilidade, impacto, mitigações, contingência -->
## Critérios de aceitação <!-- checklist objetivo e verificável -->
## Testes e validação <!-- tipos exigidos pelas regras do projeto; estratégia e evidências -->
## Glossário <!-- termos do domínio que precisem de definição -->
```

## Checagens antes de entregar
- `validar-prd.py <caminho relativo à raiz>` (em `agents/scripts` da instalação) sai com 0; o molde sem preencher reprova.
- Cada objetivo tem métrica e meta; cada requisito tem ID único (`RF-001`, `RNF-001`) e nome; cada RF tem descrição, fluxo principal e uma `Prioridade:` (alta, média ou baixa); cada RNF tem uma `Meta:` com número. Sem RNF, a seção traz `não se aplica: <motivo>`.
- Incluso não contradiz fora de escopo; sem arquitetura, stack, hospedagem, CI ou banco escolhidos.
- Dependências específicas; riscos com probabilidade, impacto, mitigação e contingência.
- Critérios verificáveis; sem cronograma ou prazo; data de emissão presente.
- Lacuna de negócio ou de sistema base permanece explícita (`TBD`/`LACUNA`); em `Meta:` ela reprova o PRD até ser resolvida.
