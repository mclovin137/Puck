# Governança de agentes de IA — config-ia

> **Princípio:** IA não substitui engenharia. Ela exige evidência, responsabilidade e supervisão.

Este documento é um **mapa de navegação**, inspirado no modelo visual de time de agentes fornecido pelo usuário. As regras normativas permanecem em [AGENTS.md](../agents/AGENTS.md), no [índice de agentes](../agents/agentes/README.md) e nas definições canônicas de cada papel. Não crie regras concorrentes a partir deste resumo.

![Mapa visual da governança](../assets/governanca-agentes.svg)

## Orquestração da sessão

**Oráculo** é a sessão principal: recebe a demanda, recupera contexto e classifica o trabalho. Executa a via rápida quando permitida pelas regras globais ou delega atividades independentes, com escopo e evidência esperada. A configuração limita delegações paralelas a **3**. Não aprova o próprio trabalho e não faz merge por conta própria.

## Time de sete agentes

| Agente | Especialidade | Responsabilidade | Fronteira |
| --- | --- | --- | --- |
| **Oráculo** | Orquestração | Classificar, contextualizar e delegar | Não aprovar o próprio trabalho nem realizar merge sem autorização |
| **Yoda** | Arquitetura | ADR/HLD, decisões estruturais e revisão de aderência | Não escrever código de produção |
| **Severino** | Implementação | Código, testes e documentação da mudança | Não aprovar o próprio PR |
| **Patrick Jane** | QA | Casos de teste e validação das evidências | Não certificar resultado sem evidência |
| **Neo** | Segurança e diagnóstico | Investigação de sistemas/redes e parecer de segurança | Não alterar ambiente nem corrigir a falha investigada |
| **Jarvis** | SRE/DevOps | Gates de liberação, deploy, rollback e operação | Não implementar feature |
| **C4 Diagram Generator** | Arquitetura visual | Diagramas C1–C4 com base em fontes aprovadas | Não inventar componentes ou topologia |

O quadro resume as definições do repositório; em caso de divergência, prevalecem as instruções e definições canônicas.

## Quatro pilares

### 1. Base de conhecimento
- Instruções globais e definições de agentes em `agents/`.
- ADRs, HLDs, playbooks, referências e skills especializadas.
- **ai-memory** para recuperação de contexto e handoff; memória é histórico, não autoridade sobre o Git atual.

### 2. Guardrails fail-closed
- Hook `guarda-push-gitleaks.sh` para impedir push quando detectar segredos.
- Não versionar `.env` nem credenciais.
- Merge, release, push forçado e ações destrutivas dependem de autorização explícita.
- Especialistas com fronteiras de atuação; ninguém aprova o próprio trabalho.

### 3. Qualidade baseada em evidências
- Via rápida para mudanças pequenas e mecânicas com validação determinística.
- Mudanças maiores: refinamento, implementação com TDD quando aplicável e validação separada por **Yoda (revisão)**, **Patrick Jane (QA)** e **Neo (segurança)**.
- CI, testes, revisão, deploy e merge **somente declarados como concluídos quando houver evidência**.
- Sem métricas inventadas: quantidade de testes e avaliações só deve constar se efetivamente medida.

### 4. Integrações e execução
- **Claude Code e Codex** consomem a mesma configuração canônica.
- Plugin `fluxo`, skills globais e adaptadores específicos por ferramenta.
- MCPs e ferramentas disponíveis conforme a instalação local; não presumir conexão ativa.
- GitHub e PR com rastreabilidade de diff, pareceres e verificações.

## Roadmap e fluxo de desenvolvimento flexível

O roadmap orienta prioridades, mas **não impõe um ritual único a cada mudança**. A complexidade e o risco definem o caminho: alterações pequenas seguem a via rápida com verificação determinística; mudanças maiores passam por refinamento, planejamento, implementação, validação independente e entrega. Etapas podem ser adaptadas ao contexto, sem abrir mão de evidência, separação de responsabilidades e autorização humana para ações sensíveis.

> **Mensagem do fluxo:** Governança não é burocracia: é adaptar o processo ao risco, preservando qualidade e autonomia.

## Fluxo resumido

```text
Demanda
  └─ Oráculo → recuperar contexto → classificar
       ├─ via rápida → alteração pequena → verificação determinística
       └─ fluxo completo → refinar → planejar → implementar/testar
                               └─ Yoda + Patrick Jane + Neo → PR/CI
                                                     └─ merge só autorizado
  └─ registrar handoff no ai-memory quando necessário
```

## Regras para manter o mapa atualizado

1. Atualizar este documento e o SVG quando mudar o rol de agentes ou um pilar da governança.
2. Evitar duplicar instruções: editar primeiro a definição canônica e só então o resumo visual.
3. Distinguir `configurado`, `executado` e `comprovado`.
4. Preservar compatibilidade Claude Code/Codex e as regras de autorização humana.
