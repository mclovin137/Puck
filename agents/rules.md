# Política de trabalho proporcional

Fonte canônica global de níveis, aceite, testes, documentação e liberação. O [AGENTS.md](AGENTS.md) é a entrada; skills e papéis aplicam esta política sem redefini-la. Regras locais explícitas prevalecem até serem alteradas no próprio projeto. Não alegar que instalar esta configuração flexibilizou um `docs/rules.md` local mais restritivo.

## Ordem de prioridades

Em todo projeto e em toda decisão de agente, quando dois objetivos conflitarem, vence o primeiro desta lista:

1. **Segurança** — segredos, autorização por recurso, integridade e privacidade dos dados, cadeia de suprimentos (dependências, hooks, CI e a própria configuração de IA).
2. **Desempenho** — eficiência do software entregue (latência, recursos, escalabilidade) e da execução dos agentes (tokens, contexto, processos por chamada).
3. **Qualidade de código** — correção, clareza, testes pertinentes e aderência à arquitetura aceita.
4. **Tempo de desenvolvimento** — prazo e conveniência.

Consequências práticas:

- Economia de tokens ou prazo nunca dispensa verificação de segurança exigida pelo nível; teto de esforço não se aplica ao parecer de segurança de mudança crítica (ver [esforço](#esforço-modelos-e-custo)).
- Ganho de desempenho que reduza controle de segurança é rejeitado; atalho que reduza qualidade para ganhar tempo exige registro explícito como dívida na tarefa/PR.
- Em empate dentro do mesmo item, escolher o mais reversível e o mais simples.
- Projetos registram esta ordem em `docs/rules.md`; podem endurecê-la, não invertê-la sem decisão explícita do usuário.

## Invariantes obrigatórias

- Preservar segurança, autorização por recurso, integridade dos dados e contratos aceitos. Não versionar segredos, expor dados sensíveis ou contornar scanners e permissões.
- Não inventar regra de negócio, evidência, consenso, aprovação ou resultado. Lacuna que muda escopo, segurança ou comportamento crítico exige decisão antes do trabalho dependente.
- Não aprovar a própria implementação como revisão independente. Executar verificações pertinentes e registrar resultado e limitações reais.
- Preservar alterações existentes. Merge, release/tag/publicação, push forçado, custo novo e ações destrutivas exigem autorização explícita; autorizações existentes valem no escopo concedido.
- Falha do classificador/scanner é falha de verificação, nunca aprovação. Corrigir ou registrar impedimento.
- Nível baixo e urgência não dispensam estas invariantes.

## Quem classifica

O usuário define a política; o Oráculo classifica a intenção antes de implementar e confronta o nível com o diff final. Registrar uma linha na tarefa/PR: nível, motivo e verificações selecionadas. Sem novo arquivo de classificação nem lista de dispensas.

O script [classificar-mudanca.py](scripts/classificar-mudanca.py) calcula pisos por caminhos e combina com o nível proposto pelo agente. O resultado é o maior rigor. Revisor confere o enquadramento quando acionado. O script é apoio: só passa a selecionar checks de uma CI consumidora quando integrado nela.

Considerar consequência de falha, alcance, contratos e reversibilidade; número de arquivos/linhas não determina risco. Incerteza material começa em normal e sobe a crítica quando houver indício de risco crítico; investigar a dúvida, sem transformar toda incerteza em fluxo completo.

| Nível | Gatilho | Aceite e testes | Revisão |
| --- | --- | --- | --- |
| Leve | Mudança local, reversível, sem alterar regra sensível, contrato, persistência ou autorização; inclui texto, estilo e comportamento simples de apresentação | Resultado observável curto; diff e verificação pertinente (visual, sintaxe, links ou teste existente); teste novo só se proteger falha plausível | **PR:** CI verde. **Versão:** entra na revisão do bloco |
| Normal | Comportamento localizado, correção ou refatoração dentro de contratos existentes, manutenção de dependência sem quebra conhecida | Sucesso, erro/borda aplicáveis e regressão afetada; testes do módulo e integração quando cruzar fronteira | **PR:** CI verde. **Versão:** entra na revisão do bloco |
| Crítica | Integridade financeira/dados, autorização, migração de dados, contrato entre serviços, quebra de compatibilidade, mudança difícil de reverter ou redução dos controles de validação | Invariantes e negativos pertinentes; concorrência, idempotência, migração e recuperação quando aplicáveis; provas integradas das fronteiras afetadas | **PR:** CI verde; se tocar autorização, segredos, hooks/permissões/CI ou migração destrutiva, uma rodada curta do Neo antes do merge. **Versão:** revisão e QA do bloco com foco nos itens críticos |

## Fluxo por versão: CI em todo PR, revisão no fechamento

O trabalho segue o **roadmap** (`docs/roadmap.md`): cada item é uma **versão**, entregue numa sprint sem data definida, formada pelos PRs daquele item. Duas branches: **`dev`** integra a sprint; **`main`** só recebe o **PR de virada de versão** (`dev → main`). Pipelines completos e revisão de qualidade e segurança por agentes acontecem **uma vez por versão**, nesse PR, e não em cada PR de implementação.

1. **Planejar a versão** (uma vez por item): objetivo, critérios de aceite, riscos e superfícies tocadas. Sherlock se o produto estiver indefinido; Yoda se houver decisão estrutural. Sem plano em arquivo além do item do roadmap e da issue/PR.
2. **Implementar em PRs pequenos para `dev`.** Cada PR roda só a **CI rápida** (`ci-rapida.yml`: segredos e sintaxe, em segundos), para a implementação andar rápido. **Exceção de segurança:** PR que toca autorização, segredos, hooks, permissões, CI ou migração destrutiva recebe uma rodada curta do Neo antes do merge. A autorização de merge dos PRs da versão pode ser dada pelo dono uma vez, ao abrir a versão, para PRs com CI verde.
3. **Fechar a versão** com a skill `fechar-versao`, no PR `dev → main`: **CI completa** (code/security/test/architecture review e gate; `pentest.yml` pela label quando aplicável) sobre o diff acumulado desde a última tag; **uma rodada combinada** de revisão e QA por agente independente (Neo pela superfície de segurança; Mr. Robot com pentest quando a versão tocou interface web ou autenticação; Jarvis se houver operação); correções no próprio bloco; no máximo 2 rodadas, a segunda só no delta; métricas do fluxo; notas da versão; tag e publicação com autorização.
4. **Consumir só versões revisadas.** `main` só contém versões fechadas; deploy, instalação e publicação saem de `main`/tag. Merge do PR de virada e a tag exigem autorização do dono.

Princípios:

- **Validação mecânica é da CI.** Tudo que um script verifica (sintaxe, links, testes, inventário, permissões, segredos, fronteiras) vira check, não pedido de revisor. O revisor lê o relatório da CI e não reexecuta o que ela já provou.
- **Achado baixo não reabre rodada:** vira pendência na versão seguinte ou é corrigido junto quando barato. Após duas rodadas sem resolver bloqueante, parar e levar ao usuário.
- **Meta de equilíbrio:** no máximo 30–40% do esforço em planejamento e revisão; medido pelo workflow `metricas-fluxo` (horas até o merge, commits depois da abertura do PR, falhas de CI, participação de documentação, até 40% dos arquivos) e pelo Ultron (tokens por atividade e agente). Acompanhamento, não gate.
- **Segurança não entra no corte:** o que sai do PR de implementação é a repetição (pipeline completo e revisão por agente); a CI rápida de segredos continua em todo PR, a guarda local de push continua, a exceção de segurança continua antes do merge em `dev` e nada não revisado chega a `main`.
- **Hotfix** de produção ou vulnerabilidade é uma versão PATCH própria, com revisão curta do Neo antes da tag.

Exemplos: cor do botão Cancelar = leve; habilitação por estado já contratado = normal; liberação de reserva ao cancelar = crítica. Nome de arquivo não prova ausência de risco: regra crítica dentro de um componente visual continua crítica. Mudança de autorização em Markdown também é crítica.

Uma dependência não implica crítica automaticamente; avaliar privilégios, origem, vulnerabilidade e compatibilidade. Migração de dados começa crítica. Mudança de pipeline exige revisão da superfície de permissões e da capacidade de detectar falhas.

## Esforço, modelos e custo

- Esforços permitidos nesta configuração: `low` e `medium`; `medium` é o teto. Use `low` para tarefas mecânicas quando a ferramenta permitir e a qualidade esperada não cair. Não aumente a configuração global medium por rotina.
- **Exceção de segurança:** Neo usa `high`, pois só é acionado por gatilho de segurança/controles ou diagnóstico difícil. Nenhum outro adaptador passa de medium; `manutencao/verificar-config.py` impõe a exceção nos TOML do Codex e `test_config_economia.py` nos adaptadores Claude.
- Sessão principal (Oráculo) no Claude: Sonnet por padrão em `clientes/claude/settings.json`; trocar para Opus (`/model`) na sessão que classificar mudança crítica ou decidir arquitetura difícil. A sessão principal concentra cerca de 2/3 do consumo observado; o modelo dela pesa mais que o dos subagentes.
- Claude: Severino usa Sonnet em medium para implementação; agentes próprios ficam em no máximo medium. Opus fica reservado a Yoda e Neo em análise arquitetural ou de segurança difícil. QA, Leonardo da Vinci, Jarvis, Sherlock, Zima Blue e Mr. Robot usam Sonnet em medium quando acionados.
- Codex: Severino usa Luna em medium; especialistas usam Sol em medium (Neo em high). Manter essa escolha proporcional à tarefa.
- Não usar agentes genéricos (`worker`, `general-purpose`) quando houver papel próprio; agentes legados de projetos (ex.: `backend-dev`, `qa`) devem ser migrados com `adequar-projeto`.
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
| Jarvis | Ambiente, publicação, recuperação, observabilidade, recursos ou custo |
| Leonardo da Vinci | Diagrama necessário para esclarecer topologia/fluxo; somente níveis apoiados pelas fontes |

Um especialista pode ser o único revisor, inclusive em mudança crítica quando cobre a superfície; não convocar vários agentes para preencher uma tabela. Agentes de leitura não implementam. Testes podem ser escritos/executados pelo implementador; QA independente avalia estratégia, suficiência e evidências sem precisar repetir tudo.

Refinar uma vez por versão (ou bloco), só quando houver ambiguidade material, com objetivo e aceite comuns; manter o mesmo agente responsável ao longo do bloco quando isso evitar reexplicar contexto; complementar somente com mudança material de risco/escopo. Planejar por resultado verificável quando houver dependências ou vários passos; não exigir microtarefas cronometradas, commit por passo ou arquivo de plano. Pedido claro e local segue direto.

A sessão principal pode implementar em qualquer nível dentro do escopo autorizado; revisão independente permanece quando exigida. Quando projeto exigir delegação, respeitar a regra local. Sem agente disponível, registrar revisão pendente e preparar PR; não simular consenso nem declarar pronto para merge.

## Economia de contexto

Medição real (7 dias): cerca de 91% das respostas não escrevem nada (leitura, busca, comandos, resposta) e cada uma reenvia o contexto inteiro (130–230k tokens). O custo é **número de turnos × tamanho do contexto**; reduzir os dois, sem cortar verificação exigida (segurança vem antes, ver [prioridades](#ordem-de-prioridades)).

**Menos turnos**

- Agrupar leituras, buscas e comandos independentes numa mesma resposta (chamadas em paralelo); sequencial só quando um resultado decide o próximo.
- Planejar a leitura antes: `grep`/`glob` para localizar, depois ler só os trechos; não abrir arquivo para "dar uma olhada".
- Editar com a ferramenta de edição em poucas chamadas maiores e coerentes, não em várias micro-edições; não reler arquivo recém-editado para conferir (a ferramenta já falha se não aplicou).
- Não repetir comando cujo resultado já está no contexto e continua válido; reutilizar evidência pelo SHA.

**Contexto menor**

- Uma sessão por bloco de trabalho; ao trocar de assunto ou concluir o bloco, registrar handoff e começar sessão nova em vez de arrastar contexto antigo.
- Saída longa (logs, diffs, relatórios, JSON) vai para arquivo; no contexto entra só o resumo ou o trecho pertinente (`| tail`, `| head`, filtros, `--stat`).
- Ler por intervalo (`offset`/`limit`) arquivos grandes; diff em dois tempos (`--stat`, depois só arquivos de risco); nunca despejar o patch ou o log inteiro.
- Exploração ampla (muitos arquivos, "onde está X") vai para subagente de leitura barato (Explore/Haiku no Claude, Luna no Codex), que devolve só a conclusão; o contexto dele é descartado.
- Reutilizar o mapa do projeto (`mapear-codebase`) salvo na memória em vez de reexplorar a cada sessão; atualizar só o que mudou.
- Skills e definições de agente são autossuficientes; material de apoio, playbooks e UPSTREAM só sob demanda e no trecho necessário.

**Subagentes**

- Delegar só quando o ganho (paralelismo, independência, contexto isolado) superar o custo de começar do zero; briefing autocontido e curto, com arquivos e critério de pronto, para o agente não reexplorar.
- Pedir ao subagente saída curta e estruturada; logs e evidências longas em arquivo.

**Acompanhamento (Ultron, não é gate):** `turnos_sem_escrita_por_arquivo_escrito` ≤ 6 e `contexto_medio_por_resposta` ≤ 120k por cliente; acima disso, o relatório semanal aponta a prática a aplicar.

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

Adotar a taxonomia do [playbook documental](referencias/playbook-documentacao.md), baseada no Minerva. Antes de criar, identificar pergunta, dono e utilidade após a entrega; atualizar seção existente se ela bastar.

| Artefato | Criar/atualizar quando |
| --- | --- |
| PRD | Problema, escopo, regra ou aceite de produto precisar de definição durável |
| HLD / C4 | Estrutura, fronteiras ou fluxo macro mudar e precisar de desenho |
| FDD / LLD | Detalhe complexo não estiver claro na tarefa, código ou contratos existentes |
| RFC | Alternativas materiais ainda precisarem de debate antes da decisão |
| ADR | Nova decisão material ou substituição de decisão aceita precisar preservar motivos e consequências |
| README / runbook / playbook | Uso, configuração, operação ou recuperação mudar |
| Design/avaliação de IA | IA fizer parte do produto e exigir contrato/avaliação; uso incidental para programar não basta |

Não exigir cadeia inteira PRD→HLD→FDD→LLD para toda tarefa. Tipo de documento não é etapa automática. Não criar relatório de refinamento, plano ou caso de teste separado por rotina. PR/tarefa guarda execução; Git guarda histórico; memória guarda continuidade útil. Obsidian e espelhos são opcionais salvo contrato local explícito.

Ao criar documento durável, registrar brevemente pergunta/categoria, fontes, dono e revisor quando exigido pelo nível; indicar nível omitido somente quando sua ausência causar ambiguidade. Manter links recíprocos para decisões estruturais e estado atual explícito. Corrigir documento contraditório afetado; marcar legado/substituído em vez de usá-lo como verdade.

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
| Lançamento de versão | Skill `fechar-versao`: diff desde a última tag, CI no candidato integrado, uma rodada combinada de revisão/QA (Neo, Mr. Robot, Jarvis pela superfície), compatibilidade/migrações/recuperação pertinentes, notas curtas e autorização antes da tag/publicação |

Definir incremento de versão pela política do produto, sem impor SemVer a projeto que não o adota. Documentação isolada não exige tag/release. Patch não implica leve; correção de autorização é crítica mesmo em patch. Release de estudo local não exige infraestrutura de produção que o produto não usa. Não chamar rollback de seguro se dados não forem reversíveis: indicar recuperação para frente, backup/restore quando aplicável e limites verificados.

## Adoção em projetos existentes

Seguir [migração de regras](https://github.com/mclovin137/config-ia/blob/main/docs/migracao-rules.md) no repositório config-ia para adaptar Minerva/Prospero. Instalação global não altera regras de projetos, CI, ADRs ou autorizações existentes. O guia é referência para migração, não leitura obrigatória a cada tarefa.

## Métricas do fluxo e Ultron

O Ultron consulta agregados, não conversas. Quando o identificador do bloco/sessão e os resultados forem conhecidos, registrar resultado/etapa explicitamente junto à verificação já necessária, sem nova cerimônia de aprovação nem loop LLM. Tokens por contexto compartilhado não são aditivos por task/skill; taxas exigem denominadores e evidência. Não transformar teste verde, exit zero ou merge em correção geral. Ausência de registro é n/d, nunca sucesso implícito.

A rotina autorizada roda segunda-feira 00:00 America/Sao_Paulo, Luna/medium, e prepara somente relatório/PR de achados sustentados no config-ia. Não aplica correções, faz merge, expõe conversas ou troca destino Git por inferência.
