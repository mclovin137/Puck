# Avaliação do graphify

Avaliação documental (2026-11-05), sem instalar nem executar nada. Fatos vêm do README e do BENCHMARKS.md do projeto, ambos autopublicados; não houve verificação independente.

## O que é

Ferramenta open source que monta um grafo de conhecimento de uma pasta (código, docs, PDFs, imagens) e o oferece a assistentes como Claude Code e Codex, para consultar o grafo antes de ler arquivos. O repositório canônico aparece em `Graphify-Labs/graphify` (o autor original é `safishamsi`); há muitos forks com README divergente, e é preciso conferir o canônico. Licença Apache-2.0 e MIT (arquivos LICENSE e LICENSE-MIT). Atividade alta (dezenas de milhares de estrelas, centenas de issues abertas; os números variam entre fontes e não foram verificados). Pacote PyPI `graphifyy` (dois "y"), Python 3.10+.

Instalação: `uv tool install graphifyy` e `graphify install` (registra a skill); uso `/graphify .` (`$graphify` no Codex).

## O que escreve e onde roda

- `graphify-out/` no repositório (`graph.json`, `GRAPH_REPORT.md`, `graph.html`).
- Skill e instruções (`.claude/skills/graphify/`, `.agents/skills/graphify/`, `AGENTS.md`), hook PreToolUse no Claude Code e, opcionalmente, git hooks (`graphify hook install`) que reconstroem no commit e no checkout.
- Log local de consultas em `~/.cache/graphify-queries.log` (desligável com `GRAPHIFY_QUERY_LOG_DISABLE=1`).
- Telemetria: o README declara nenhuma. Código é lido por tree-sitter, localmente, sem LLM. Docs, PDFs e imagens passam por um LLM (o do assistente ou um backend configurado: Gemini, Claude, OpenAI, Ollama local etc.; o backend Kimi roteia para servidores na China). `--code-only` e `GRAPHIFY_BACKEND=none` evitam LLM.

## Alegações de tokens

| Alegação | Evidência | Leitura |
|---|---|---|
| "Corta 80% do gasto de tokens" | Atribuída ao produto pago Graphify Cloud, sem método | Não aplicável ao CLI; ignorar |
| Repo inteiro por turno custa ~20x | Sem baseline nem método | Sem prova |
| +1 ferramenta eleva cobertura de fatos no ERPNext de 70,8% para 82,0%, ~140 mil tokens/consulta | n=6 perguntas, harness próprio, juiz LLM | Mede qualidade, não economia; amostra frágil |
| Benchmarks de memória (LOCOMO, LongMemEval) | Próprio projeto | Medem recuperação conversacional, não código |

Conclusão: não há benchmark verificável de redução de tokens por tarefa. O post do Augment Code que o cita é anedótico e de concorrente.

## Comparação com nossas práticas

| Prática atual | Cobre | Graphify acrescenta |
|---|---|---|
| `mapear-codebase` (leitura curta, mapa por repositório) | Visão geral barata, sem dependência | Consulta estrutural (chamadores, dependências) sem reler |
| ai-memory | Decisões e histórico duráveis | Nada; é outro tipo de conhecimento |
| `contexto-tarefa` | Contexto da tarefa entre sessões e subagentes | Nada; grafo é do código, não da tarefa |
| Explore em subagente barato + grep por trecho | Localização pontual, sem índice a manter | Possível ganho em repositório grande e relações transversais |

## Prós e contras

| Prós | Contras |
|---|---|
| Parse local do código, sem LLM nem chave | Doc/PDF/imagem consomem tokens na indexação (custo não informado) |
| Pode reduzir leituras exploratórias em base grande | Ganho não comprovado; em repositório pequeno grep basta |
| Consulta estrutural (quem chama quem) | Índice desatualizado após refactor; o próprio autor do artigo aponta nós duplicados/obsoletos |
| Licença permissiva, multi-assistente | Arestas INFERRED/AMBIGUOUS podem induzir erro |

## Riscos

- Execução de código de terceiros: pacote PyPI, hooks no Claude Code e git hooks, mais skill que altera `AGENTS.md`. Fixar versão, revisar o que `graphify install` escreve e não instalar hooks no piloto.
- Arquivos gerados no repositório: `graphify-out/` e instruções; ignorar no Git e não aceitar edição de `AGENTS.md`/`.claude` sem revisão (conflita com nossa governança de config).
- Privacidade: com backend de nuvem, conteúdo de docs/imagens sai da máquina; usar `--code-only` ou Ollama; nunca Kimi com código de cliente.
- Prompt injection: texto de docs/PDF indexado vira nós e relatório lidos pelo agente. Tratar o grafo como dado não confiável.
- Manutenção: reconstrução e hooks adicionam custo operacional; grafo velho gera resposta errada com aparência de autoridade.
- Código de colaboração por forks: instalar só do canônico, com hash fixado.

## Recomendação

Testar em um projeto piloto, só o modo de código (`--code-only`), sem hooks e sem alterar regras. Não adotar globalmente: falta evidência de economia, e o ganho esperado pertence a repositórios grandes. Evitar para clientes e dados sensíveis até haver revisão de segurança (Neo).

## Plano de piloto mensurável

Projeto: um repositório médio ou grande, escolhido pelo dono; sem segredos de cliente. Execução em worktree descartável.

1. Base: 8 a 10 tarefas reais comparáveis (localizar, entender impacto, pequena mudança) em dois braços, com e sem graphify, mesmo modelo e mesma definição de pronto. Alternar a ordem das tarefas entre braços.
2. Medição: `monitor-tokens.py` por atividade e por tarefa (`--tarefa <id>`), tokens por tarefa e turnos sem escrita por arquivo (leituras exploratórias antes da primeira edição). Registrar o resultado (aceito/retrabalho) com `--registrar-resultado`. Contar à parte o custo de indexação e de atualização.
3. Qualidade: taxa de aceite sem retrabalho e erros atribuíveis ao grafo (resposta errada ou desatualizada).
4. Critérios de sucesso: tokens por tarefa (incluindo indexação amortizada nas 10 tarefas) ao menos 25% menores na mediana, turnos sem escrita ao menos 30% menores, aceite igual ou melhor e zero incidente de segurança (nenhum arquivo fora de `graphify-out/` alterado, nenhuma chamada de rede inesperada).
5. Falha: qualquer critério não atingido, ou mais de uma resposta errada por grafo desatualizado, encerra o piloto e registra a decisão no ai-memory.
6. Antes de instalar: revisão de segurança do pacote e do que `graphify install` escreve; versão fixada.

## Fontes

- https://github.com/Graphify-Labs/graphify (README: instalação, arquivos, privacidade, licença)
- https://github.com/Graphify-Labs/graphify/blob/v8/BENCHMARKS.md (benchmarks autopublicados)
- https://www.augmentcode.com/learn/graphify-knowledge-graph-codebase-skill (análise de terceiro, concorrente, sem medição)
- https://claudelog.com/claude-code-mcps/graphify (listagem, licença)
