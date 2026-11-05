# Referências, playbooks e licenças

Guia detalhado; o resumo do projeto está no [README](../../README.md). Regras normativas: [agents/rules.md](../../agents/rules.md).

## Playbooks e referências

Ficam em `agents/referencias/` e servem para consulta; ADRs e regras do projeto prevalecem sobre elas. Abra só a seção necessária, que a skill `padroes-backend` indica.

### MinervaFinancas (`referencias/doadores/minervafinancas/`)

| Playbook | Resumo |
|---|---|
| `playbook-backend.md` | Sistemas (§1 a §19): idempotência, transações distribuídas (outbox/saga), consistência eventual, réplicas, CAP, processamento efetivamente único, backpressure, efeito manada, invalidação de cache, linhas quentes, disjuntor, feature flags, evolução de esquema, backfill, escritas duplas, tabelas espelho, rate limit, cold start. Checklist de arquitetura (§20) com 8 perguntas antes de cada fluxo. Anti-overengineering (§21). Aplicação (§A a §E): camadas REST→Actor→{Service, Helper, Builder, DAO}, pastas por entidade/função, nomes, fábrica, DDD tático, DTO/erros/códigos HTTP, Object Calisthenics proporcional, OpenAPI, i18n |
| `playbook-database.md` | N+1, índices ausentes ou em excesso, deadlock, contenção de lock, pool esgotado, race check-then-act, isolamento, paginação por OFFSET, armadilhas de NULL e outros |
| `playbook-security.md` | SQL injection, XSS, CSRF, senhas, brute force, sessão e cookies, autorização e IDOR, segredos, webhooks, integridade de valores, tokens, mass assignment e outros |
| `playbook-documentacao.md` | Mapa de quais documentos criar por categoria (produto, arquitetura, referência, operação) |
| `ci/` | `review.yml` com gates determinísticos (direção de dependência, proibição de ponto flutuante em valores financeiros, links da documentação), testes de integração e E2E, validação local do pipeline |
| `skill-*.md` | Procedimentos de api-design, error-handling, mapear-codebase, auditar-dependencias e security-scan |

### Freya (`referencias/doadores/freya/`)

| Item | Resumo |
|---|---|
| `skills/auditoria.md` | Auditoria híbrida: CI para itens mecânicos, agente para julgamento, diff em dois tempos, revalidação só do item reprovado |
| `skills/fluxo-git.md` | Nomes de branch, regras de push, PR e rastreabilidade |
| `skills/lgpd.md`, `postgres-patterns.md`, `docker-patterns.md`, `coding-standards.md` | Apoio de LGPD, Postgres, Docker e convenções de código |
| `playbooks/playbook-sre.md` | Pipeline, gate de qualidade, E2E, alertas, rollback, migrações em produção, identidade e privilégio |
| `playbooks/playbook-security.md` | Versão do Freya do playbook de segurança |
| `ci/` | `classificar-task.yml` (o diff decide se a tarefa é pontual ou épico), guarda de migração destrutiva, `dependency-audit.yml` agendado, backend-ci com lint, gitleaks e smoke de Docker, CD com migrate/smoke/rollback manual, Actions fixadas por SHA |

### Agentes (`agentes/neo/`)

| Item | Resumo |
|---|---|
| `system-prompt.md`, `metodo-investigacao.md` | Prompt e método do Neo no modo investigação: CONTEXT → HYPOTHESIZE → TEST → ACT → OBSERVE → INTERPRET → ADAPT |
| `playbook-redes.md` | Índice por sintoma e diagnóstico por camada (processo, socket, TCP/UDP/QUIC, IP/MTU, rota/NAT, DNS, TLS, HTTP) |
| `evidencia-handoff.md` | Formato TRACE, Decision Log e handoff com evidência |

Na revisão de segurança o Neo carrega a skill `security-audit`. No pentest ele entrega o mapa de superfície e faz a triagem independente; quem carrega a skill `pentest` e executa é o Mr. Robot.

## Origens e licenças

| Conteúdo | Origem |
|---|---|
| Agentes, skills de documentação e refinamento | [Cris042/Minerva](https://github.com/Cris042/Minerva) (Cristóvão Augusto), commit `76a991d` |
| Playbooks e procedimentos de backend | [Cris042/MinervaFinancas](https://github.com/Cris042/MinervaFinancas) |
| Auditoria híbrida, guarda de push, modelos de CI | [mclovin137/Freya](https://github.com/mclovin137/Freya) |
| Skills de auditoria e engenharia de laço | [akitaonrails/my-skills](https://github.com/akitaonrails/my-skills), commit `7b8a5e5` |
| Plugin `fluxo` | [obra/superpowers](https://github.com/obra/superpowers) 7.0.0, MIT |
| `humanizer` | [blader/humanizer](https://github.com/blader/humanizer) 3.1.0 |
| `e2e-testing` | ECC (everything-claude-code) |
| `grill-me`, `grilling` | [mattpocock/skills](https://github.com/mattpocock/skills), commit `4ae2317`, MIT |
| `agent-browser` | [vercel-labs/agent-browser](https://github.com/vercel-labs/agent-browser), commit `2d1271b`, Apache-2.0 |
| Skills `ai-memory-*` | Ferramenta ai-memory |


Os identificadores nativos são `sherlock` nos dois clientes, `leonardo-da-vinci` no Claude e `leonardo_da_vinci` no Codex. Ultron permanece `ultron`. A instalação remove os arquivos gerenciados dos nomes anteriores após criar backup; as métricas históricas conservam `produto` e `c4_diagram_generator`. Reinicie os clientes para carregar os novos nomes.
