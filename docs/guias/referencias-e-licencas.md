# Referências, playbooks e licenças

Guia detalhado; o resumo do projeto está no [README](../../README.md). Regras normativas: [agents/rules.md](../../agents/rules.md).

## Playbooks e referências

Ficam em `agents/playbooks/` (instalados em `~/.agents/playbooks/`) e servem para consulta; ADRs e regras do projeto prevalecem sobre elas. Abra só a seção necessária, que a skill `padroes-backend` indica. Procedimentos de API e erros ficam em `agents/skills/padroes-backend/references/`; a auditoria das superfícies de agentes, em `agents/skills/security-audit/references/`.

| Playbook | Resumo |
|---|---|
| `playbook-backend.md` | Sistemas (§1 a §19): idempotência, transações distribuídas (outbox/saga), consistência eventual, réplicas, CAP, backpressure, cache, disjuntor, feature flags, evolução de esquema, backfill, rate limit. Checklist de arquitetura (§20) e anti-overengineering (§21). Aplicação (§A a §E): camadas REST→Actor→{Service, Helper, Builder, DAO}, pastas, nomes, fábrica, DDD tático, DTO/erros/códigos HTTP, Object Calisthenics proporcional, OpenAPI, i18n |
| `playbook-database.md` | N+1, índices, deadlock, contenção de lock, pool, race check-then-act, isolamento, paginação, NULL, tipos, diagnóstico de query lenta |
| `playbook-security.md` | SQL injection, XSS, CSRF, senhas, sessão, autorização e IDOR, segredos, webhooks, mass assignment, SSRF, upload, DoS, supply chain, rotação e risco aceito |
| `playbook-sre.md` | Pipeline como cadeia de gates, migrações expand-contract, rollback, identidade e privilégio, alertas, dependências agendadas, RPO/RTO e drill |
| `playbook-coesao-acoplamento.md` | Custo de mudança, coesão (LCOM4), acoplamento (métricas de Martin, conascência), acoplamento entre serviços, trade-offs e priorização |
| `playbook-documentacao.md` | Mapa de quais documentos criar por categoria |

Extras opcionais de CI: [`agents/templates/ci/extras/`](../../agents/templates/ci/extras/README.md).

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
| Agentes, skills de documentação e refinamento, playbooks e modelos de CI | Projetos doadores públicos (adaptados; commits e autores conforme proveniência nos arquivos) |
| Procedimentos de API, erros e auditoria de superfícies de agentes | ECC ([affaan-m/ECC](https://github.com/affaan-m/ECC)), MIT |
| Skills de auditoria e engenharia de laço | [akitaonrails/my-skills](https://github.com/akitaonrails/my-skills), commit `7b8a5e5` |
| Plugin `fluxo` | [obra/superpowers](https://github.com/obra/superpowers) 7.0.0, MIT |
| `humanizer` | [blader/humanizer](https://github.com/blader/humanizer) 3.1.0 |
| `e2e-testing` | ECC (everything-claude-code) |
| Modo estressar decisão de `explorar-ideia` (ex-`grilling`) | [mattpocock/skills](https://github.com/mattpocock/skills), commit `4ae2317`, MIT |
| Teste de prontidão (`refinar-tarefa`), revisão em contexto limpo (`gerar-prd/hld/adr`) e conferência de drift (`fechar-versao`) | Ideias adaptadas, sem cópia de texto, de [google/elephant-goldfish-model](https://github.com/google/elephant-goldfish-model), commit `e9e1f06`, Apache-2.0 |
| `agent-browser` | [vercel-labs/agent-browser](https://github.com/vercel-labs/agent-browser), commit `2d1271b`, Apache-2.0 |
| Skills `ai-memory-*` | Ferramenta ai-memory |


Os identificadores nativos são `sherlock` nos dois clientes, `tyrion` nos dois clientes. Spock usa `spock` nos dois clientes. A instalação remove os arquivos gerenciados dos nomes anteriores após criar backup; as métricas históricas conservam `produto`, `c4_diagram_generator`, `leonardo-da-vinci` e `leonardo_da_vinci`. Métricas antigas também conservam `ultron`; o identificador técnico da branch semanal `automation/ultron-tokens-*` é preservado para evitar duplicar a mesma semana durante a troca de nome. Reinicie os clientes para carregar os novos nomes.
