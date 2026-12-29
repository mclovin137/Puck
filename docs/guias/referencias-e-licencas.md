# Referências, guias e licenças

Guia detalhado; o resumo do projeto está no [README](../../README.md). Regras normativas: [agents/rules.md](../../agents/rules.md).

## Guias e referências

Os guias de consulta ficam na Base do Puck e são lidos por `consultar-base` (base global), que cita o commit do lock e o caminho. Servem para consulta; ADRs e regras do projeto prevalecem sobre eles. Abra só a seção necessária, que a skill `padroes-backend` indica. Procedimentos de API e erros ficam em `agents/skills/padroes-backend/references/`; a auditoria das superfícies de agentes, em `agents/skills/security-audit/references/`.

| Guia (`Engenharia/Guias/`) | Seção de entrada e uso |
|---|---|
| `Backend e APIs.md` | “Camadas de referência (Java, Spring Boot)”, “Padrão obrigatório de API” e “Decisões de integração e falhas parciais” |
| `Desempenho - concorrencia dados e SQL.md` | “Diagnóstico de consultas, transações e pool” |
| `Seguranca - fundamentos com condições.md` | “Verificar fronteiras em uma alteração” |
| `Qualidade - coesao arquitetura e testes.md` | “Escolher onde reduzir o custo de mudança” |
| `Automacao deterministica e qualidade.md` | “Onde cada verificação roda” |
| `Entrega e continuidade operacional.md` | “Falha durante a entrega”, “Migração e reversão” e “Ensaio de restauração” |

A taxonomia de documentos fica em [agents/rules.md](../../agents/rules.md#documentação-por-necessidade).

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
| Agentes, skills de documentação e refinamento e modelos de CI | Projetos doadores públicos (adaptados; commits e autores conforme proveniência nos arquivos) |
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
