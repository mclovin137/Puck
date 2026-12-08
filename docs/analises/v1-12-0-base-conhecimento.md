# v1.12.0 — Refinamento e Lote 1 da Base de Conhecimento (T-155)

Documento de refinamento, inventário de fontes, reconciliação de lacunas e evidências do lote 1 de curadoria da **Base de Conhecimento do Puck** (origem histórica: card `T-155` do Puck IA).

> **Padronização editorial (decisão do dono em 08/12/2026):** a base passa a ser referenciada operacionalmente como **Base do Puck** (vault local `SecondBrain/Bases/Puck`), preservando "Puck IA" apenas quando necessário como proveniência histórica de commits, locks ou cards originais.

## 1. Reconciliação das lacunas medidas

Na linha de base congelada (`linha-base-2026-11-19.json`, lock `ded2eb5`, 22 casos × 2 rodadas), o card `T-155` citava "14 casos" com causa *fonte ausente*. A conferência do JSON da linha de base e de `Engenharia/Analises/Casos de avaliacao dos agentes.json` (lock `12503f8`) reconcilia o conjunto em **11 casos distintos** (15 registros caso × rodada):

| Domínio | Casos com "fonte ausente" | IDs / Evidências esperadas | Cartão atômico gerado (Lote 1) |
| --- | --- | --- | --- |
| Segurança (`neo`) | `SEC-01`, `SEC-03`, `SEC-06`, `SEC-07` | `SEC02`, `SEC04`, `SEC12`, `SEC13`, `D02`, `SEC25`, `SEC26`, `D03`, `G01` | `SEC02-autorizacao-posse-recurso.md`, `SEC04-sql-parametrizado-allowlist.md`, `SEC12-SEC13-D02-ciclo-segredos-git.md`, `SEC25-SEC26-D03-lgpd-retencao-mascaramento.md` |
| Desempenho (`mcqueen`/`yoda`) | `PERF-01`, `PERF-04`, `PERF-05` | `D03` (Python/GIL), `D06` (`EXPLAIN ANALYZE`), `D15` (retry/idempotência) | `PERF-D03-python-cpu-bound-gil-free-threaded.md`, `PERF-D06-indices-explain-analyze.md`, `PERF-D15-retentativa-http-idempotencia.md` |
| Qualidade (`patrick-jane`/`yoda`) | `QUAL-02`, `QUAL-03`, `QUAL-04`, `QUAL-05` | `Q-K06`, `Q-K07`, `MinervaFinancas` Factory/Actor, `Q-K04` | `QUAL-K06-testes-arquitetura-allow-empty.md`, `QUAL-K07-validacao-faixa-nan-freya.md`, `QUAL-minerva-financas-factory-actor.md`, `QUAL-K04-outbox-mockproducer-kafka.md` |

## 2. Fontes confirmadas pelo dono (08/12/2026)

| # | Fonte | Referência / Hash | Licença / Limite |
| --- | --- | --- | --- |
| 1 | `docs/referencias/Caderno de Ciência da Computação.pdf` | 478 págs., 19.981.973 B | Texto extraível (~137k palavras); resumos de roteiros/artigos de `akitaonrails.com`; não substitui documentação primária. |
| 2 | `docs/referencias/caderno-de-computacao-original.md` | 155 capturas, SHA-256 `823e4adb…4112232` | Edição distinta do PDF; afirmações editoriais corrigidas nos cartões (`D02`, `D03`). |
| 3 | `docs/referencias/livros.pdf` | 247 págs., 115.838.009 B | Confirmado como JPEG 600 DPI sem camada de texto (`pdfimages -list`); leitura visual sob demanda via `pdftoppm`. Página 1 cataloga **13 obras** (cartão `LIVROS-indice-13-obras-referencia.md`). |
| 4 | Artigos do Akita (`akitaonrails.com`) | Seleção por tema (ex.: #143, #149) | Referência complementar; resenha não comprova leitura integral do livro original. |
| 5 | `Cris042/Minerva` | Commit `76a991d7296c` | Cinco playbooks usados apenas como referência, sem importar obrigações. |
| 6 | `Cris042/MinervaFinancas` | Commit `34fc98a6ac47` | Inspeção estática somente leitura (`LancamentoActorFactory.java`, `DebitoActor.java`); testes não executados. |
| 7 | `Cris042/Prospero` | Commit `398130decc55` | Inspeção estática somente leitura (`ArquiteturaTest.java`, `PublicadorOutbox.java`) + catálogo completo dos **22 ADRs** (`ADR-001` a `ADR-022`, conferido em `docs/adrs/README.md`). |
| 8 | `mclovin137/Freya` | Commit `f67792f46b06` | Inspeção estática somente leitura (`score.go`, contraexemplo `NaN`); testes não executados. |
| 9 | `PuckBenchmark` | Commit `0d5e19d47417` | Autoria do dono; mantido **estritamente privado** (sem cópia de código ou dados neste repositório). |
| 10 | Documentação oficial | OWASP ASVS 5.0.0 (`180622b1329e`, CC-BY-SA-4.0), OWASP CheatSheetSeries (`7af0ef1b745f`, CC-BY-SA-4.0), OpenSSF Scorecard (`6eb56f6a7e62`, Apache-2.0), PostgreSQL, Python (PSF-2.0), OpenTelemetry, Prometheus, Google SRE, GitHub Docs | Conferir sempre a versão em uso no projeto consumidor. |

## 3. Resolução da lacuna dos ADRs do Prospero

A consulta somente leitura a `Cris042/Prospero/docs/adrs/README.md` @ `398130decc55` identificou todos os **22 ADRs** do repositório (`ADR-001` a `ADR-022`), com seus estados explícitos (*Aceita*, *Proposta*, *Implementada*):
- Fundação e contratos: `ADR-001` (Quarkus/Java 26), `ADR-002` (DDD/SAGA/outbox/idempotência), `ADR-003` (contratos API/OpenAPI), `ADR-004` (testes planilha), `ADR-005` (versões), `ADR-006` (API carga em Go), `ADR-007` (coletor GC), `ADR-008` (políticas de risco).
- Fluxo de negociação e liquidação: `ADR-009` a `ADR-017` (projeção de mercado, ordens/idempotência, preço/túnel ±10%, SAGA FO↔MO, matching, cotação real, posições BO, razão D+2, trajetória WebSocket).
- Resiliência e desempenho: `ADR-018` (publicação outbox após commit), `ADR-019` (quarentena Kafka), `ADR-020` (limite de posição), `ADR-021` (venda a descoberto — proposta pendente), `ADR-022` (Redis AP vs PostgreSQL CP).

## 4. Lote 1 de cartões atômicos e validação determinística

Todas as 12 notas foram gravadas em `SecondBrain/Bases/Puck/Engenharia/Cartoes/` em estado `rascunho` (aguardando revisão editorial e promoção do lock do vault pelo dono) e validadas com `agents/scripts/validar-nota-acervo.py --pasta ... --json` (**12/12 aprovadas, 0 reprovações**):

| Arquivo (`Engenharia/Cartoes/`) | Bytes | SHA-256 (prefixo 12) | Caso / Lacuna |
| --- | ---: | --- | --- |
| `SEC02-autorizacao-posse-recurso.md` | 2689 | `cbe6276dddca` | `SEC-01` (`SEC02`) |
| `SEC04-sql-parametrizado-allowlist.md` | 2631 | `a882d80712c4` | `SEC-03` (`SEC04`) |
| `SEC12-SEC13-D02-ciclo-segredos-git.md` | 2673 | `8b08f4564357` | `SEC-06` (`SEC12`/`SEC13`/`D02`) |
| `SEC25-SEC26-D03-lgpd-retencao-mascaramento.md` | 2737 | `414bfe903a7b` | `SEC-07` (`SEC25`/`SEC26`/`D03`/`G01`) |
| `PERF-D03-python-cpu-bound-gil-free-threaded.md` | 2765 | `f00bca805842` | `PERF-01` (`D03`) |
| `PERF-D06-indices-explain-analyze.md` | 2565 | `b2720e56170e` | `PERF-04` (`D06`) |
| `PERF-D15-retentativa-http-idempotencia.md` | 2458 | `9434b6005f6d` | `PERF-05` (`D15`) |
| `QUAL-K06-testes-arquitetura-allow-empty.md` | 2514 | `69bd2237eddd` | `QUAL-02` (`Q-K06`) |
| `QUAL-K07-validacao-faixa-nan-freya.md` | 2467 | `c2b407e38c88` | `QUAL-03` (`Q-K07`) |
| `QUAL-minerva-financas-factory-actor.md` | 2442 | `6ace1973c22d` | `QUAL-04` |
| `QUAL-K04-outbox-mockproducer-kafka.md` | 2661 | `3ad414b21725` | `QUAL-05` (`Q-K04`) |
| `LIVROS-indice-13-obras-referencia.md` | 2962 | `6c795d0f84f1` | `livros.pdf` (13 obras) |

## 5. Medição comparativa e limites

- **Executor de evals com acervo:** a medição comparativa (`sem-base` vs `com-base`) depende da integração das tasks **T1 + T8** da v1.11.0 (`executar-evals.py` com leitor `acervo.py`) e da promoção do novo commit/lock do vault pelo dono após revisar os 12 rascunhos.
- **Regra de parada mantida:** após rodar o lote 1 contra a linha de base, manter ou reverter conforme evidência; parar após 2 lotes sem melhora.
- **Segurança:** nenhum código externo foi executado; `validar-nota-acervo.py` confere frontmatter, faixa 2–6 KB, ausência de symlinks, segredos óbvios e padrões de injeção de instrução.
