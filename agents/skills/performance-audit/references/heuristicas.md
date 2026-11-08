# Heurísticas de busca por stack

Buscas para o inventário estático (passo 2). O resultado é **candidato**: confirme no código e, quando possível, com medida. Ajuste ao que o projeto usa.

## SQL e migrations
- Consulta sem filtro ou limite: `SELECT \*`, `DELETE FROM`/`UPDATE` sem `WHERE`.
- Paginação por deslocamento: `OFFSET`; ordenação sem índice: `ORDER BY` em coluna sem índice nas migrations.
- Filtro ou junção por coluna sem índice: compare `WHERE`/`JOIN ... ON` com os `CREATE INDEX` do esquema.
- Índice novo em tabela grande sem `CONCURRENTLY`; `ALTER TABLE` que reescreve a tabela; backfill em uma única transação.
- Lock explícito ou transação longa: `FOR UPDATE`, `LOCK TABLE`, transação que abrange chamada externa.

## Java / Quarkus / Hibernate
- N+1: relação `@OneToMany`/`@ManyToOne` com `FetchType.EAGER`, acesso a coleção lazy em laço, `findById` dentro de laço; procure `JOIN FETCH` ou `@EntityGraph`.
- `findAll()` sem paginação; `List` retornada de consulta aberta; `@Transactional` em método que chama serviço externo.
- Bloqueio em thread de evento: chamada bloqueante em endpoint reativo (`@NonBlocking`, Mutiny/Vert.x).
- Cliente HTTP ou REST client sem timeout configurado; `@Retry` sem `delay`/`jitter`/`maxRetries`.

## Node / TypeScript
- `await` dentro de `for`/`map` sobre I/O independente (sequencial onde cabe `Promise.all` com limite); `Promise.all` sem limite sobre lista grande.
- Consulta por item dentro de laço (ORM: Prisma `findUnique` em `map`, TypeORM `find` em laço).
- `fetch`/`axios` sem `timeout` ou `AbortSignal`; retry sem backoff.
- `readFileSync`/`JSON.parse` de arquivo grande no caminho da requisição; resposta inteira em memória em vez de stream.

## Python
- Consulta dentro de laço (`for ... in ...: Model.objects.get`); ORM Django sem `select_related`/`prefetch_related`.
- `requests` sem `timeout`; `time.sleep` em handler assíncrono; chamada bloqueante dentro de `async def`.

## Frontend
- Lista grande sem virtualização ou paginação; efeito que refaz requisição a cada renderização; pacote novo pesado importado inteiro.
- Imagem sem dimensão ou carregamento tardio; ausência de debounce em busca incremental.

## Geral
- Estrutura sem limite: cache, fila, mapa ou lista que só cresce; `while(true)` sem condição de saída e sem espera.
- Chamada externa sem timeout, retry sem orçamento, ausência de disjuntor ou limite de taxa em cliente de terceiro.
- Log em nível verboso dentro de laço quente; serialização repetida do mesmo objeto.
