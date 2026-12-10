# Migração das regras de projeto

Guia geral para levar qualquer projeto à [política global](../agents/rules.md). Dono da política: usuário; manutenção: Oráculo/implementador; revisão independente conforme o risco. Serve à migração, não é checklist obrigatório a cada tarefa. A skill `adequar-projeto` aplica este guia em consumidores existentes. Fonte complementar: [documentação por necessidade](../agents/rules.md#documentação-por-necessidade).

A migração altera somente o projeto-alvo: não mexe em ADRs aceitas, CI consumidora nem proteção de branch sem decisão própria.

## Destino de regras legadas comuns

| Regra legada (padrão frequente) | Destino recomendado | O que preservar ou substituir |
| --- | --- | --- |
| Multiagente e independente de ferramenta | Manter definição neutra; delegação por nível/gatilho | Uma fonte canônica e adaptadores finos; múltiplos agentes deixam de ser requisito de toda tarefa |
| Idioma de documentação | Manter como preferência | Não impede identificadores/saídas de ferramentas no idioma original |
| Base de notas externa obrigatória | Opcional; memória via ai-memory | Escolher fonte documental única; memória/histórico não substituem contrato |
| Três responsabilidades fixas (implementar, revisar, validar) | Manter independência da revisão; flexibilizar execução | Sessão principal pode implementar; autoinspeção não é revisão independente |
| Custo zero | Manter se o projeto adotou | Custo novo exige decisão; ferramentas de IA já contratadas não viram custo do produto |
| Publicar a aplicação no primeiro entregável | Opcional por objetivo do produto | Publicar cedo quando útil |
| Teste de integração em todo endpoint | Separar arquitetura de exigência de teste | Contrato de API alterado exige prova de integração pertinente |
| Número fixo de pipelines | Substituir por checks proporcionais com gate final | Quantidade de YAMLs não define qualidade |
| Exceção enxuta só com autorização a cada ajuste | Substituir pelos três níveis | Leve segue no escopo autorizado; urgência não reduz risco nem autoriza publicação/destruição |
| Conflito material volta ao usuário | Manter para decisão real | Resolver precedência explícita sem reconfirmar; escalar conflito de escopo, integridade, arquitetura ou autorização |
| Design system e responsividade | Manter resultado e convenções | Validar só as superfícies afetadas; typo/cor não exige ADR |

Proibir segredos, perda de integridade e aprovação falsa continua obrigatório em qualquer nível. Tornar uma exigência opcional significa alterar o contrato do projeto que a impõe; não ignorar pendência vencida silenciosamente.

## Cláusulas específicas do projeto

| Cláusula (padrão frequente) | Ação na migração | Alcance |
| --- | --- | --- |
| Autoridade, evidência e memória auxiliar | Manter | Sem aprovação inventada; arquivos atuais prevalecem sobre memória |
| Arquitetura (serviços, eventos, idempotência, dinheiro sem ponto flutuante) | Manter como contrato | Nível leve não permite violar; mudar essas garantias é crítica e pode exigir ADR |
| Padrões de código (camadas, DTOs, códigos HTTP) | Manter decisões aceitas | Aplicar na superfície afetada, sem auditoria integral a cada tarefa |
| Validação, autorização, segredos e logs | Manter obrigatório | Testes proporcionais à superfície; Neo por gatilho |
| Comandos de verificação por stack | Selecionar por módulo, dependências e risco | Contratos ampliam para produtores/consumidores |
| Vários pareceres em todo refinamento | Substituir por níveis e especialistas por gatilho | Brief por bloco |
| Trio de revisão em toda entrega | Substituir por revisão normal ou validação crítica | Leve: verificação pertinente; normal: um revisor; crítica: revisão+QA independentes |
| Branch/PR por tarefa | Manter; permitir PR por entrega coesa | Distinguir implementado, verificado, em revisão e integrado |
| Todos os gates em todo merge | Substituir por seleção com gate final | Alterar workflows, scripts e regras juntos |
| Runner isolado, menor privilégio, Actions fixadas | Manter | Garantias de segurança, não cerimônia |
| Restore, carga e telemetria | Acionar por impacto e fechamento de versão | Não repetir ensaio de capacidade para mudança trivial |
| Documentação em cadeia fixa | Manter necessidade/atualidade; retirar cadeia universal | Atualizar fontes afetadas |
| Memória em toda abertura/fechamento | Contexto útil em trabalho não trivial e retomada | Indisponibilidade declarada não bloqueia trabalho independente |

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
> Ajuste, refatoração e incidente usam o risco real. Lançamento de versão é rotina própria: candidato integrado, critérios da versão, compatibilidade, migração/recuperação pertinentes, notas curtas; a tag sai após todo merge na `main` sem nova autorização, e release, publicação e deploy exigem autorização explícita.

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
- Registrar candidato/artefato e, para release, publicação e deploy, a autorização. Todo merge na `main` gera tag de versão (documentação isolada = PATCH); a tag não equivale a release nem a deploy.
