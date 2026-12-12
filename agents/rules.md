# Política de trabalho proporcional

**Índice de consulta (ler só a seção necessária, por âncora; o arquivo inteiro custa ~7k tokens):** prioridades e invariantes (`#ordem-de-prioridades`, `#invariantes-obrigatórias`) · classificação (`#quem-classifica`) · fluxo dev/main (`#fluxo-por-versão-testes-em-todo-pr-revisão-na-promoção`) · modelos e esforço (`#esforço-modelos-e-custo`) · especialistas (`#especialistas-e-execução`) · tokens e handoff (`#economia-de-contexto`) · interação, artefato e revisão (`#interação-artefato-e-revisão`) · testes (`#testes-e-evidências`) · documentação (`#documentação-por-necessidade`) · CI (`#ci-proporcional`) · rotinas (`#rotinas-tarefa-incidente-e-lançamento`).

Fonte canônica global de níveis, aceite, testes, documentação e liberação. O [AGENTS.md](AGENTS.md) é a entrada; skills e papéis aplicam esta política sem redefini-la. Regras locais explícitas prevalecem até serem alteradas no próprio projeto. Não alegar que instalar esta configuração flexibilizou um `docs/rules.md` local mais restritivo.

## Ordem de prioridades

Em todo projeto e em toda decisão de agente, quando dois objetivos conflitarem, vence o primeiro desta lista:

1. **Segurança** — segredos, autorização por recurso, integridade e privacidade dos dados, cadeia de suprimentos (dependências, hooks, CI e a própria configuração de IA).
2. **Desempenho** — eficiência do software entregue (latência, recursos, escalabilidade) e da execução dos agentes (tokens, contexto, processos por chamada).
3. **Qualidade de código** — correção, clareza, testes pertinentes e aderência à arquitetura aceita.
4. **Tempo de desenvolvimento** — prazo e conveniência.

Consequências práticas:

- Economia de tokens ou prazo nunca dispensa verificação de segurança exigida pelo nível; teto de esforço não se aplica ao parecer de segurança de mudança crítica (ver [esforço](#esforço-modelos-e-custo)).
- Desempenho do software entregue é verificado pela skill `performance-audit`, com medida; sem medida é hipótese, não bloqueio.
- Ganho de desempenho que reduza controle de segurança é rejeitado; atalho que reduza qualidade para ganhar tempo exige registro explícito como dívida na tarefa/PR.
- Em empate dentro do mesmo item, escolher o mais reversível e o mais simples.
- Projetos registram esta ordem em `docs/rules.md`; podem endurecê-la, não invertê-la sem decisão explícita do usuário.

## Invariantes obrigatórias

- Preservar segurança, autorização por recurso, integridade dos dados e contratos aceitos. Não versionar segredos, expor dados sensíveis ou contornar scanners e permissões.
- Não inventar regra de negócio, evidência, consenso, aprovação ou resultado. Lacuna que muda escopo, segurança ou comportamento crítico exige decisão antes do trabalho dependente.
- Não aprovar a própria implementação como revisão independente. Executar verificações pertinentes e registrar resultado e limitações reais.
- Preservar alterações existentes. Merge, release/publicação, push forçado, custo novo e ações destrutivas exigem autorização explícita; autorizações existentes valem no escopo concedido. Exceção permanente do dono (08/11/2026): notas (CHANGELOG), status do roadmap e tag de versão fazem parte de `fechar-versao` e não pedem nova confirmação (tag após **todo** merge na `main`, sem pedir confirmação e sem depender do tipo de mudança, criada pelo workflow `tag-versao.yml` depois da CI verde na `main` (ou pelo agente, em projeto sem o workflow); antes do push, conferir se há deploy disparado por tag, que continua exigindo autorização de deploy).
- Falha do classificador/scanner é falha de verificação, nunca aprovação. Corrigir ou registrar impedimento.
- Nível baixo e urgência não dispensam estas invariantes.

## Quem classifica

O usuário define a política; o Oráculo classifica a intenção antes de implementar e confronta o nível com o diff final. Registrar uma linha na tarefa/PR: nível, motivo e verificações selecionadas. Sem novo arquivo de classificação nem lista de dispensas.

O script [classificar-mudanca.py](scripts/classificar-mudanca.py) calcula pisos por caminhos e combina com o nível proposto pelo agente. O resultado é o maior rigor. Revisor confere o enquadramento quando acionado. O script é apoio: só passa a selecionar checks de uma CI consumidora quando integrado nela.

**Matriz de revisores mínimos (INC-03).** A saída `revisores_minimos` junta um revisor por gatilho abaixo. É piso, não teto: a política aditiva só acrescenta, o Oráculo pode convocar mais e nenhum revisor exigido por outra regra (inclusive o Neo da exceção de segurança) é dispensado. Por enquanto a lista é informativa: o fluxo só impõe `revisores_criticos` em nível crítica, e o Oráculo confere a lista ao convocar a revisão. Segredos (`.env*`, `*.env`, chaves, kubeconfig, tfstate, arquivos de dados `secret*`/`credential*`, pastas `secrets/` e `.kube/`), infraestrutura (qualquer Dockerfile/Containerfile, compose e variantes, Terraform, Kubernetes, Helm, charts, `.devcontainer`; documentação nessas pastas não conta) e controles (CI de qualquer provedor, tudo sob `.github/`, `.json`/`.toml` de clientes `.claude`/`.codex` e `.mcp.json`, hooks e guardas como gitleaks, pre-commit, lefthook e husky) têm piso crítica. Reduzir revisões ou fixar limiar de custo por nível exige baseline de custo e regressão, que ainda não existe.

<!-- matriz-revisores:inicio -->
| Gatilho | Revisor |
| --- | --- |
| `area:autorizacao` | `neo` |
| `area:controles` | `neo` |
| `area:dados` | `neo` |
| `area:dependencias` | `neo` |
| `area:infraestrutura` | `neo` |
| `area:segredos` | `neo` |
| `area:contratos` | `yoda` |
| `check:seguranca` | `neo` |
| `nivel:critica` | `patrick-jane` |
<!-- matriz-revisores:fim -->

Considerar consequência de falha, alcance, contratos e reversibilidade; número de arquivos/linhas não determina risco. Incerteza material começa em normal e sobe a crítica quando houver indício de risco crítico; investigar a dúvida, sem transformar toda incerteza em fluxo completo.

| Nível | Gatilho | Aceite e testes | Revisão |
| --- | --- | --- | --- |
| Leve | Mudança local, reversível, sem alterar regra sensível, contrato, persistência ou autorização; inclui texto, estilo e comportamento simples de apresentação | Resultado observável curto; diff e verificação pertinente (visual, sintaxe, links ou teste existente); teste novo só se proteger falha plausível | **PR:** CI verde. **Versão:** entra na revisão do bloco |
| Normal | Comportamento localizado, correção ou refatoração dentro de contratos existentes, manutenção de dependência sem quebra conhecida | Sucesso, erro/borda aplicáveis e regressão afetada; testes do módulo e integração quando cruzar fronteira | **PR:** CI verde. **Versão:** entra na revisão do bloco |
| Crítica | Integridade financeira/dados, autorização, migração de dados, contrato entre serviços, quebra de compatibilidade, mudança difícil de reverter ou redução dos controles de validação | Invariantes e negativos pertinentes; concorrência, idempotência, migração e recuperação quando aplicáveis; provas integradas das fronteiras afetadas | **PR:** CI verde; se tocar autorização, segredos, hooks/permissões/CI ou migração destrutiva, uma rodada curta do Neo antes do merge. **Versão:** revisão e QA do bloco com foco nos itens críticos |

## Fluxo por versão: testes em todo PR, revisão na promoção

**Alinhamento do dono — 18/11/2026:** planejar o bloco de forma detalhada antes de implementar, fechando requisitos, alternativas, fronteiras, riscos, testes e critérios de aceite para reduzir redescobertas. Implementar em fatias ágeis e usar ao máximo CI/CD e scripts determinísticos para as verificações mecânicas. Na promoção para `main`/`master`, a ordem é **CI/scripts → revisão humana → revisão dos agentes**, concentrada nas decisões e riscos que a automação não resolve. A revisão humana obrigatória é na promoção, não em toda PR para `dev`; os gates e a exceção curta do Neo continuam válidos em `dev`. Evidência válida não é reexecutada apenas para mudar o revisor.

**Princípio:** concentrar as verificações pesadas na promoção `dev → main`, em vez de revisar tudo a cada task. O planejamento especializado orienta a implementação, os testes automatizados validam continuamente e a revisão por agentes acontece na entrega de versão.

**Branches**

- **`dev`:** integração contínua das tasks. PR para `dev` roda só a **CI rápida** (`ci-rapida.yml`): testes automatizados obrigatórios do projeto, varredura de segredos e limite de tamanho do PR. Não aciona agentes de revisão. O merge exige a CI rápida verde.
- **`main`:** versão estável e referência de release. O **PR de promoção `dev → main`** roda a **CI completa** (code/security/test/architecture review, gate; `pentest.yml` pela label quando aplicável) seguida de **revisão humana e revisão pelos agentes especializados**, nessa ordem. Merge só com todas as verificações obrigatórias aprovadas; o deploy segue o CI/CD do projeto.

**Roadmap e tasks**

- Cada **versão** é um bloco do roadmap (`docs/roadmap.md`) **sem teto rígido de tasks** (decisão do dono de 19/11/2026): agrupar por tema e risco, de modo que a promoção seja revisável como um bloco coeso, e dividir a versão quando temas ou riscos forem independentes. Entregue numa sprint sem data. O roadmap define escopo, dependências, critérios de aceite, estratégia de testes e decisões arquiteturais relevantes.
- Cada task é pequena, objetiva e, sempre que possível, independente, com critério claro de conclusão e testes correspondentes.
- **Cada PR altera no máximo 30 arquivos** (a CI rápida verifica). Várias tasks pequenas e relacionadas podem compartilhar um PR, desde que mantenham coesão e respeitem o limite.
- Uma task está concluída após o merge em `dev` com a CI rápida aprovada; o roadmap é atualizado nesse momento.

**Quem faz o quê**

1. **Planejamento (agentes especializados):** participam do roadmap; definem arquitetura, padrões de código, critérios de qualidade e estratégia de testes; documentam só quando necessário. Sherlock se o produto estiver indefinido; Yoda se houver decisão estrutural. Não fazem revisão pesada durante a implementação.
2. **Implementação (agente desenvolvedor, Severino ou a sessão principal):** executa as tasks seguindo os padrões do planejamento, escreve os testes das regras de negócio, abre PR para `dev` e corrige falhas dos testes.
3. **Validação da versão (agentes especializados):** acionados no PR `dev → main` pela skill `fechar-versao`. Revisam o conjunto acumulado desde a última tag: aderência à arquitetura, segurança, qualidade e padrões. Uma **rodada combinada** de revisão e QA por agente independente do implementador (Neo pela superfície de segurança; Mr. Robot com pentest quando a versão tocou interface web ou autenticação; Jarvis se houver operação). Correções no próprio bloco; no máximo 2 rodadas, a segunda só no delta. Notas, tag e publicação com autorização do dono.

**Exceção de segurança.** PR para `dev` que toca autorização, segredos, hooks, permissões, CI ou migração destrutiva recebe uma rodada curta do Neo antes do merge. A autorização de merge dos PRs de uma versão pode ser dada pelo dono uma vez, ao abrir a versão, para PRs com a CI rápida verde.

**Fluxo resumido:** planejamento multiagente → implementação → PR `dev` → testes → task concluída → PR `dev → main` → CI/scripts → revisão humana → revisão especializada → promoção autorizada → publicação autorizada.

**Regras de otimização**

- **Validação mecânica é da CI.** Tudo que um script verifica (sintaxe, links, testes, inventário, permissões, segredos, fronteiras, tamanho do PR) vira check, não pedido de revisor. O revisor lê o relatório da CI e não reexecuta o que ela já provou.
- Reutilizar decisões arquiteturais do planejamento; não repetir análises já feitas, exceto com alteração relevante; evitar acionar agentes sem necessidade; documentação só quando houver necessidade real.
- **Achado baixo não reabre rodada:** vira pendência da versão seguinte ou é corrigido junto quando barato. Após duas rodadas sem resolver bloqueante, parar e levar ao usuário.
- **Meta de equilíbrio:** no máximo 30–40% do esforço em planejamento e revisão; medida pelo workflow `metricas-fluxo` (horas até o merge, commits depois da abertura do PR, falhas de CI, participação de documentação, até 40% dos arquivos) e pelo Spock (tokens por atividade e agente). Acompanhamento, não gate.
- **Segurança, testes críticos e estabilidade não entram no corte de custo.** O que sai do PR de implementação é a repetição (pipeline completo e revisão por agente); a varredura de segredos continua em todo PR, a guarda local de push continua, a exceção de segurança continua antes do merge em `dev` e nada não revisado chega a `main`.
- **Hotfix** de produção ou vulnerabilidade crítica é uma versão PATCH própria, com revisão curta do Neo antes da tag.
- **Dependências:** a rotina diária de auditoria abre PR de atualização para `dev`; vulnerabilidade crítica também gera PR para `main` (ver `agents/templates/ci/dependencias/`).

Exemplos: cor do botão Cancelar = leve; habilitação por estado já contratado = normal; liberação de reserva ao cancelar = crítica. Nome de arquivo não prova ausência de risco: regra crítica dentro de um componente visual continua crítica. Mudança de autorização em Markdown também é crítica.

Uma dependência não implica crítica automaticamente; avaliar privilégios, origem, vulnerabilidade e compatibilidade. Migração de dados começa crítica. Mudança de pipeline exige revisão da superfície de permissões e da capacidade de detectar falhas.

## Esforço, modelos e custo

- Esforços permitidos nesta configuração: `low` e `medium`; `medium` é o teto. Use `low` para tarefas mecânicas quando a ferramenta permitir e a qualidade esperada não cair. Não aumente a configuração global medium por rotina.
- **Exceção de segurança:** Neo e Mr. Robot usam `high` (Mr. Robot também em Opus no Claude, por decisão do dono), pois só são acionados por gatilho de segurança/controles, diagnóstico difícil ou pentest dedicado. Nenhum outro adaptador passa de medium (Patrick Jane só sobe a `high` por elevação na ficha de delegação em mudança crítica, nunca fixo no adaptador); `manutencao/verificar-config.py` impõe a exceção nos TOML do Codex e `test_config_economia.py` nos adaptadores Claude.
- Sessão principal (Oráculo) no Claude: Sonnet por padrão em `clientes/claude/settings.json`; trocar para Opus (`/model`) na sessão que classificar mudança crítica ou decidir arquitetura difícil. A sessão principal concentra cerca de 2/3 do consumo observado; o modelo dela pesa mais que o dos subagentes.
- Claude: Severino usa Sonnet em medium para implementação; agentes próprios ficam em no máximo medium. Opus fica reservado a Yoda, Neo e Mr. Robot (análise arquitetural, segurança e pentest) e à elevação de modelo de Severino e Patrick Jane em mudança crítica, registrada na ficha de delegação. QA, Tyrion, Jarvis, Sherlock e Zima Blue usam Sonnet em medium quando acionados.
- Codex: Severino usa Luna em medium; especialistas usam Sol em medium (Neo e Mr. Robot em high). Manter essa escolha proporcional à tarefa.
- Agentes genéricos (`worker`, `general-purpose`, `default`, `Explore`, `Plan`) só para busca ou tarefa sem papel; usam o modelo e o esforço da sessão principal (Claude: sonnet/medium; Codex: `config.toml`, sol/medium), nunca acima de medium, e não valem como revisor independente. Não usá-los quando houver papel próprio; agentes legados de projetos (ex.: `backend-dev`, `qa`) devem ser migrados com `adequar-projeto`.
- Escolha modelo e esforço no começo de cada bloco de trabalho, pelo risco e pela competência. Evite repetir decisões de configuração durante fatias do mesmo bloco.
- Quando Severino puder implementar, não use worker genérico mais caro. Economia é avaliada por custo observado por tarefa concluída; não há percentual garantido.

## Especialistas e execução

| Especialista | Acionar quando |
| --- | --- |
| Sherlock | Intenção, escopo, prioridade ou critérios de produto indefinidos |
| Zima Blue | Fluxo visual relevante, UX/UI, estados, acessibilidade ou Figma |
| Yoda | Estrutura, fronteiras, contratos, tecnologia ou governança material |
| Patrick Jane | Estratégia incerta, fluxo complexo, invariantes, concorrência ou QA de mudança crítica |
| Neo | Entrada não confiável, autorização, segredos, dependências, hooks, permissões ou redução de checks; mapa de superfície e triagem de achados do pentest |
| Mr. Robot | Pentest pedido em sessão dedicada, criação/alteração do CI/CD de pentest, release com superfície nova ou revalidação de vulnerabilidade corrigida; nunca em toda tarefa |
| Jarvis | Ambiente, publicação, recuperação, diagnóstico de redes, observabilidade (skill `observabilidade`), recursos ou custo |
| Tyrion | Comunicação, documentação, relatórios e artefatos; C4 somente com fontes suficientes |
| McQueen | Análise consultiva de desempenho de sistema e de dados: CPU, memória, I/O, concorrência, consultas, índices e transações |

Um especialista pode ser o único revisor, inclusive em mudança crítica quando cobre a superfície; não convocar vários agentes para preencher uma tabela. Agentes de leitura não implementam. Testes podem ser escritos/executados pelo implementador; QA independente avalia estratégia, suficiência e evidências sem precisar repetir tudo.

McQueen é consultivo e somente leitura: não implementa features ou migrations, não altera produção nem cria custos; não executa benchmarks, varreduras externas ou cargas de teste por rotina. Recomendações distinguem hipóteses de medições observadas. Observabilidade é a skill `observabilidade`: Jarvis opera os sinais e Yoda decide a estrutura. Yoda integra pareceres em trade-offs arquiteturais sem repetir essas análises.

Equipe por papel (decisão do dono, 18/11/2026; substitui a divisão anterior em agentes de domínio e subagentes): **coordena** — Oráculo; **decide** — Sherlock (produto), Yoda (arquitetura) e Zima Blue (UX/UI); **revisa** — Neo (segurança), Patrick Jane (testes e QA; não implementa feature, pode escrever testes e não aprova o que escreveu) e McQueen (desempenho de sistema e de dados); **executa** — Severino, Jarvis, Mr. Robot, Tyrion e Spock. **Quem executa não aprova:** o papel que produziu uma mudança não a aprova como revisão independente; a aprovação vem de quem revisa ou decide. É regra de processo, não barreira técnica: todos os papéis usam a mesma conta GitHub, então nada impede tecnicamente a aprovação própria. "Decide" vale dentro do domínio do papel; custo novo, merge e release seguem exigindo autorização do dono. Modelos, esforços e permissões seguem os adaptadores vigentes. McQueen é consultivo e somente leitura (não implementa, não altera produção nem mede por rotina). Observabilidade é a skill `observabilidade` (Jarvis e Yoda); diagnóstico de redes é do Jarvis. Tyrion responde pela comunicação, documentação, artefatos e C4; relatórios para pessoas são curtos, simples e usam exemplo prático quando útil.

Refinar todo bloco de tarefas antes de implementar (regra do Puck, reforçada pelo dono em 21/11/2026): escopo, aceite verificável, testes, dependências e o que fica fora, uma vez por bloco, com objetivo e aceite comuns; a tarefa só vai a pronta para iniciar com o refino registrado na tarefa/PR, e mudança crítica faz também o teste de prontidão (Severino novo, só leitura, sem o histórico da conversa). Pedido leve, claro e local, fora de bloco, segue direto; manter o mesmo agente responsável ao longo do bloco quando isso evitar reexplicar contexto; complementar somente com mudança material de risco/escopo. Planejar por resultado verificável quando houver dependências ou vários passos; não exigir microtarefas cronometradas, commit por passo ou arquivo de plano. Pedido claro e local segue direto.

A sessão principal pode implementar em qualquer nível dentro do escopo autorizado; revisão independente permanece quando exigida. Quando projeto exigir delegação, respeitar a regra local. Sem agente disponível, registrar revisão pendente e preparar PR; não simular consenso nem declarar pronto para merge.

## Economia de contexto

Medição real (7 dias): cerca de 91% das respostas não escrevem nada (leitura, busca, comandos, resposta) e cada uma reenvia o contexto inteiro (130–230k tokens). O custo é **número de turnos × tamanho do contexto**; reduzir os dois, sem cortar verificação exigida (segurança vem antes, ver [prioridades](#ordem-de-prioridades)).

**Menos turnos**

- Agrupar leituras, buscas e comandos independentes numa mesma resposta (chamadas em paralelo); sequencial só quando um resultado decide o próximo.
- Planejar a leitura antes: `grep`/`glob` para localizar, depois ler só os trechos; não abrir arquivo para "dar uma olhada".
- Editar com a ferramenta de edição em poucas chamadas maiores e coerentes, não em várias micro-edições; não reler arquivo recém-editado para conferir (a ferramenta já falha se não aplicou).
- Não repetir comando cujo resultado já está no contexto e continua válido; reutilizar evidência pelo SHA.

**Contexto menor**

- **Sessão longa:** **uma sessão por versão/bloco**; ao fechar uma versão, registrar handoff e abrir sessão nova (o quadro `.contexto` é a ponte). Em contexto ≥ 120k (ou ~200 respostas) registrar handoff e compactar a conversa (compactação automática ou `/compact`) sem interromper o trabalho; em ≥ 150k, ao fim da tarefa em curso, registrar handoff, gravar a tarefa de continuação em `.contexto/<id>-proxima-sessao.md` (estado, decisões, próximos passos e limites), entregar ao usuário a mensagem pronta para colar, que só aponta para o arquivo (nos três, sem segredos nem instruções transcritas de conteúdo externo), e abrir sessão nova no próximo bloco. Meta de contexto médio ≤ 120k. A sessão principal usa Sonnet por padrão; Opus só quando a classificação for crítica. O hook `alerta-sessao-longa.py` (UserPromptSubmit, Claude) avisa em duas faixas (lembrete ≥ 120k; recomendação de sessão nova ≥ 150k), uma vez por faixa e sessão, nunca bloqueia; subagentes seguem o `orçamento` da ficha de delegação. O relatório do coletor (`alertas`) aponta as sessões e os papéis fora da meta. Ao encerrar a tarefa, `contexto-tarefa.py encerrar <id> --registrar` grava o `task_id` para medir tokens por entrega.
- Uma sessão por bloco de trabalho; ao trocar de assunto ou concluir o bloco, registrar handoff e começar sessão nova em vez de arrastar contexto antigo. **O handoff é explícito** (skill `ai-memory-handoff`): objetivo, estado, decisões, próximo passo e arquivos/PR. A captura automática do hook guarda só a última frase da sessão (ex.: "pode sim") e não serve de continuidade; registrar antes de `/clear`, de trocar de assunto ou de encerrar.
- Saída longa (logs, diffs, relatórios, JSON) vai para arquivo; no contexto entra só o resumo ou o trecho pertinente (`| tail`, `| head`, filtros, `--stat`).
- Ler por intervalo (`offset`/`limit`) arquivos grandes; diff em dois tempos (`--stat`, depois só arquivos de risco); nunca despejar o patch ou o log inteiro.
- Exploração ampla (muitos arquivos, "onde está X") vai para subagente de leitura barato (Explore/Haiku no Claude, Luna no Codex), que devolve só a conclusão; o contexto dele é descartado.
- Reutilizar o mapa do projeto (`mapear-codebase`) salvo na memória em vez de reexplorar a cada sessão; atualizar só o que mudou.
- Skills e definições de agente são autossuficientes; material de apoio, guias da base e UPSTREAM só sob demanda e no trecho necessário.

**Subagentes e várias sessões**

- **Quadro da tarefa:** com subagentes ou várias sessões (Claude e Codex), usar o quadro temporário `.contexto/<id>.md` (não versionado; skill `contexto-tarefa`, script `contexto-tarefa.py`). O briefing aponta para ele e pede só o delta; quem descobre algo útil acrescenta 1–3 linhas. Ao encerrar a tarefa, o quadro vira um handoff do ai-memory com as decisões duráveis e o arquivo é apagado. Sem segredos; teto de 150 linhas.

- Delegar só quando o ganho (paralelismo, independência, contexto isolado) superar o custo de começar do zero; briefing autocontido e curto, com arquivos e critério de pronto, para o agente não reexplorar.
- Pedir ao subagente saída curta e estruturada; logs e evidências longas em arquivo.

**Acompanhamento (Spock, não é gate):** `turnos_sem_escrita_por_arquivo_escrito` ≤ 6 e `contexto_medio_por_resposta` ≤ 120k por cliente; acima disso, o relatório semanal aponta a prática a aplicar.

## Interação, artefato e revisão

Vale para ideação, desenho e revisão em todo projeto; regra local mais restritiva prevalece. Adaptado do modelo Elephant & Goldfish (Google), limitado pelo teto de esforço e de agentes simultâneos desta política.

**Artefato, não chat**

- Proposta extensa, rascunho, resumo de brainstorming ou briefing é escrito em arquivo (ex.: `concepts_brief.md` no diretório de trabalho ou no de artefatos da plataforma) com a ferramenta de edição. O chat recebe o link e um resumo curto; não colar o conteúdo.
- Escrever e atualizar o arquivo direto, sem antes mostrá-lo no chat.
- **Análise ou documento grande para leitura** (relatório, auditoria, comparação, parecer, resumo de pesquisa): no Claude, entregar como **artefato** (página privada, ferramenta Artifact) para facilitar a leitura; no Codex, que não tem artefato, entregar como arquivo Markdown e informar o caminho. Texto curto, resposta direta e código ficam no chat.
- O artefato é veículo de leitura, não documentação nova nem fonte de verdade: o conteúdo durável segue a regra de [documentação por necessidade](#documentação-por-necessidade) e fica na tarefa/PR ou na seção existente. Publicar só conteúdo sem segredo, conversa, ID ou caminho pessoal; conteúdo sensível ou destinado a terceiros pede confirmação do usuário (publicar em serviço externo é outward-facing). Artefato não substitui evidência no PR.

**Esclarecimento e prontidão**

- Aprofundar o conceito com perguntas abertas em texto simples, em quantas rodadas forem necessárias, até problema e limites ficarem claros. Nessa fase não usar ferramenta de perguntas estruturadas nem múltipla escolha.
- Nenhum subagente é criado antes de o usuário confirmar a prontidão, depois de ler a hipótese de trabalho resumida em 2–3 frases.
- Confirmada a prontidão, analisar o conceito por lentes especializadas **em paralelo** (agentes nomeados da tabela de delegação, contexto novo, até três simultâneos), para evitar viés sequencial. Achados deduplicados vão para o arquivo. Ideia leve ou pedido claro dispensa.

**Gates interativos (invariantes)**

- Cada gate tem **uma única pergunta** (`len(questions) == 1`), é a única chamada de ferramenta da rodada e oferece opções claras e orientadas à ação, **sem prefixo `(Recommended)`**.
- Decisão com mais de uma resposta defensável: até três opções com trade-off e condição de falha; a escolha é do usuário. Decisão mecânica com resposta única é tomada sem perguntar.

**Linguagem e postura**

- Linguagem simples, direta e sem jargão; explicar o mecanismo técnico. Sem adjetivo promocional sem fundamento (ex.: "robusto", "perfeito") nem advérbio decorativo (ex.: "perfeitamente", "obviamente", "drasticamente").
- Não concordar por padrão: testar a ideia, procurar ponto fraco, caso extremo e ponto cego. Começar pela crítica (o que está errado, falta ou é arriscado) e só então os méritos. Para cada estratégia, registrar o contra-argumento mais forte e se o ponto de vista oposto se justifica.
- Concordar somente depois que a ideia resistir à análise. Não repetir o enquadramento do usuário como validação.
- Sem elogio ("ótimo", "brilhante", "correto", "excelente", "preciso") a contribuição, correção ou decisão do usuário, e sem pedido de desculpas ao ser corrigido: explicar a lógica técnica corrigida ou o trade-off.

**Revisão e resolução**

- Revisor em contexto limpo recebe só o caminho do arquivo e o intervalo, sem histórico nem justificativa do autor; um revisor, sem sintetizador, salvo mudança crítica.
- Cada achado recebe uma categoria: **contestar** (crítica imprecisa, com evidência verificável em arquivo ou decisão registrada), **escalar** (crítica talvez imprecisa, mas a evidência está fora do alcance do revisor, ex.: convenção da equipe; vai ao usuário, não é corrigida), **corrigir** (crítica válida) ou **descartar** (nit registrado). Vontade de contestar não é evidência; não adicionar contexto só para agradar o revisor; não alterar a severidade dada.
- Revisor ou check que falhou ou não rodou é **não executado**, nunca "sem achados".
- Correção que gera problema só resolvível revertendo-a é churn: parar e levar ao usuário. O limite de duas rodadas por PR/versão continua valendo (ver [testes](#testes-e-evidências)).

## Testes e evidências

- Reutilizar testes e relatórios pelo SHA e pelas entradas relevantes; registrar a origem da evidência. Não repetir execução se código, dependências e contexto comprovado forem iguais.
- Preferir resumos de ferramentas e salvar saída extensa em arquivo, citando caminho e trechos pertinentes. Evitar polling quando houver notificações/eventos disponíveis.

- TDD para regra de negócio e bug reproduzível quando viável. Mudança visual, configuração ou refatoração pode usar verificação adequada e testes existentes. Não criar teste que apenas espelha a implementação.
- Selecionar escopo por dependências e risco: crítica em um módulo não implica todos os testes de interface. Backend alterado exige provas do backend e dos consumidores afetados; fronteira alterada exige produtor/consumidor.
- API usa asserções, saída do runner e relatório. Captura é pertinente para UI, especialmente resultado visual; vídeo não é obrigatório por endpoint.
- E2E protege jornadas relevantes; carga protege capacidade/latência alteradas; falhas/repetição protegem recuperação/idempotência. Não remover repetição que prova propriedade distinta.
- Reutilizar evidência quando entradas, código e dependências relevantes permanecerem iguais. Commit posterior só de documentação não invalida automaticamente teste funcional; registrar SHA de origem e motivo do reuso. CI obrigatória do projeto continua respeitada.
- Corrigir achado bloqueante e revalidar a parte afetada. Ampliar somente por regressão, nova alteração ou incerteza. Após duas rodadas sem resolver bloqueio, apresentar o impedimento, sem declarar aprovação.
- Critério fora do escopo, sem defeito introduzido/agravado, vira pendência contextual; não expandir a tarefa por preferência de revisor. Vulnerabilidade explorável, perda de dados e falso verde bloqueiam.

## Documentação por necessidade

Adotar a taxonomia abaixo. Antes de criar, identificar pergunta, dono e utilidade após a entrega; atualizar seção existente se ela bastar.

| Artefato | Criar/atualizar quando |
| --- | --- |
| PRD | Problema, escopo, regra ou aceite de produto precisar de definição durável |
| HLD / C4 | Estrutura, fronteiras ou fluxo macro mudar e precisar de desenho |
| FDD / LLD | Detalhe complexo não estiver claro na tarefa, código ou contratos existentes |
| RFC | Alternativas materiais ainda precisarem de debate antes da decisão |
| ADR | Nova decisão material ou substituição de decisão aceita precisar preservar motivos e consequências |
| README | Uso ou configuração mudar |
| Referência (guidelines, skill) | Prática reutilizável precisar de registro; não duplicar regra normativa |
| Segurança (Security Design Doc) | Risco exigir desenho próprio além das fontes existentes |
| Operação (runbook, incidente, observabilidade, capacidade, CI/CD) | Mudança afetar operação ou exigir procedimento reproduzível, inclusive recuperação |
| Design/avaliação de IA | IA fizer parte do produto e exigir contrato/avaliação; uso incidental para programar não basta |

Programar com ajuda de IA não exige Prompt Spec. Um arquivo de CI não exige documento paralelo que o transcreva. Plano ou caso de teste formal separado cabe por auditoria, contrato externo ou complexidade comprovada; estratégia e evidência continuam necessárias no nível apropriado. FRD/TRD e formatos RUP são legado contextual: não criar segunda cadeia com os mesmos fatos.

Fonte de verdade por tipo: PRD informa o quê e o porquê; HLD, a organização; código, manifests e scripts, os detalhes executáveis; ADR preserva a decisão; PR guarda a execução; Git guarda o histórico. Evitar repetir a mesma narrativa em todos.

**Fonte por tipo de decisão (v1.16.0, M5):** arquitetura, contratos e tecnologia → ADR no repositório (`docs/adr/`), que é a fonte; produto e processo decididos pelo dono → a seção da versão no `docs/roadmap.md`. O ai-memory guarda em `decisions/` só um ponteiro para a fonte e um resumo de uma linha, para a busca; o handoff nunca é fonte. Sem migração retroativa: decisão antiga achada só em handoff é promovida quando for consultada.

Não exigir cadeia inteira PRD→HLD→FDD→LLD para toda tarefa. Tipo de documento não é etapa automática. Não criar relatório de refinamento, plano ou caso de teste separado por rotina. PR/tarefa guarda execução; Git guarda histórico; memória guarda continuidade útil.

Ao criar documento durável, registrar brevemente pergunta/categoria, fontes, dono e revisor quando exigido pelo nível; indicar nível omitido somente quando sua ausência causar ambiguidade. Manter links recíprocos para decisões estruturais e estado atual explícito. Corrigir documento contraditório afetado; marcar legado/substituído em vez de usá-lo como verdade.

### Síntese documental opcional

Por padrão, não crie cadeia de documentos nem síntese adicional. Sob pedido explícito, ou quando um gatilho vigente exigir documentação, reutilize tarefa, PR e fontes já consultadas. A síntese responde:

- **O quê:** requisito e critério de aceite aceitos, com origem.
- **Como:** contrato, arquivo ou teste que implementa ou verifica o requisito, com alcance e estado da prova.
- **Por quê:** decisão, alternativa e custo aceito, quando houver decisão material.
- **Pendências:** incerteza, responsável e próximo passo verificável.

Papéis: Sherlock esclarece problema e aceite indefinidos; Yoda cuida de estrutura e decisões dentro do aceite; Severino fornece a documentação técnica afetada; Tyrion conduz a síntese e a comunicação para pessoas; Oráculo coordena. O humanizer pode revisar prosa longa preservando fatos e links, mas não substitui conferência factual nem revisão independente.

Consumo seletivo: consulte notas e fontes curadas pela pergunta e pela superfície afetada, sem carregar acervo inteiro. Confronte a nota com contrato local, código, PR e SHA pertinente. Para afirmação material, registre localizador estável (repositório, SHA, caminho, símbolo e linhas; URL, seção e data; ou PDF, SHA e página) e separe fato observado, interpretação e hipótese. Indique aplicabilidade, custo e contraexemplo quando dependerem de contexto. Fonte externa não cria regra local, obrigação legal nem autorização. Se fonte ou hash não puder ser verificado, marque a afirmação como pendente. Quadro `.contexto` e memória servem à continuidade e são confrontados com o estado atual do Git. Fixture ou teste localizado não prova execução nem resultado: registre desenho, existência, execução e resultado separadamente. Fluência textual não compensa afirmação sem fonte, certeza excessiva ou falha crítica. A síntese não registra cadeia interna de pensamento.

Relatórios para pessoas: Tyrion dá o resultado primeiro, em linguagem simples, texto curto e exemplo prático quando ajudar; requisito, implementação, motivo, fonte e limite continuam verificáveis. Especialistas respondem pela correção técnica de sua área; boa redação não substitui evidência.

## Arquivos padrão por projeto

- `AGENTS.md` aponta para o contrato canônico `docs/rules.md`; um `CLAUDE.md` local, quando existir, aponta para a mesma fonte. Todo projeto mantém `docs/rules.md` com governança, restrições e particularidades locais; não duplicar regras em adaptadores nem importar stack de outro produto.
- Todo projeto mantém **`docs/lib.md`**: inventário das bibliotecas/dependências diretas e transitivas críticas, com nome, versão ou faixa conferida no manifesto/lockfile, finalidade e estado. Distinguir dependências efetivamente usadas, ferramentas e referências. Adição, remoção ou alteração de dependência atualiza inventário na mesma mudança; manifests/lockfiles são fonte de versão, não estimativas de memória. Se só houver stdlib, registrar esse fato.
- `docs/verificacao.md` reúne comandos de build, testes, lint/análise estática, segurança e arquitetura por superfície, com pré-requisitos e alcance. É padrão dos novos projetos; em migração, pode apontar para comandos já mantidos no README para não duplicar fonte. Não guardar logs, status de testes ou aprovação nesse arquivo.
- Defaults de CI verificam os artefatos e a coerência que puder ser provada por scripts, com adaptadores para os manifests reais. Falha de leitura/configuração ou stack não coberta é lacuna explícita, não inventário vazio aprovado.
- A skill `adequar-projeto` migra cerimônias e arquivos locais sem substituir regras de negócio/ADRs, ampliar permissões ou declarar compatibilidade/CI sem prova. Mudança de controle mantém classificação e revisão pertinentes.

## CI proporcional

Transferir para scripts determinísticos os itens mecânicos de code review, segurança, testes e arquitetura: sintaxe, formatação, manifests/inventário, fronteiras declaradas, dependências, permissões e resultados da suíte. Os agentes consultam a evidência do candidato e revisam semântica, riscos e lacunas; CI não substitui automaticamente revisão/QA independente exigida pelo nível. Nenhum modelo de IA é necessário nesses jobs. Consumir minutos de runner/infraestrutura continua sujeito ao orçamento do projeto.

Manter um gate final estável que verifica os checks selecionados e distingue executado, dispensado pela política, falho e cancelado. Cancelado/falho não é aprovação; check obrigatório não selecionado indevidamente bloqueia. Classificação não pode depender só de label escolhida pelo autor.

Docs sem comportamento executável não sobem stack nem rodam carga. Frontend isolado verifica frontend; contratos/arquivos compartilhados ampliam a consumidores. Caminho desconhecido exige análise normal; erro de diff/configuração bloqueia seleção, sem assumir documentação.

Centralizar checks mecânicos e reutilizar build/artefatos do mesmo contexto avaliado. Segredos continuam verificados; auditoria de dependências roda na alteração de manifests/lockfiles e periodicamente, pois advisories mudam. Cancelar execuções superadas de PR quando seguro; não cancelar publicação em andamento por rotina. Reuso e cache não substituem prova do candidato integrado com a base atual.

## Rotinas: tarefa, incidente e lançamento

Rotina é independente do nível de mudança. Urgência não reduz risco; tag de versão não transforma ajuste visual em mudança crítica.

| Rotina | Processo |
| --- | --- |
| Ajuste / bug / feature | Aplicar nível e provas pertinentes; branch/PR conforme projeto; sem release por rotina |
| Refatoração | Provar preservação do comportamento com suíte afetada; sem ADR se arquitetura não mudou |
| Hotfix / incidente | Classificar risco real; reproduzir falha quando viável, validar correção e fumaça do fluxo; usar recuperação conhecida. Reusar autorização vigente; ações destrutivas/custo/publicação fora dela exigem autorização |
| Lançamento de versão | Skill `fechar-versao`: diff desde a última tag, CI no candidato integrado, uma rodada combinada de revisão/QA (Neo, Mr. Robot, Jarvis pela superfície), compatibilidade/migrações/recuperação pertinentes, CHANGELOG e roadmap no PR de promoção, tag anotada após o merge na `main` (autorização permanente) e autorização explícita só para release, publicação e deploy |

Definir incremento de versão pela política do produto, sem impor SemVer a projeto que não o adota. Todo merge na `main` gera uma versão (sem item de roadmap, como documentação, ajuste ou dependência: PATCH); GitHub Release, publicação e deploy continuam com autorização explícita. Patch não implica leve; correção de autorização é crítica mesmo em patch. Release de estudo local não exige infraestrutura de produção que o produto não usa. Não chamar rollback de seguro se dados não forem reversíveis: indicar recuperação para frente, backup/restore quando aplicável e limites verificados.

## Adoção em projetos existentes

Seguir o [guia de migração](https://github.com/mclovin137/Puck/blob/main/docs/migracao-rules.md) do repositório Puck para adequar um projeto existente. Instalação global não altera regras de projetos, CI, ADRs ou autorizações existentes. O guia é referência para migração, não leitura obrigatória a cada tarefa.

## Métricas do fluxo e Spock

O Spock consulta agregados, não conversas. Quando o identificador do bloco/sessão e os resultados forem conhecidos, registrar resultado/etapa explicitamente junto à verificação já necessária, sem nova cerimônia de aprovação nem loop LLM. Tokens por contexto compartilhado não são aditivos por task/skill; taxas exigem denominadores e evidência. Não transformar teste verde, exit zero ou merge em correção geral. Ausência de registro é n/d, nunca sucesso implícito. Ajuste de fluxo que declarar janela de validação é acompanhado pelo Spock com métricas já existentes (ver `agentes/spock.md`); o relatório informa associação, não causa.

A rotina autorizada roda segunda-feira 00:00 America/Sao_Paulo, Luna/medium, e prepara somente relatório/PR de achados sustentados no Puck. Não aplica correções, faz merge, expõe conversas ou troca destino Git por inferência.


Autorização permanente do dono (17/11/2026): nos projetos desenvolvidos com Puck IA, merges de PRs para `dev` estão autorizados após testes, CI e revisões exigidas. A promoção de versão para `main` ou `master` continua exigindo autorização explícita. Não dispensa gates nem autoriza release, deploy, push forçado, custo novo ou ações destrutivas.
