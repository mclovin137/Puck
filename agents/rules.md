# Política de trabalho proporcional

Fonte canônica global de níveis, aceite, testes, documentação e liberação. O [AGENTS.md](AGENTS.md) é a entrada; skills e papéis aplicam esta política sem redefini-la. Regras locais explícitas prevalecem até serem alteradas no próprio projeto. Não alegar que instalar esta configuração flexibilizou um `docs/rules.md` local mais restritivo.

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
| Leve | Mudança local, reversível, sem alterar regra sensível, contrato, persistência ou autorização; inclui texto, estilo e comportamento simples de apresentação | Resultado observável curto; diff e verificação pertinente (visual, sintaxe, links ou teste existente); teste novo só se proteger falha plausível | Sem especialista obrigatório; autor verifica e descreve o resultado, sem alegar aprovação independente |
| Normal | Comportamento localizado, correção ou refatoração dentro de contratos existentes, manutenção de dependência sem quebra conhecida | Sucesso, erro/borda aplicáveis e regressão afetada; testes do módulo e integração quando cruzar fronteira | Uma revisão independente por agente competente; especialistas adicionais só por gatilho |
| Crítica | Integridade financeira/dados, autorização, migração de dados, contrato entre serviços, quebra de compatibilidade, mudança difícil de reverter ou redução dos controles de validação | Invariantes e negativos pertinentes; concorrência, idempotência, migração e recuperação quando aplicáveis; provas integradas das fronteiras afetadas | Revisão e QA independentes entre si e do implementador; Neo quando segurança ou controles forem afetados; Jarvis quando houver operação |

Exemplos: cor do botão Cancelar = leve; habilitação por estado já contratado = normal; liberação de reserva ao cancelar = crítica. Nome de arquivo não prova ausência de risco: regra crítica dentro de um componente visual continua crítica. Mudança de autorização em Markdown também é crítica.

Uma dependência não implica crítica automaticamente; avaliar privilégios, origem, vulnerabilidade e compatibilidade. Migração de dados começa crítica. Mudança de pipeline exige revisão da superfície de permissões e da capacidade de detectar falhas.

## Esforço, modelos e custo

- Esforços permitidos nesta configuração: `low` e `medium`; `medium` é o teto. Use `low` para tarefas mecânicas quando a ferramenta permitir e a qualidade esperada não cair. Não aumente a configuração global medium por rotina.
- Claude: Severino usa Sonnet em medium para implementação; agentes próprios ficam em no máximo medium. Opus fica reservado a Yoda e Neo em análise arquitetural ou de segurança difícil. QA, Leonardo da Vinci, Jarvis, Sherlock e Zima Blue usam Sonnet em medium quando acionados.
- Codex: Severino usa Luna em medium; especialistas usam Sol em medium. Manter essa escolha proporcional à tarefa.
- Escolha modelo e esforço no começo de cada bloco de trabalho, pelo risco e pela competência. Evite repetir decisões de configuração durante fatias do mesmo bloco.
- Quando Severino puder implementar, não use worker genérico mais caro. Economia é avaliada por custo observado por tarefa concluída; não há percentual garantido.

## Especialistas e execução

| Especialista | Acionar quando |
| --- | --- |
| Sherlock | Intenção, escopo, prioridade ou critérios de produto indefinidos |
| Zima Blue | Fluxo visual relevante, UX/UI, estados, acessibilidade ou Figma |
| Yoda | Estrutura, fronteiras, contratos, tecnologia ou governança material |
| Patrick Jane | Estratégia incerta, fluxo complexo, invariantes, concorrência ou QA de mudança crítica |
| Neo | Entrada não confiável, autorização, segredos, dependências, hooks, permissões ou redução de checks |
| Jarvis | Ambiente, publicação, recuperação, observabilidade, recursos ou custo |
| Leonardo da Vinci | Diagrama necessário para esclarecer topologia/fluxo; somente níveis apoiados pelas fontes |

Um especialista pode ser o único revisor de uma mudança normal, conforme competência e escopo; não convocar três agentes para preencher uma tabela. Agentes de leitura não implementam. Testes podem ser escritos/executados pelo implementador; QA independente avalia estratégia, suficiência e evidências sem precisar repetir tudo.

Refinar uma vez por bloco com objetivo e aceite comuns; manter o mesmo agente responsável ao longo do bloco quando isso evitar reexplicar contexto; complementar somente com mudança material de risco/escopo. Planejar por resultado verificável quando houver dependências ou vários passos; não exigir microtarefas cronometradas, commit por passo ou arquivo de plano. Pedido claro e local segue direto.

A sessão principal pode implementar em qualquer nível dentro do escopo autorizado; revisão independente permanece quando exigida. Quando projeto exigir delegação, respeitar a regra local. Sem agente disponível, registrar revisão pendente e preparar PR; não simular consenso nem declarar pronto para merge.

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
| Lançamento de versão | Consolidar PRs e critérios de versão, compatibilidade, migrações e recuperação pertinentes; validar candidato integrado e fluxos principais; notas de versão curtas, riscos/limites reais e autorização antes de publicar |

Definir incremento de versão pela política do produto, sem impor SemVer a projeto que não o adota. Documentação isolada não exige tag/release. Patch não implica leve; correção de autorização é crítica mesmo em patch. Release de estudo local não exige infraestrutura de produção que o produto não usa. Não chamar rollback de seguro se dados não forem reversíveis: indicar recuperação para frente, backup/restore quando aplicável e limites verificados.

## Adoção em projetos existentes

Seguir [migração de regras](https://github.com/mclovin137/config-ia/blob/main/docs/migracao-rules.md) no repositório config-ia para adaptar Minerva/Prospero. Instalação global não altera regras de projetos, CI, ADRs ou autorizações existentes. O guia é referência para migração, não leitura obrigatória a cada tarefa.

## Métricas do fluxo e Ultron

O Ultron consulta agregados, não conversas. Quando o identificador do bloco/sessão e os resultados forem conhecidos, registrar resultado/etapa explicitamente junto à verificação já necessária, sem nova cerimônia de aprovação nem loop LLM. Tokens por contexto compartilhado não são aditivos por task/skill; taxas exigem denominadores e evidência. Não transformar teste verde, exit zero ou merge em correção geral. Ausência de registro é n/d, nunca sucesso implícito.

A rotina autorizada roda segunda-feira 00:00 America/Sao_Paulo, Luna/medium, e prepara somente relatório/PR de achados sustentados no config-ia. Não aplica correções, faz merge, expõe conversas ou troca destino Git por inferência.
