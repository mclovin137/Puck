---
name: refinar-tarefa
description: Use antes de iniciar cada nova tarefa de roadmap ou mudança relevante — classifica a mudança, consulta memória e documentos, colhe pareceres proporcionais dos agentes e fecha critérios de aceite antes do código.
---

# refinar-tarefa

Se o projeto tiver skill própria de refinamento (ex.: `refinar-task`), use a do projeto.

## 1. Contexto
Leia regras do projeto, roadmap/tarefa, requisitos (PRD), desenho (HLD) e ADRs aplicáveis, e confronte com o código atual. Consulte a memória (`ai-memory-retrieval`) e o handoff pendente; memória é histórico, não regra. Para estado de roadmap, prefira script/skill determinístico do projeto em vez de ler o arquivo inteiro.

## 2. Classificação
- **Via rápida:** documentação, governança, adaptador, automação mecânica ou manutenção **sem** comportamento de produto, endpoint, contrato, persistência, integração, dependência ou decisão estrutural. Tarefa curta + validação determinística + revisão independente.
- **Fluxo completo:** qualquer outro caso. Requisitos e critérios verificáveis; HLD/ADR quando estrutural (`gerar-prd`, `gerar-hld`, `gerar-adr`, `criar-migration`).
Na dúvida, fluxo completo. Se a via rápida encontrar comportamento de produto, volta ao fluxo completo.

## 3. Pareceres proporcionais (agentes em `~/.agents/agentes/`, esforço medium)
| Gatilho | Agente |
|---|---|
| Estrutura, fronteira, tecnologia, contrato entre módulos | Yoda |
| Endpoint, comportamento observável, critério de aceite | Patrick Jane |
| Entrada/saída, autenticação, segredo, dependência, CI, hook, credencial | Neo |
| Ambiente, container, deploy, observabilidade, custo | Jarvis |
Padrão do fluxo completo: Yoda, Patrick Jane e Neo; Jarvis só com gatilho. Mesmo brief para todos (objetivo, limites, estado, decisões aceitas, riscos, perguntas), sem mostrar um parecer a outro antes da análise inicial. Ausência de gatilho é registrada, não preenchida com agente decorativo.

## 4. Consolidação
Cada parecer: `SEGUIR`, `SEGUIR COM RESSALVAS` ou `REFORMULAR`, com evidências. Consolide concordâncias e divergências (no máximo uma tréplica). Decisão nova de negócio ou arquitetura material volta ao usuário. Registre na tarefa/PR: classificação, agentes, decisões, critérios de aceite, plano de evidências e próximo passo; salve síntese na memória. Só então implemente (`planejar-implementacao`, `tdd-workflow`, `entregar-tarefa`).
