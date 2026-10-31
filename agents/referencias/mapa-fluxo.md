# Mapa do fluxo de desenvolvimento com IA

Inventário da proposta consolidada nos PRs #2 e #3 de config-ia, conferido em 31/10/2026: **9 papéis, 20 skills globais, 7 skills do plugin fluxo, 3 hooks próprios e integração de hooks ai-memory**. Não confundir arquivos configurados com instalação ativa. As regras ficam em [rules.md](../rules.md); este mapa explica responsabilidades sem criar etapas adicionais.

## Quatro conceitos

| Camada | Responde | Exemplo |
| --- | --- | --- |
| Agente | Quem assume a atividade e seus limites? | Neo revisa a segurança; não aplica a correção |
| Skill | Como executar uma tarefa quando houver gatilho? | security-audit orienta a auditoria |
| Hook | O que roda automaticamente em um evento? | guarda-push-gitleaks intercepta git push coberto pelo hook |
| Playbook / referência | Que práticas consultar para esse problema? | Autenticação explica tentativas e phishing |

Skills podem ser usadas por diferentes agentes conforme competência. Ter nome de agente não o faz rodar automaticamente. Playbook não manda reler todo o acervo. Hooks não substituem revisão, teste ou autorização.

## Agentes

| Papel | Responsabilidade | Limite |
| --- | --- | --- |
| [Oráculo](../agentes/oraculo.md) | Sessão principal: contexto, risco, execução/delegação e integração dos resultados | Não aprova implementação própria como revisão independente |
| [Produto](../agentes/produto.md) | Problema, valor, recorte e aceite quando houver ambiguidade | Não inventa negócio nem decide stack |
| [Designer](../agentes/designer.md) | UX/UI, estados, acessibilidade, temas, conteúdo e Figma quando disponível | Não inventa regras por aparência nem declara conexão inexistente |
| [Yoda](../agentes/yoda.md) | Arquitetura, fronteiras, contratos e governança material | Não implementa código de produção nem aprova contribuição própria |
| [Severino](../agentes/severino.md) | Código, testes, migrações e documentos afetados | Não amplia escopo, muda arquitetura aceita ou faz merge sem autorização |
| [Patrick Jane](../agentes/patrick-jane.md) | Estratégia e suficiência das provas, invariantes, regressão e QA crítico | Não precisa reexecutar toda evidência válida nem implementar a feature |
| [Neo](../agentes/neo.md) | Segurança contextual e investigação de sistemas/redes com evidência | Não corrige código nem muda ambiente; encaminha ao responsável |
| [Jarvis](../agentes/jarvis.md) | Ambiente, recuperação, recursos e liberação operacional | Não implementa regra de negócio nem assume custo/publicação sem autorização |
| [C4](../agentes/c4-diagram-generator.md) | Topologia e fluxos visuais sustentados por fontes | Não inventa componentes, tecnologia ou níveis de detalhe |

## Skills globais

| Skill | Gatilho e papel no fluxo |
| --- | --- |
| ai-memory-retrieval | Recuperar contexto/decisões e confrontar com arquivos atuais |
| ai-memory-handoff | Guardar/retomar continuação entre sessões/agentes |
| ai-memory-durable-pages | Mutação deliberada de conhecimento durável, quando pedida |
| mapear-codebase | Entender repositório desconhecido ou mudança ampla em leitura |
| deep-research | Pesquisa aprofundada com fontes e síntese, quando necessária |
| iss-audit | Conferir alegação de issue, reprodução e escopo antes de corrigir |
| refinar-tarefa | Fechar risco, aceite e provas de trabalho ambíguo/complexo por bloco |
| gerar-prd | Definir produto/aceite quando precisar de documento durável |
| gerar-hld | Desenhar estrutura/fluxo macro quando necessário |
| gerar-adr | Registrar decisão material, alternativas e consequências |
| padroes-backend | Consultar arquitetura/código de backend respeitando ADR local |
| criar-migration | Planejar mudança de schema/dados e recuperação pertinente |
| tdd-workflow | Teste primeiro para negócio/bug quando viável; RED/GREEN/REFACTOR |
| e2e-testing | Proteger jornadas com Playwright e práticas de testes estáveis |
| pr-audit | Revisar diff/PR com evidência, combinando CI e julgamento |
| security-audit | Auditar superfície de segurança, incluindo agentes/hooks/CI quando tocados |
| diagnosticar-ci | Localizar jobs/passos e trechos relevantes da falha remota |
| loop-engineering | Iterar por hipótese contra meta observável sem laço infinito |
| entregar-tarefa | Organizar implementação, verificação e PR; liberação só autorizada |
| humanizer | Revisar prosa longa sem alterar fatos, números ou evidências |

As skills ai-memory são gerenciadas também pelo instalador da ferramenta, com cópias próprias conforme configuração. Não editar uma cópia gerenciada supondo que ela seja a única instalada. Skills locais explícitas prevalecem sobre globais.

## Skills do plugin fluxo

| Skill | Uso |
| --- | --- |
| explorar-ideia | Esclarecer solução e alternativas quando houver lacuna real |
| planejar-implementacao | Ordenar resultados/dependências quando vários passos exigirem plano |
| depurar-sistematicamente | Isolar causa por hipótese e evidência antes de corrigir |
| verificar-antes-de-concluir | Conferir prova pertinente antes de afirmar sucesso |
| paralelizar-agentes | Dividir trabalhos independentes, sem disputa de arquivos/estado |
| receber-revisao | Avaliar achados, corrigir bloqueios e revalidar o escopo necessário |
| escrever-skills | Manter procedimentos reutilizáveis pequenos, com gatilho claro e sem duplicação |

Skills da integração Figma são externas a este inventário. Designer usa as disponíveis no ambiente; configurá-lo não instala plugin nem cria biblioteca Figma.

## Hooks e automação

| Hook / integração | Evento configurado | Responsabilidade / limite |
| --- | --- | --- |
| marcar-memoria.sh | SessionStart | Cria marcador .ai-memory.toml em repositório elegível sem sobrescrever existente; não prova captura funcionando |
| guarda-push-gitleaks.sh | PreToolUse (Bash no Claude; matcher amplo no Codex) | Reconhece git push e verifica commits a enviar; bloqueia scanner indisponível/falha. Não é proteção universal de toda escrita por API ou fora dessas ferramentas |
| sincronizar-config.sh | SessionEnd | Exporta áreas gerenciadas, verifica segredos e faz commit/push de sincronização em segundo plano; usa trava e limite de arquivos. Não faz merge de PR nem aplica política aos produtos |
| Hooks ai-memory | Início, prompt, pré/pós-ferramenta, compactação, parada e encerramento; Claude inclui início/fim de subagente | Captura/continuidade conforme runtime, allowlist e serviço. Não substitui consulta, handoff útil ou documento canônico |

O [classificador](../scripts/classificar-mudanca.py) é script determinístico, **não hook**: Oráculo informa nível e refs, script calcula pisos pelo diff. Não executa testes nem está integrado automaticamente a toda CI. Instalar.sh copia/restaura configuração; exportar.sh sincroniza máquina→repositório. Nenhum deles é agente/skill de revisão.

## Playbooks e referências

| Material | Responsável que mais consulta | Finalidade |
| --- | --- | --- |
| [Autenticação local](playbook-autenticacao.md) | Neo; implementação por backend/IdP | Tentativas, senhas, sessão, recuperação, phishing e incorporação |
| minervafinancas/playbooks/playbook-security.md | Neo | Catálogo amplo de riscos: SQL, XSS, CSRF, autorização, segredos, uploads e outros |
| freya/playbooks/playbook-security.md | Neo | Referência adicional de segurança; consultar seletivamente sem impor política concorrente |
| minervafinancas/playbooks/playbook-backend.md | Severino / Yoda | Padrões de aplicação e sistemas distribuídos |
| minervafinancas/playbooks/playbook-database.md | Severino / Yoda | SQL, índices, transações, concorrência e persistência |
| freya/playbooks/playbook-sre.md | Jarvis | Operação, publicação, recuperação, observabilidade e CI |
| [Documentação local](playbook-documentacao.md) | Todos, por necessidade | Escolher documento por pergunta e utilidade, sem cadeia ritual |
| minervafinancas/playbooks/playbook-documentacao.md | Consulta histórica complementar | Snapshot doador; adaptação documental local e regras do projeto prevalecem |
| agentes/apoio/playbook-sistemas-redes.md | Neo | Diagnóstico por camada, sintoma e evidência |
| [Padrão visual](padrao-visual.md) | Designer / implementador / QA | Identidade, componentes, temas e acessibilidade |
| [Conteúdo de interface](conteudo-interface.md) | Designer / Produto / implementador | Avisos, erros, escrita clara e ajuda contextual |

Modelos de CI e procedimentos de API, Git, auditoria, LGPD, dependências e Postgres/Docker em referencias/ são apoio adicional, não pipelines automaticamente instalados. Origem fixa não significa adequação automática ao produto.

## Como se encaixam

1. Pedido → Oráculo recupera o contexto necessário e classifica risco; script impõe pisos.
2. Lacuna de produto/design/arquitetura → papel pertinente e skill adequada. Pedido claro não passa obrigatoriamente por todos.
3. Implementação → sessão principal ou Severino; consulta playbook afetado e aplica testes/documentos necessários.
4. Validação → leve: prova pertinente; normal: uma revisão independente; crítica: revisão+QA independentes e especialistas por superfície.
5. Entrega → PR e checks exigidos; corrigir/revalidar o que mudou. Hooks de ferramenta fazem sua automação quando instalados e operacionais.
6. Merge/lançamento → autorização e candidato validado; Jarvis quando houver operação. Memória guarda continuidade útil.

Nenhuma mudança exige chamar os nove papéis nem executar as 27 skills. A regra é selecionar o que comprova o resultado no risco real, preservando integridade, segurança e evidência verdadeira.
