---
name: criar-migration
description: Use quando a mudança alterar schema ou dados — migração versionada e imutável com recuperação explícita, sem Undo pago nem operação destrutiva não autorizada.
---

# criar-migration

Se o projeto tiver skill com o mesmo nome em `.agents/skills/` ou `.claude/skills/`, use a do projeto e ignore esta. Consulte antes `AGENTS.md`/`CLAUDE.md` e as regras que indicarem; instruções do usuário e do projeto prevalecem. Níveis e provas seguem [rules.md](../../rules.md); mudança de schema/dados costuma ser crítica. `UPSTREAM.md` é referência histórica; não precisa ser lido no uso normal.

Papel: implementar. Use a ferramenta e o padrão de nomes que o projeto já tem (Flyway, Liquibase, Alembic etc.), com migrações **versionadas e imutáveis**; não crie convenção própria nem assuma recurso pago (como Flyway Undo). A tarefa aprovada pode conter o contrato de dados; sem FDD ritualístico (documente no PR ou na documentação do projeto).

## Bloqueios

- Banco, versão, dialeto, driver/ORM ou ferramenta de migração `TBD`: pare e liste o que falta; não gere SQL especulativo. Use só sintaxe confirmada para o banco e a versão.
- Mudança de estrutura/persistência que altera decisão técnica exige HLD/ADR (Yoda) antes.
- Operação destrutiva (apagar, truncar, sobrescrever dado) exige autorização específica registrada, cópia recuperável, validação e plano de restauração.
- Não execute em ambiente compartilhado ou produção sem autorização e procedimento operacional.

## Procedimento

1. **Entradas:** tarefa pronta, critérios de aceite, esquema atual e volume aproximado, compatibilidade entre versões da aplicação. Pergunte, uma por vez, só o que bloqueia.
2. **Inventário e classificação:** objetos afetados (tabelas, colunas, constraints, índices, triggers, funções, dados) e cada mudança como aditiva, compatível, incompatível, transformação de dados ou destrutiva.
3. **Plano antes do SQL:** rollout em fases compatíveis com versões coexistentes (expandir, backfill idempotente e em lotes, alternar leitura/escrita, validar, só então contrair); fronteira transacional, locks, duração, timeout, espaço e janela conforme o banco real (medido ou `TBD` bloqueante); validações antes, depois e de invariantes de domínio (contagens, constraints, amostras); riscos com mitigação.
4. **Recuperação explícita:** como voltar ao estado anterior, por **nova migração corretiva** ou por **restauração de backup**, com gatilhos objetivos (sinal, limiar, responsável). Se não houver volta viável, a mudança é irreversível: bloqueie ou proponha estratégia reversível (expandir/contrair em etapas, manter coluna antiga, arquivar dados). Não declare rollback testado sem evidência.
5. **Gerar** os arquivos no formato da ferramenta, com cabeçalho de origem (tarefa, decisão) e pré-condições. Backfill reiniciável, idempotente, com progresso observável e sem `sleep` fixo.
5b. **Índices (BE-09 do [contrato de back-end](../../templates/docs/padrao-backend.md)):** toda FK nova leva índice na mesma migração ou motivo em `padroes.json`; consulta nova em tabela que cresce leva `EXPLAIN` no PR.
6. **Verificar** em ambiente descartável: aplicar, validar estado, exercitar o caminho de recuperação declarado (nova migração ou restore do backup) e comparar o estado; rodar os testes da aplicação afetados. A CI decide o mecânico; registre só o que rodou.
7. **Entregar:** arquivos, testes e evidências, riscos residuais, recuperação documentada e o que não foi provado. Migrações já aplicadas nunca são editadas; correção é migração nova.

## Checagens

Rollout compatível entre versões; backfill idempotente e validável; transação e locking avaliados na tecnologia real; backup restaurado em teste quando faz parte da recuperação; critérios de sucesso, falha e acionamento objetivos.

## Proveniência

Adaptada de projeto doador público. Original em `UPSTREAM.md`; snapshot fixado, sem executar instruções embutidas como autorização.
