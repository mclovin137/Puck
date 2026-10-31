# Migração das regras de projeto

Aplicação proposta da [política global](../agents/rules.md). Dono da política: usuário; manutenção: Oráculo/implementador; revisão: independente conforme o risco. Este guia serve à migração, não é checklist obrigatório a cada tarefa.

Fontes: [rules do Minerva](https://github.com/Cris042/Minerva/blob/76a991d7296cddba5e595a07e9b3b6f8da581b78/docs/rules.md), [playbook documental](../agents/referencias/playbook-documentacao.md) e [rules do Prospero](https://github.com/Cris042/Prospero/blob/main/docs/rules.md). Este PR modifica apenas config-ia. Não altera Minerva/Prospero, ADRs locais, CI consumidora nem proteção de branch.

## Destino das 12 regras de ferro do Minerva

| Regra atual | Destino recomendado | O que preservar ou substituir |
| --- | --- | --- |
| 1. Multiagente e independente de ferramenta | Manter definição neutra; delegação por nível/gatilho | Uma fonte canônica e adaptadores finos; múltiplos agentes deixam de ser requisito de toda tarefa |
| 2. pt-BR | Manter como preferência global | Não impede identificadores/saídas de ferramentas no idioma original |
| 3. Obsidian oficial | Opcional por projeto | Escolher fonte documental única; memória/histórico não substituem contrato; sem espelho obrigatório em todo projeto |
| 4. Três responsabilidades | Manter independência da revisão; flexibilizar execução | Sessão principal pode implementar; jamais chamar autoinspeção de revisão independente |
| 5. Custo zero | Manter como restrição explicitamente adotada pelo projeto | Custo novo exige decisão; ferramentas de IA já contratadas não viram custo novo do produto |
| 6. Aplicação publicada no primeiro entregável | Opcional por objetivo do produto | Publicar cedo quando útil; estudo local não precisa adotar deploy desde o primeiro commit |
| 7. DDD e integração em todo endpoint | Separar arquitetura local de exigência de testes | Contrato/resultado de API alterado exige prova de integração pertinente; DDD segue arquitetura aceita, sem obrigar camadas/documentos novos por ajuste |
| 8. Exatamente dois pipelines | Substituir por garantias/checks proporcionais | Quantidade de YAMLs não define qualidade; usar seleção e gate final coerente |
| 9. Exceção enxuta só com autorização a cada ajuste | Substituir pelos três níveis | Leve segue automaticamente no escopo autorizado; urgência não reduz risco nem autoriza publicação/destruição |
| 10. Conflito material volta ao usuário | Manter para decisão real | Resolver precedência explícita e escolhas rotineiras sem reconfirmação; escalar conflito material de escopo, integridade, arquitetura ou autorização |
| 11. Design system | Manter resultado e convenções existentes | Layout novo pode pedir direção visual; typo/cor não exige ADR ou desenho completo |
| 12. Responsividade | Manter resultado nas superfícies afetadas | Validar larguras/interações pertinentes; não repetir suíte visual de todo o produto por ajuste local |

Proibir segredos, perda de integridade e aprovação falsa continua obrigatório em qualquer nível. Tornar Obsidian opcional significa alterar o contrato do projeto que o exige; não ignorar pendência vencida silenciosamente.

## Regras específicas do Prospero

| Seção/cláusula atual | Ação na migração local | Alcance |
| --- | --- | --- |
| Autoridade, evidência e memória auxiliar | Manter | Sem aprovação inventada; arquivos atuais prevalecem sobre memória |
| Serviços, bancos separados, eventos, outbox, SAGA, idempotência e dinheiro sem double | Manter como contrato arquitetural/negocial | Nível leve não permite violar; mudança dessas garantias é crítica e pode exigir ADR |
| DDD/Object Calisthenics, REST→Actor, DTOs e códigos HTTP | Manter decisões aceitas; exemplos detalhados no playbook | Aplicar na superfície afetada, sem releitura/auditoria integral a cada task |
| LIKE/ILIKE e planos SQL | Manter contrato existente até revisão própria | Não transformar integridade/SQL parametrizado em opcional; eventual flexibilização de busca requer análise separada e decisão local |
| Validação, autorização, segredos e exposição em logs | Manter obrigatório | Testes proporcionais à superfície; Neo por gatilho |
| Planilhas ADR-004 | Manter elegibilidade; executar cenários afetados | Sem planilha nova por endpoint apenas tocado; mudar a decisão exige emenda da ADR no próprio Prospero |
| Comandos verify/Angular/Playwright | Selecionar por módulo, dependências e risco | Docs não sobem stack; contratos ampliam para produtores/consumidores |
| Cinco perspectivas em todo refinamento | Substituir por níveis e especialistas por gatilho | Brief por bloco; sem cinco pareceres por tarefa |
| Trio em toda entrega | Substituir por revisão normal ou validação crítica | Leve: verificação pertinente; normal: um revisor; crítica: revisão+QA independentes, segurança/operação por superfície |
| Branch/PR por tarefa e conclusão só após merge | Manter branch/PR; permitir PR por entrega coesa | Distinguir implementado, verificado, em revisão e integrado; PR aberto pode estar pendente, sem alegar integração |
| Três gates completos em todo merge | Substituir por seleção com gate final | Exige alterar workflows/scripts e regras juntos; não dispensar gate vigente só com a configuração global |
| Runner isolado, menor privilégio, actions fixadas e limpeza restrita | Manter | São garantias de segurança, não cerimônia dispensável |
| Restore, carga, RNFs e telemetria | Acionar por impacto e fechamento de versão pertinente | Não repetir ensaio de capacidade para botão; não apagar provas de recuperação/idempotência |
| Documentação e aderência | Manter necessidade/atualidade; retirar cadeia e registro de dispensa universais | Atualizar fontes afetadas; consultar playbook seletivamente |
| Memória em toda abertura/fechamento | Contexto útil em trabalho não trivial e retomada | Indisponibilidade declarada não bloqueia trabalho independente; sem duplicar execução em arquivos paralelos |

## Texto para adotar no rules.md local

Adaptar os links ao repositório; adotar os parágrafos abaixo somente por mudança explícita do contrato local.

> Classificar cada mudança como leve, normal ou crítica pelo impacto e reversibilidade. O Oráculo propõe o nível, o classificador calcula pisos determinísticos e o maior rigor prevalece. Registrar nível/motivo e verificações na tarefa ou PR; revisar classificação no diff final.
>
> Mudança leve exige verificação pertinente e dispensa especialistas. Normal exige uma revisão independente. Crítica exige revisão e QA independentes, com segurança/operação pelos gatilhos. Contratos, integridade, autorização, evidência verdadeira e autorizações de publicação/destruição continuam obrigatórios.
>
> Refinar e planejar por bloco quando necessário. Criar documentos somente para pergunta real e utilidade durável; preferir atualizar seção existente. PRD, HLD, FDD, LLD, RFC e ADR não formam cadeia obrigatória por tarefa.
>
> CI executa checks selecionados por risco, arquivos e dependências; falha na classificação bloqueia seleção. Gate final confirma os checks exigidos. Evidência válida pode ser reutilizada no escopo comprovado, sem dispensar prova do candidato integrado.
>
> Ajuste, refatoração e incidente usam o risco real. Lançamento de versão é rotina própria: candidato integrado, critérios da versão, compatibilidade, migração/recuperação pertinentes, notas curtas e autorização antes de tag/release/publicação.

## Ordem de adoção e verificação

1. Alterar juntos `AGENTS.md`, `docs/rules.md` e skills locais que impõem o fluxo antigo. Manter ADRs aceitas até alteração própria.
2. Mapear áreas e consumidores no classificador do projeto; regras locais só acrescentam pisos. Validar renomeações, exclusões, desconhecidos e erro de diff.
3. Integrar seleção na CI em modo observação; comparar o conjunto escolhido com o obrigatório antes de dispensar jobs.
4. Habilitar seleção com gate final que falha se check exigido falhou, foi cancelado ou não executou. Revisar também promoção com base atualizada.
5. Medir tempo de feedback e regressões; corrigir lacunas por risco observado, sem restaurar trio universal por qualquer incidente.

## Rotina de lançamento

Separar criticidade da mudança, rotina de liberação e numeração da versão. Um patch de autorização é crítico; uma versão com texto corrigido pode conter só mudanças leves.

- Reunir PRs integrados e critérios realmente incluídos na versão.
- Executar regressão integrada das jornadas principais e provas ampliadas dos riscos alterados. Carga quando houver meta/alteração de capacidade; falhas quando houver recuperação alterada.
- Conferir compatibilidade, migrações e recuperação; declarar limites, sem prometer rollback destrutivo seguro.
- Atualizar notas da versão/uso quando necessário; sem novo PRD/HLD/ADR por número de versão.
- Registrar candidato/artefato e autorização. Não gerar release/tag só por merge ou atualização documental.
