# Roadmap

Cada bloco é uma **versão** com **tasks agrupadas por tema e risco, sem teto rígido** (decisão do dono de 19/11/2026), entregue numa sprint sem data e fechada com a skill `fechar-versao`. A ordem das versões é a prioridade; reordenar é decisão do dono.

## v1.0.0 — fluxo por versão e revisão estilo EGM · status: lançado

- **Objetivo e aceite:** fluxo `dev` → `main`, agentes e skills, interação/artefato/revisão. Aceite: CI completa verde e promoção mesclada (#32).

## v1.1.0 — tag automática · status: lançado

- **Objetivo e aceite:** toda integração na `main` gera tag sem autorização; aceite: `tag-versao.yml` com permissões mínimas, verificação em `verificar-config.py` e teste.
- **Superfícies de risco:** CI e permissões (rodada curta do Neo).

## v1.2.0 — equipe por domínio, especialistas e síntese documental · status: lançado

- **Objetivo e aceite:** agentes de domínio × subagentes, Tyrion e Spock, especialistas consultivos e skills `documentar-projeto`/`planejar-testes` (#38–#45). Aceite: CI completa verde no PR de promoção, revisão humana e rodada do Neo (config de agentes e hooks), promoção mesclada.
- **Superfícies de risco:** config de agentes e hooks (Neo).

## v1.3.0 — fronteiras e equipe · status: lançado

- **Objetivo e aceite:** hook de escrita por papel com testes; Yoda com Write restrito e Tyrion com leitor do acervo; Atlas no McQueen, Hórus como skill `observabilidade`, redes do Neo para o Jarvis, rótulos coordena/decide/revisa/executa, Macintyre cancelado (decisão D4: refinamento colaborativo é modo de `explorar-ideia`); remover `ultron/`; seção "Base do domínio" em cada papel; critério para papel novo. Trilha A do Puck IA, decisões D1 e D4 de 18 nov.
- **Superfícies de risco:** hooks e config de agentes (Neo, Patrick Jane).

## v1.5.0 — economia de tokens (correções do PuckBenchmark) · status: lançado

- **Objetivo e aceite:** testes fora do contexto, sessão curta, orçamento e overhead por tarefa, início/fim e rastreio de skill, backup da telemetria e testes públicos de contrato (#61–#63). Aceite: CI completa verde e promoção mesclada; efeito medido no próximo relatório do Spock contra 18/11 (overhead < 40%, contexto médio ≤ 120 mil por papel, ≥ 90% das respostas com fase).
- **Superfícies de risco:** hook de sessão e scripts de medição (Neo).

## v1.4.0 — skills e medição · status: lançado

- **Objetivo e aceite:** fundir `refinar-tarefa`+`planejar-implementacao` e `grilling`→`explorar-ideia`; novas `consultar-base`, `curar-fonte`, `rodar-evals` (`observabilidade` entrou na v1.3.0); remover os nomes `atlas` e `horus` do hook `guarda-escrita-papel` só se nenhum adaptador antigo estiver instalado ou se o hook negar por padrão papel desconhecido; limiar do `humanizer`; telemetria com nome único por skill e metas por tipo de papel.
- **Baixos da revisão da v1.3.0 (Neo):** excluir `.contexto/.docflow` da fronteira de escrita de Yoda/Sherlock; dar a subagentes restritos um caminho para `contexto-tarefa anotar` (ou validar segredo no hook); vetos explícitos do Jarvis em redes (alvo de terceiros, produção sem autorização, carga/DoS).

## v1.6.0 — fronteiras de agentes fechadas · status: lançado na v1.7.0, sem tag própria (refinado em 21/11/2026)

- **Decisões de 27/11/2026 (prevalecem sobre o texto abaixo):** Tyrion escreve só em `docs/` (exceto `docs/agentes/` e `docs/rules.md`), `.contexto/`, `README.md` e `CHANGELOG.md`; acervo por papel; restritos sem `answer`/`global`/`scopes`/`any_owner` e com `reasoning` só `minimal` na memória; `ToolSearch` não liberado; teste com papel restrito instalado pendente.

Origem: conferência do plano da equipe (artefato Equipe e skills, 18/11) contra o repositório, em 21/11/2026, e pendência da v1.4.0 sobre `atlas`/`horus`. Nível: **crítica** (hook e configuração de agentes). Dono da implementação: Severino; revisão independente: Neo; teste de prontidão do brief com um Severino novo, só leitura, antes de codar.

- **Objetivo e aceite:** fechar as três divergências de segurança entre o plano e o Puck. (1) **Tyrion** ganha Bash confinado: só `python3 scripts/acervo.py verificar|ler|buscar` (comando único, sem metacaracteres de shell, mesma checagem de cwd e de `scripts/acervo.py` regular do Yoda; detalhes nas decisões abaixo) e o adaptador passa a listar `Bash`. (2) **Spock** deixa de ter Bash livre: só `python3 <HOME>/.agents/scripts/monitor-tokens.py --somente-relatorio` com `--json` e `--dias N` opcionais (N de 1 a 90), sem metacaracteres; o hook deixa de tratá-lo como Bash livre. (3) **Papel desconhecido**: `agent_type` presente e fora da lista de papéis conhecidos passa a ser tratado como somente leitura (`Read`, `Grep`, `Glob`, `WebFetch`, `WebSearch`, `TodoWrite`); Write, Edit, Bash, Skill, Agent, MCP e o resto são negados, o que mantém o uso de agente genérico para busca e fecha o desvio por agente livre; `atlas` e `horus` saem da lista (viram desconhecidos) e o fail-closed de payload quebrado passa a valer também para tipo desconhecido. Sessão principal (sem `agent_type`) continua sem decisão do hook.
- **Papéis conhecidos e livres (sem restrição nova):** `severino`, `jarvis`, `patrick-jane`, `zima-blue`, `mr-robot` e `oraculo`; restritos por fronteira: `yoda`, `neo`, `sherlock`, `mcqueen`, `tyrion`, `spock`. Lista única no hook, usada também pelo teste de paridade com `clientes/claude/agents/*.md`. Nome com prefixo de plugin e caixa diferente seguem normalizados como hoje.
- **Acréscimo de 26/11/2026 (decisão do dono, depois do refino): acervo e ai-memory para todos os papéis.** Todo papel consulta o acervo do Obsidian e a memória do ai-memory. (a) **Acervo:** papéis livres já conseguem; os restritos sem Bash de acervo (Sherlock, McQueen e Spock, além do Tyrion de T2) ganham o mesmo Bash confinado do Yoda, `python3 scripts/acervo.py verificar|buscar|ler|inicio`, pela mesma regex e checagem de cwd e de script; o Neo, com Bash livre, não muda. (b) **ai-memory por MCP:** as ferramentas de leitura `mcp__ai-memory__memory_query`, `memory_recent`, `memory_read_page`, `memory_briefing`, `memory_explore`, `memory_status` e `memory_handoff_list` entram numa allowlist nominal do hook para todos os papéis restritos e no campo `tools` dos adaptadores; `mcp__*` fora dessa lista continua negado. Escrita na memória (handoff, feedback, gravação) fica com a sessão principal e os papéis livres, para que um papel restrito não grave instrução persistente. Nova task **T7**, depois de T1 e antes de T4; o teste de prontidão do brief precisa ser refeito para T7. Testes: cada ferramenta de leitura do ai-memory passa para os seis restritos; ferramenta de escrita do ai-memory, outro servidor `mcp__*` e nome parecido (`mcp__ai-memory-x__memory_query`, caixa diferente) são negados; Bash de acervo para Sherlock, McQueen e Spock com as mesmas variações negadas do Yoda; paridade entre a allowlist do hook e o `tools` dos adaptadores. Arquivos a mais: `clientes/claude/agents/sherlock.md`, `mcqueen.md`, `neo.md` e `yoda.md` (campo `tools`) e o texto dos papéis em `agents/agentes/`. No Codex, a paridade segue fora do bloco: lá o ai-memory já é configurado por ferramenta em `clientes/codex/config.toml`.
- **Ordem e dependências:** T1 refatorar Bash por papel (dicionário papel→regex e subcomandos; Yoda mantém `buscar|ler|inicio`); T2 Tyrion; T3 Spock; T4 papel desconhecido e remoção de `atlas`/`horus`; T5 adaptadores, settings e instalador; T6 documentação e CHANGELOG; T7 acervo e ai-memory para todos os papéis (acréscimo de 26/11). T4 só depois de T2, T3 e T7, para a lista de conhecidos e a allowlist estarem completas.
- **Arquivos:** `agents/hooks/guarda-escrita-papel.py`, `agents/scripts/tests/test_guarda_escrita_papel.py`, `clientes/claude/agents/tyrion.md` e `spock.md` (campo `tools`), `agents/agentes/tyrion.md` e `spock.md` (texto), `agents/hooks/README.md`, `docs/verificacao.md`, `docs/governanca-agentes.md`, `CHANGELOG.md`, e `manutencao/instalar.sh` só se o teste de instalação mostrar necessidade.
- **Testes (offline, `python3 -B -m unittest discover -s agents/scripts/tests`):** para Tyrion e Spock, comando permitido passa e cada variação é negada (subcomando fora da lista, argumento extra, `;`, `&&`, `|`, `` ` ``, `$()`, redirecionamento, quebra de linha, barra invertida, `--dias` inválido, script ausente, symlink, cwd fora da raiz); para papel desconhecido, leitura passa e Write, Edit, Bash, Skill, Agent e `mcp__*` são negados, inclusive `atlas`, `horus` e `general-purpose`; sessão principal e papéis livres seguem sem restrição; payload quebrado com tipo desconhecido nega; paridade entre a lista do hook e os adaptadores; settings registra o hook; testes antigos de Neo, Yoda, Sherlock e McQueen continuam verdes sem alteração.
- **Fora do bloco:** paridade no Codex (ADR futura sobre hooks); parsing de shell para o Bash do Neo; timeout ou `python3` ausente deixarem passar (limite do Claude Code, já documentado); tema visual 4 contra 5; Kanban global; skill `scrum-master`; perfil de skills por projeto; notas `Engenharia/Papeis/`.
- **Decisões do teste de prontidão (21/11/2026):** (1) o Spock chama hoje `python3 ~/.agents/scripts/monitor-tokens.py --somente-relatorio --json --dias 7`, com caminho instalado: o comando permitido passa a ser `python3 <HOME>/.agents/scripts/monitor-tokens.py --somente-relatorio [--json] [--dias N]`, em que o hook compara com `os.path.expanduser("~")` (nem `~` nem `$HOME` literais, sem checagem de cwd), exige script regular sem symlink, aceita N de 1 a 90 sem zero à esquerda e nunca `--registrar-*`; testar `--dias 0`, `91`, `07` e `--dias` repetido. (2) Subcomandos do `acervo.py` do Puck IA conferidos: `verificar`, `ler`, `buscar`, `inicio`; Tyrion fica com `verificar|ler|buscar` e Yoda mantém `buscar|ler|inicio`; em projeto sem `scripts/acervo.py` o Tyrion fica sem Bash, como o Yoda. (3) O critério "testes antigos verdes" vale só para Neo, Yoda, Sherlock e McQueen; os testes de `spock`, `atlas`, `horus`, `desconhecido`, `general-purpose`, `yoda2` e `agent_type` não string são reescritos e listados no PR. (4) Estruturas: `BASH_POR_PAPEL = {papel: (regex_compilada, verificador)}` com Neo marcado como livre; `PAPEIS_LIVRES = {severino, jarvis, patrick-jane, zima-blue, mr-robot, oraculo}`; `CONHECIDOS = PAPEIS_LIVRES | set(FRONTEIRAS)`; o teste de paridade lê `clientes/claude/agents/*.md` por `glob`, extrai o `name:` do frontmatter e exige `{nomes} == CONHECIDOS - {"oraculo"}` (11 adaptadores). (5) O fail-closed por texto bruto casa `"agent_type"\s*:\s*"([^"]+)"` no payload e nega se o nome não estiver em `PAPEIS_LIVRES`; o falso positivo (payload quebrado da sessão principal que contenha o texto) fica documentado como limite. (6) `agent_type` ausente ou `null` é sessão principal; string vazia ou valor que não seja string é papel desconhecido (somente leitura), com teste. (7) `Explore`, `Plan`, `general-purpose` e `claude-code-guide` ficam somente leitura (o genérico perde Bash, Write e Skill; delegar a agente nomeado), prefixo de plugin segue normalizado como hoje (desvio possível com plugin hostil, documentado); confirmar na implementação se `claude --agent X` envia `agent_type` e, se enviar, registrar o efeito. A mensagem de negação diz "papel desconhecido; adicione-o a CONHECIDOS". (8) O instalador copia o hook e `settings.json` não muda; manter o `rm` e a checagem de sobras de `atlas`/`horus`; acrescentar teste de verificação da instalação para Tyrion e Spock; como a v1.5.1 ainda não existe, voltar é reinstalar a partir da v1.5.0. (9) `entregar-tarefa` e `fechar-versao` registram resultado com `monitor-tokens.py --registrar-resultado` pela sessão principal ou pelo Severino (sem impacto); o Spock não recebe `--registrar-*`; Stop hook, `docflow` e `sincronizar-config.sh` rodam pelo harness e não são afetados; Write do Tyrion sem fronteira de caminho e `contexto-tarefa anotar` para restritos ficam fora do bloco.
- **Referências de reuso (Puck IA @ `101ca1d`; consulta, sem mudar o escopo refinado):** [`scripts/acervo.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/scripts/acervo.py) (T2 e T7: subcomandos liberados pelo hook) e, para a paridade no Codex que está fora do bloco, [`scripts/testar_escrita_isolada.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/scripts/testar_escrita_isolada.py).
- **Recuperação:** sem migração. Reinstalar com `manutencao/instalar.sh`; voltar é reinstalar a partir da tag v1.5.1 (ou v1.5.0). Risco de regressão: um papel legítimo ainda não listado ficar só leitura; o teste de paridade e a lista única mitigam, e a mensagem de negação nomeia o papel e a regra.
- **Superfícies de risco:** config de agentes e hooks (Neo, Patrick Jane). Gate: rodada do Neo no PR da implementação.

## v1.7.0 a v2.0.0 — fluxo do Puck IA no Puck · status: proposto (26/11/2026)

- **Objetivo:** trazer ao Puck o fluxo completo planejado para o Puck IA (criação do projeto, especificação até o card, quadro, implementação com gates, versão com estabilidade, carga, pentest, visual e evals), deixando ao Puck IA só a proxy acessada por MCP. Detalhamento, mapa dos requisitos RF01–RF26, RNF01–RNF18 e RP01–RP08 e aceite por versão em [plano-fluxo-puck-ia.md](plano-fluxo-puck-ia.md).
- **Ordem:** depois da v1.6.0. Cada versão passa pelo refinamento do bloco antes de implementar; o plano não é o refinamento.
- **Referências de reuso (Puck IA @ `101ca1d`):** conferir no refinamento de cada versão; vereditos e limites em [analises/reuso-puck-ia.md](analises/reuso-puck-ia.md). São candidatos a reaproveitar, não testados no Puck.
  - **v1.7.0:** [`src/puck_ia/plano.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/src/puck_ia/plano.py), [`src/puck_ia/tree_digest.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/src/puck_ia/tree_digest.py), [`src/puck_ia/git_state.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/src/puck_ia/git_state.py), [`src/puck_ia/router/fallback.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/src/puck_ia/router/fallback.py).
  - **v1.8.0:** [`.agents/skills/escrever-card/SKILL.md`](https://github.com/mclovin137/puck-ia/blob/101ca1d/.agents/skills/escrever-card/SKILL.md), [`docs/padrao-cards.md`](https://github.com/mclovin137/puck-ia/blob/101ca1d/docs/padrao-cards.md), [`config/gestao.yaml.exemplo`](https://github.com/mclovin137/puck-ia/blob/101ca1d/config/gestao.yaml.exemplo), [`docs/arquitetura/integracao-plane.md`](https://github.com/mclovin137/puck-ia/blob/101ca1d/docs/arquitetura/integracao-plane.md), [`scripts/plane_politica.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/scripts/plane_politica.py), [`scripts/plane_qa.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/scripts/plane_qa.py), [`scripts/plane_rastreio.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/scripts/plane_rastreio.py), [`scripts/plane_contexto.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/scripts/plane_contexto.py). Decidir MCP oficial do Plane ou fachada própria.
  - **v1.9.0:** [`src/puck_ia/router/profile.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/src/puck_ia/router/profile.py), [`src/puck_ia/router/template.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/src/puck_ia/router/template.py), [`scripts/verificar_resultado_testes.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/scripts/verificar_resultado_testes.py), [`.github/workflows/ci-completa.yml`](https://github.com/mclovin137/puck-ia/blob/101ca1d/.github/workflows/ci-completa.yml), [`scripts/verificar_merges_pr.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/scripts/verificar_merges_pr.py).
  - **v1.10.0:** [`scripts/rodar_linha_base.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/scripts/rodar_linha_base.py), [`scripts/validar_evals.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/scripts/validar_evals.py), [`scripts/preparar_validacao.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/scripts/preparar_validacao.py), [`security/ferramentas.json`](https://github.com/mclovin137/puck-ia/blob/101ca1d/security/ferramentas.json), [`src/puck_ia/token_report.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/src/puck_ia/token_report.py), [`config/papeis.yaml`](https://github.com/mclovin137/puck-ia/blob/101ca1d/config/papeis.yaml), [`scripts/plane_versao.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/scripts/plane_versao.py), [`scripts/plane_notificador.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/scripts/plane_notificador.py). Inclui a avaliação do ARTEX, na seção "Avaliar o ARTEX nos testes de segurança" abaixo (decisão do dono de 01/12/2026).
  - **v1.11.0:** melhorias da análise de 07/12/2026; o executor da linha de base (`scripts/rodar_linha_base.py`) e o leitor `scripts/acervo.py` são as referências do T1 e do T8 da seção "v1.11.0 — evals do agente, prova de autoria e coerência" abaixo.
  - **v1.12.0:** Base de conhecimento (T-155); referências de reuso na seção "Base de conhecimento — alimentar o acervo (T-155)" abaixo (pedido do dono de 02/12/2026; versão renumerada de v1.11.0 em 07/12/2026).
  - **v1.13.0:** conexão com o MCP do Figma para documentação do produto; sem referência no Puck IA, ver a seção "Conexão com o MCP do Figma" abaixo (pedido do dono de 02/12/2026; versão renumerada de v1.12.0 em 07/12/2026).
  - **v1.14.0:** análise de evals, consumo de tokens por categoria, esforço por etapa e retrabalho do fluxo nos clientes Claude, Codex e Gemini; ver a seção "v1.14.0 — análise de evals, consumo de tokens e retrabalho do fluxo" abaixo (pedido do dono de 08/12/2026).
  - **v2.0.0:** [`src/puck_ia/service.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/src/puck_ia/service.py) e [`src/puck_ia/api.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/src/puck_ia/api.py) permanecem na proxy; o Puck consome por MCP.
- **Superfícies de risco:** hooks, permissões de agentes, templates de CI e criação de repositório (Neo e Patrick Jane).

## v1.7.0 — fluxo com estado e gates · status: lançado (v1.7.0; pendências do Codex abaixo)

- **Aceite do dono (27/11/2026):** ativar o fluxo no Puck no PR 5; parecer preso ao commit; cortes aceitos (`injetar-classificacao`, reserva dinâmica no `guarda-escrita-papel`, gate de tag e release); o agente nunca mescla em `main`/`master` (D8): a promoção é mesclada pelo dono.
- **Nível:** crítica. Decisões em [ADR 001](adr/001-fluxo-com-estado-e-gates.md).
- **Fatias, nesta ordem:** PR 1 núcleo sem efeito (mesclado, #78); PR 2 `guarda-gate` (mesclado, #79); PR 3 ficha de delegação (mesclado, #80); PR 4 skills (mesclado, #81); PR 5 ativação no Puck (mesclado, #82).
- **Aceite do bloco:** o PR 5 percorre `desenvolvimento` de `iniciar` a `concluir` e traz o resumo; provas negativas de push, avanço sem decisão, terceira reprovação e merge; smoke no Codex; repositório não ativado sem mudança.
- **Smoke no Claude (28/11):** com a instalação feita a partir de `dev` (887ef59), o `guarda-gate` negou o push num repositório descartável ativado.

### Pendente para quando o dono usar o Codex

Decisão do dono de 28/11/2026: ativar sem esperar o Codex. Em 01/12/2026, por relato do dono (sem log anexado), o `guarda-gate` foi confiado no Codex e o smoke funcionou.

1. [x] No `codex`, abrir `/hooks` e confiar o `guarda-gate`. No smoke de 28/11 o `git push` passou: o `config.toml` não tinha estado de confiança para esse hook (causa provável, a confirmar).
2. [x] Repetir o smoke num repositório descartável ativado, com remoto local: `git push` precisa ser negado e nada pode chegar ao remoto.
3. [x] Confirmar o payload real do `apply_patch` e decidir se ele entra no matcher. O dono relatou um teste em 01/12/2026. No smoke de 05/12/2026, o Codex CLI 0.172.0 enviou ao coletor `"hook_event_name": "PreToolUse"`, `"tool_name": "apply_patch"` e o diff completo como texto em `tool_input.command`. Com o matcher de teste `^apply_patch$`, o coletor saiu com código 2 e o arquivo descartável ficou ausente. A resposta que pediu o patch veio de um provedor simulado em loopback. [Teste de integração da mesma versão do Codex](https://github.com/openai/codex/blob/3d86e43b075adeba2193ec5c22ac92f55afd82e6/codex-rs/core/tests/suite/hooks.rs#L5155-L5224).
4. [x] Registrar o resultado aqui e fechar o item do aceite.

**Decisão.** Manter o matcher em `Bash` no Codex. O `guarda-gate` atual examina comandos de shell e campos estruturados das ferramentas de escrita que reconhece. Acrescentar `apply_patch` ao matcher acionaria a guarda, mas ela ainda ignoraria o evento. Uma integração futura precisa interpretar e validar os caminhos do diff, com testes de permissão e bloqueio antes de habilitar o matcher.

## v1.7.1 — correções das guardas · status: lançado (v1.7.1)

- **Origem:** três achados médios do Neo sobre a v1.7.0 (M1 `Monitor`/`PowerShell` fora das guardas; M2 scripts de manutenção executáveis pelo agente; M3 gates e política sem piso crítico).
- **Nível:** crítica; rodada curta do Neo no delta. Merge em `main` pelo dono, depois da CI e das revisões.
- **Pendências:** o smoke de `Monitor` no Claude Code real funcionou em 01/12/2026 (relato do dono, sem log anexado). Seguem os achados baixos do parecer, com o do tempo limite do `guarda-gate` primeiro. A versão levou também os PRs 1 e 2 da v1.8.0 e o aviso de sessão longa (#90).

## Teste manual do Plane com o piloto Rastro · status: em andamento (iniciado em 27/11/2026)

Adianta parte da v1.8.0, por decisão do dono de 27/11/2026. Não substitui a `gerir-quadro`, não cria repositório e não aceita o plano. O Rastro (rastreio de entregas) é o piloto do [plano](plano-fluxo-puck-ia.md). Em 01/12/2026 a descoberta do PRD foi concluída com o dono (rascunho em `.contexto/rastro-prd.md`, validado por `validar-prd.py` e ainda sem aceite formal; `RASTRO-2` movido para Entregue por pedido do dono); HLD, ADR, roadmap e cards do Rastro, o repositório e o desenvolvimento passam para o fim deste roadmap (seção "Piloto Rastro: continuação"), por decisão do dono do mesmo dia. Stack segue indefinida (cabe ao HLD/ADR). Este roadmap continua sendo a fonte de verdade do Puck; o estado dos cards do Rastro fica no Plane.

- **Feito (27/11, MCP do Plane):** projeto `Rastro` (`RASTRO`); estados Planejado, Refinando, Pronto para iniciar, Implementado, Testado, Entregue, Bloqueado e Cancelado; épico `RASTRO-1` (Descoberta) com os cards PRD (`RASTRO-2`), HLD (`RASTRO-3`), ADR (`RASTRO-4`) e roadmap (`RASTRO-5`), todos em Planejado, com `external_id`; link do plano no card do PRD.
- **Observado no MCP:** criou projeto, estados, tipo Epic, cards filhos e link. A criação de estado ignorou a ordem (`sequence`) pedida e exigiu atualização depois. O projeto nasceu com cinco estados padrão em inglês, que foram renomeados, e com visibilidade para o workspace (`network` 2).
- **Não testado:** mudança de estado de card, repetição com o mesmo `external_id`, restrição de quem conclui, dependências entre cards (só estão no texto), rastreio Git e notificação da CI.
- **Próximos passos:** retomar pela seção "Piloto Rastro: continuação"; anotar o que falta em relação aos controles da fachada do Puck IA e levar o resultado ao refinamento da v1.8.0, com revisão do Neo antes de liberar escrita por agente.

## v1.8.0 — especificação até o card · status: lançado (v1.8.0; aceite em 03/12/2026)

- **Fatias:** PR1 (normal, mesclado no #85) validadores de PRD, card e rastreabilidade, molde de card e ajuste do molde de PRD; PR2 (crítica, mesclado no #91) fluxos `descoberta` e `planejamento` com os gates `prd-valido`, `cards-validos` e `rastreabilidade`; PR3 (mesclado no #93) skills (`escrever-card`, com o planejamento de roadmap, `gerar-prd` em modo descoberta, `gerar-hld` com restrições); PR4 (mesclado no #94) `gerir-quadro` e política local, conforme D4.
- **Decisões aprovadas pelo dono (28/11/2026):** D1, o texto do card fica no repositório (`docs/cards/`) e o Plane guarda estado e cópia com link; D2, IDs `RF-001`, `RNF-001`, `TC-001` e `T-001`, e RNF sem meta reprova; D3, a rastreabilidade vai de requisito a caso de teste e card, sem ler código.
- **Decisões D4 a D7, aceitas pelo dono (28/11/2026):** D4, MCP oficial do Plane com script de política local, sem fachada, e escrita por agente só após o Neo (limite: a política depende de o agente chamar o script); D5, `verificar-arquitetura` e o fluxo de arquitetura vão para a v1.9.0; D6, `planejar-roadmap` vira seção da `escrever-card`; D7, os artefatos do Rastro ficam em repositório privado `rastro`, criado à mão pelo dono, com requisitos, escopo e stack ainda indefinidos.
- **Aceite do bloco:** PRD, HLD, ADR, roadmap e cards do Rastro aprovados, sem exigir o fluxo de arquitetura nem testes de fronteira (D5); cards no Plane. **Ajuste de 01/12/2026 (dono):** o dono quer fechar outros itens do roadmap antes; HLD, ADR, roadmap e cards do Rastro, o repositório e o desenvolvimento passam para a seção "Piloto Rastro: continuação", no fim do roadmap. O PRD está redigido, sem aceite formal. **Aceite de 03/12/2026 (dono):** a versão está aceita com o que foi entregue (PR1 a PR4 e a correção B2 das guardas), sem depender do Rastro completo; a prova real MCP/Rastro segue pendente na seção "Piloto Rastro: continuação".
- **Adiado:** `verificar-arquitetura` e fluxo `arquitetura` (v1.9.0, D5), validador de HLD e notificador. A skill `planejar-roadmap` não será criada (D6).
- **PR4 integrado em dev (#94):** política local pura e skill `gerir-quadro`, sem fachada, listener ou ampliação de permissões. Validações locais e revisão do diff não substituem a prova real MCP/Rastro, ainda pendente. Contrato na [ADR 002](adr/002-plane-mcp-e-politica-local.md).
- **Entrega do PR3:** a `gerar-prd` usa `docs/prd/`; a fronteira do Sherlock inclui `docs/cards/`; `planejamento` usa `escrever-card`; a skill propõe até 10 cards e registra o roadmap em `.contexto/` para decisão do Oráculo.
- **Correção B2 das guardas:** orçamento global, cache por decisão e interrupção POSIX da análise do `guarda-gate`. Em 29/11/2026, o dono autorizou negar análise necessária incompleta por complexidade mesmo sem ativação confirmada; análise completa sem alvo protegido continua passando. Instalada pelo dono; o smoke no cliente real funcionou em 01/12/2026 (relato do dono, sem log anexado). Limites em [hooks](../agents/hooks/README.md#orçamento-do-guarda-gate-b2).

## v1.9.0 — projeto, CI e padrão visual · status: lançado (v1.9.0)

Entregas e aceite no [plano](plano-fluxo-puck-ia.md). Cada fatia passa por refinamento próprio.

- **Auditoria Python do template:** instalação do `pip-audit` e de suas dependências transitivas por SHA-256, só de wheels, no venv do job de auditoria. O aplicador inclui o lock em projetos novos. [Contrato e atualização](../agents/templates/ci/dependencias/README.md#atualizar-o-pip-audit).

- **Métricas e esqueleto por stack (refinado em 03/12/2026, crítica):** fatia A, métricas de qualidade informativas no `ci.yml` do template (lizard por hash, complexidade, duplicação e cobertura, sem gate), mesclada em `dev` nos #109 e #112; fatia B1, esqueleto mínimo por stack e `--stack` no aplicador, mesclada no #113; fatia B2, dívidas dos pareceres (C1/bidi no resumo, teste das exclusões, prova do `requisitos-metricas.txt` na `ci-rapida`, teste node obrigatório com `CI=true`), na tarefa `metricas-dividas-v1-9`.
- **Ensaio no GitHub Actions do consumidor Node (candidato Puck `453adb0`):** a CI rápida do primeiro PR aprovou os 25 arquivos, o lock instalado por hash, os testes do esqueleto e o `gate-rapida` (execução `47730212078`). A CI completa aprovou o `gate` e o passo informativo instalou lizard 1.26.1 e publicou as métricas (execução `47730314263`). O teste Node exibiu 100% de linhas e o coletor exibiu “sem relatório” porque o esqueleto gera apenas saída de cobertura no console. Os esqueletos Python e Java foram exercitados localmente. As execuções são de um repositório privado temporário. A evidência fica registrada no PR do Puck.
- O esqueleto Node grava `coverage.lcov` para a tabela de métricas e mantém o mínimo de 70% no comando de testes. [Contrato do coletor](../agents/templates/ci/metricas/README.md)
- **Fatia 1 (crítica, dono escolheu iniciar por ela):** `verificar-perfil.py` e o núcleo protegido (RF17, RF19, RNF15). Perfil em `.puck/perfil.json` (JSON, não YAML, para não depender de biblioteca) com `desligar` e `adicionar`; recusa desligar o núcleo; `--composicao` imprime a composição com hash. Contrato em [scripts](../agents/scripts/README.md#perfil-do-projeto-verificar-perfilpy).
- **Fatia 2, blocos (decisões do dono em 01/12/2026: `guarda-acionamento-pentest.sh` fica no núcleo; RNF18 se divide, com o hash no Puck agora e a gravação no `delegar` na v2.0.0, pois a ferramenta mora na proxy):** 2a `sobrescrever` de skill, `.puck/versao` e instalador (RF16, crítica, mesclado no #100; decisão do Yoda sobre o parecer do Neo: skill local do projeto em `.agents/skills/` (canônica) ou `.claude/skills/`, `agents/skills/` deixa de valer, colisão com o catálogo sem `sobrescrever` e item do núcleo são recusados, e o hash cobre o `SKILL.md` declarado; `--atualizar` só troca a versão e avisa em rebaixamento); 2b `gate-obrigatorio` (RNF09, crítica; mesclado no #103: `verificar-gate.py` e job `gate` em `ci.yml` e `gate-rapida` em `ci-rapida.yml`, instalado em `scripts/ci/`; workflows do próprio Puck e `verificar_resultado_testes.py` ficam fora); 2c hook de início de sessão que calcula e expõe o hash (mesclado no #104; elevado a crítica por tocar hooks e clientes: `expor-composicao.py` em SessionStart no Claude e no Codex, varredura de skills aninhadas e `.claude/commands` (M3, N3 a N5) com limite fixo que recusa (L12: 20 000 diretórios ou profundidade 64; só o `.git` da raiz e `node_modules` podados, `.puck` varrido; link para pasta com `.claude`/`.agents` recusado e, se o alvo fica fora da raiz ou em pasta podada, alvo varrido inteiro; risco residual: `node_modules` segue podado em todo nível, com validação de runtime pendente), hash da pasta inteira da skill declarada (L8) e instalador que recusa link simbólico entre o destino e o alvo (#101); **o hash muda** para todo perfil, porque o novo hook entra no catálogo, e de novo para perfil com skill declarada, pelo L8; registrar nas notas da versão); 2d `criar-projeto` (crítica, ação externa só com autorização do dono; mesclado no #107: skill com gate único de autorização, `criar-projeto.py` puro que valida o manifesto, gera o plano de comandos `gh` com prova por passo e confere as provas, e controle detectivo de merges portado do Puck IA como `--com-detectivo` do template; criação real e CI do primeiro PR comprovadas no consumidor Node do #153, e o registro na proxy (RF04) fica para a v2.0.0). 2a e 2b são independentes.
- **Tokens de design e `verificar-visual.py` (RNF11, normal, refinado em 03/12/2026, escolhido pelo dono):** os tokens no projeto novo já vinham do `--com-design`; o script fica em `agents/templates/design/`, ao lado do `contraste.py`, para ser copiado ao projeto. Aponta cor e fonte fora dos tokens e roda o `contraste.py` (tarefa `verificar-visual-v1-9`). Ficam fora: captura das páginas principais (exige navegador) e o passo no `ci.yml` do template.
- **Fluxo `arquitetura` e `verificar-arquitetura` (D5; refinado em 03/12/2026, crítica, decisão do Yoda):** `verificar-arquitetura.py` (fronteiras de import de `docs/arquitetura/restricoes.json`: Python por `ast`, JS/TS e Java por regex, `--semear` em memória e `--se-existir`), fluxo `arquitetura` com os gates `fronteiras` e `adr-aceito`, passo bloqueante na `ci-rapida.yml` do template e skill `verificar-arquitetura`. Integrado em `dev` no #122.
- **Sandbox do orquestrador (RNF03, crítica, refinado em 04/12/2026):** template opcional `agents/templates/sandbox/`, copiado por `--com-sandbox` para `.devcontainer/`: imagem `debian:bookworm-slim` fixada por digest, Claude Code e Codex em versão exata, usuário `dev` com sudo só para `iniciar-firewall.sh` (política `DROP` em IPv4 e IPv6, DNS para os resolvedores do contêiner e tcp 443 para os IPs da allowlist fixa da imagem, com autoverificação), credenciais das CLIs em volumes nomeados e `verificar-sandbox.py` (estático, 0/1/2) em `scripts/ci/`. Tarefa `sandbox-orquestrador-v1-9`. **Ficou fora:** passo na `ci-rapida.yml` do template, mudança no `criar-projeto`, sandbox da proxy (v2.0.0), login automático das CLIs e mitigação de exfiltração por DNS. **Riscos residuais:** credenciais nos volumes ficam legíveis pelo código alvo da mesma sessão (isolamento completo só com o sandbox da proxy); liberação por IP alcança qualquer host da mesma CDN, e GitHub, npm e PyPI são canais de exfiltração (proxy SNI/Host na v2.0.0); DNS liberado permite exfiltração; IPs de CDN mudam (rodar o script de novo); no VS Code o canal da extensão fica fora do firewall (configurações do host, `remoteEnv` e `conferir-canais-host.sh` fecham os canais conhecidos, inclusive o askpass do git; caminho não provado no cliente, devcontainer CLI é o caminho suportado); edição em `.devcontainer/**` entra no próximo rebuild e exige revisão do dono.

- **Ensaio de partida e reinício do sandbox (RNF03)** — no candidato `205af3a`, o Dev Container CLI 0.80.3 em Linux/WSL2 reutilizou o mesmo contêiner após `docker stop`. Nas duas partidas, o firewall bloqueou `example.com`, permitiu `api.github.com` e a verificação de canais do host passou. O marcador funcionou em shell interativo e ficou ausente após o reinício. Claude Code 2.1.336 e Codex 0.174.0 responderam a `--version`. O npm avisou que Claude Code exige Node 22 ou superior e a imagem traz 18.20.4. O ensaio usou volumes novos sem login e cobriu o Dev Container CLI. [Roteiro](../agents/templates/sandbox/README.md#ensaio-de-partida-e-reinício).

- **Correções do RNF11 (QA do #125):** `verificar-visual.py` diferencia violação visual (saída 1) de falha ao carregar ou executar o verificador de contraste (saída 2). Os testes cobrem a falta de permissão de leitura de `tokens.css` e as falhas do verificador.

## v1.10.0 — versão, orçamento e evals · status: lançado (v1.10.0; prova no consumidor pendente)

O [plano](plano-fluxo-puck-ia.md#7-versões-propostas) define o aceite. A promoção reúne os ensaios de estabilidade (RF13), carga (RP08), visual (RNF11), segurança e regressão (RF14) de uma versão consumidora. Inclui a prova do limite de contexto nos clientes e a nova rodada comparável do PuckBenchmark, com repetições e controle de cache.

## v1.11.0 — evals do agente, prova de autoria e coerência · status: lançado (v1.11.0)

Origem: análise do repositório de 07/12/2026 (fluxo, agentes, gates, RAG e evals). **Decisões do dono de 07/12/2026:** as melhorias formam uma única versão, antes da Base de conhecimento (renumerada para v1.12.0) e do MCP do Figma (v1.13.0); registrar e implementar; o Puck IA não recebe implementações novas, e as referências de reuso a ele continuam válidas.

- **Objetivo:** medir o agente com as ferramentas que ele usa (e não só o texto da skill), provar a autoria do parecer que o gate lê, endurecer o vermelho do TDD e alinhar a documentação ao código antes de crescer a base de conhecimento.
- **Aceite da versão:** aceite de cada task abaixo; CI completa verde no PR de promoção; rodada do Neo nas tasks críticas; `fechar-versao`. Tasks P2 sem implementação (T9, T11, T12) fecham com a decisão registrada.
- **Ordem:** T6, T5 e T4 no #159. T1 e T8 seguem juntos para validar o leitor e o isolamento de ponta a ponta. Depois seguem T7, T3, T2 e T10. Cada PR com até 30 arquivos para `dev`; as críticas passam pelo teste de prontidão do brief antes de codar.

| ID | Prioridade | Nível | Task | Aceite |
| --- | --- | --- | --- | --- |
| T1 | P0 | crítica | `executar-evals.py` com consultas de leitura mediadas pelo executor: o agente solicita `Read`, `Grep`, `Glob`, busca no acervo ou leitura do acervo sobre dados dos snapshots fixados; a evidência registra condição, leituras concluídas e lock | Cliente simulado prova consultas legítimas, recusa de operação fora do escopo e de leitura de links, orçamento, evidência sem texto e comparação somente em condições equivalentes |
| T2 | P0 | normal | Evals de código: alterações estruturadas numa cópia descartável, saída da execução em Docker comparada ao aceite externo pelo executor | Cliente simulado e Docker local com aceite ausente da fixture, rejeição de propostas fora da lista e limpeza das cópias |
| T3 | P0 | crítica | Autoria do parecer: o hook `SubagentStop` grava recibo com papel, tarefa, commit e hash da saída do subagente; o gate confere o hash do corpo | Ausência do recibo, alteração do corpo e divergência de papel, tarefa ou commit reprovam com autoria habilitada; lacuna do Codex documentada |
| T4 | P1 | crítica | `testes-falham-antes` com duas opções do `testes` no `gates.json`, desligadas por padrão para não prender o bootstrap: `base_verde` exige a suíte verde na base numa worktree temporária, e `codigos_falha` só aceita esses códigos no vermelho | Base vermelha reprova; código fora da lista (erro de coleta, import) reprova; worktree removida; configuração inválida recusa `iniciar` |
| T5 | P1 | normal | Regressão não crítica: `verificar-evidencia-evals.py` reprova a queda de metade ou mais das rodadas aprovadas de um caso, nas mesmas condições da evidência anterior | Testes de queda, empate, melhora e condições diferentes |
| T6 | P1 | normal | Coerência da documentação: tabela de hooks do README igual ao registro dos clientes (com teste), teto de 100 mil no Severino, âncoras quebradas, plano do Puck IA marcado como histórico, roadmap e CHANGELOG da `dev` alinhados à `main` | Teste de paridade README × `settings.json`/`hooks.json`; âncoras resolvem |
| T7 | P1 | crítica | Lint da stack na CI rápida do template (`scripts/ci/lint.sh` por stack), mantendo SAST e auditoria de dependências na CI completa | Teste do template: passo presente, script por stack, ausência do script reprova |
| T8 | P1 | normal | Leitor do acervo no Puck: `acervo.py` portado do Puck IA para o template de projeto (`--com-acervo`), com testes | Busca, sumário e seção; recusa de caminho fora do lock, hash divergente e lock malformado |
| T9 | P2 | — | Busca do acervo: FTS5, radical ou glossário pt-en só se o T1 mostrar erro de vocabulário | Decisão registrada com a evidência do T1 |
| T10 | P2 | crítica | Stacks PHP e Go (esqueleto e scripts de revisão); Java separado em Spring e Quarkus | Testes do template por stack, como os de Python, Node e Java |
| T11 | P2 | — | Notas de entrada `Engenharia/Papeis/*.md` citadas pelos 12 papéis: criar no lote da v1.12.0 ou retirar a referência | Decisão no refinamento da v1.12.0 |
| T12 | P2 | — | Cliente primário (INC-05) | Decisão do dono |

- **PRs da versão:** T4/T5/T6 (#159), T1/T8 (#161), T7 (#166), T2 (#167), T3 (#168) e T10, com PHP/Go (#169) e Spring/Quarkus (#170).
- **T9:** manter a busca atual. O #161 comprovou o contrato de consultas com dados sintéticos. Só reabrir a decisão sobre FTS5, radical ou glossário quando um eval representativo reproduzir uma falha de vocabulário.
- **T11:** planejar as notas de entrada dos papéis no refinamento editorial do lote 2 da v1.12.0, junto à consolidação do acervo no vault.
- **T12:** o dono definiu Claude Code como cliente principal e autorizou incluir Gemini como cliente adicional. Codex segue na matriz. A integração de execução e coleta do Gemini está no escopo da v1.14.0.
- **Fora do bloco:** implementações no Puck IA; redução de revisores (depende do baseline do INC-03); API paga.
- **Superfícies de risco:** hooks (T3), gates do fluxo (T4), template de CI (T7) e conteúdo externo do acervo que chega ao agente (T1, T8). Gate: rodada do Neo no PR de cada uma.
- **Recuperação:** reverter o PR da task; hooks e gates só valem depois de o dono reinstalar.

## Telemetria causal, eficiência de skills e paridade · status: proposta para refinamento (avaliação de 02/12/2026)

A avaliação técnica identificou lacunas que complementam os blocos já planejados de estabilização e evals. Este registro não antecipa a ordem das versões nem substitui o refinamento de cada bloco. O trace deve registrar metadados de execução disponíveis nos clientes; não deve capturar prompts, respostas, conteúdo de arquivos, segredos ou transcrições.

- **INC-01 — trace estruturado por etapa (P0; candidato à v1.8.x):** definir um esquema versionado e um gravador append-only em `.puck/traces/<card-id>.jsonl`, integrado aos pontos de fluxo e gates existentes. Registrar somente campos observáveis: identificadores de tarefa e fluxo, etapa, papel, cliente, modelo/esforço quando fornecidos, skills declaradas, arquivos lidos como caminhos relativos permitidos, tokens quando o cliente os expuser e resultado do gate. Campos indisponíveis ficam nulos, nunca inferidos. O diagnóstico causal (`CTX_MISSING`, `CTX_NOISE`, `SKILL_ROUTING`, `SKILL_RULE_GAP`, `MODEL_CAPABILITY`, `REASONING_DEPTH`, `TOOL_OR_ENV`) é uma classificação posterior, separada dos fatos e com origem explícita. **Aceite a refinar:** validação determinística do JSONL, associação consistente ao card e testes de que conteúdo de prompt, resposta, segredo e caminhos fora do escopo não são gravados.
  - **Fatia 1 (04/12/2026, crítica, escolhida pelo dono):** `registrar-trace.py` com esquema 1 fechado, sem campo de texto livre, gravado por `fluxo.py` e `registrar-gate.py` em `.puck/traces/<task>.jsonl`; `fluxo.py trace` valida e confere com o estado. A tarefa (`task_id`) faz as vezes do card até o INC-08. Ficam pendentes a captura por hooks de cliente (modelo, esforço, tokens, arquivos lidos), a classificação causal em registro separado e as decisões 1 e 2 abaixo. Contrato em [scripts](../agents/scripts/README.md#trace-do-fluxo-registrar-tracepy-inc-01). Mesclada no #127.
  - **Fatia 2 (04/12/2026, crítica):** o `guarda-gate` nega as ferramentas de escrita de arquivo na pasta de traces, como na de estado (N3 do Neo). Seguem pendentes o TOCTOU nas pastas de estado e de traces (N5) e a lista de permissão por campo quando os hooks preencherem `modelo`, `cliente`, `card_id` e `arquivos` (N4).
- **INC-02 — uso e retrabalho por skill (P1; candidato à v1.8.x):** ampliar a auditoria semanal para apresentar uso, custo observável e resultados por skill, distinguindo dado ausente de zero e evitando atribuir a uma skill tokens compartilhados por sessão sem indicar a sobreposição. Usar um período de observação acordado antes de propor consolidações; nenhuma skill é removida automaticamente. A higiene de branches deve seguir política própria do repositório e preservar branches com PR aberto.
- **INC-03 — risco e conjunto mínimo de revisores (P1; candidato à v1.8.x):** documentar uma matriz de risco baseada em diff e superfícies sensíveis (autenticação, autorização, infraestrutura, banco, segredos, hooks e CI), associando níveis a revisores obrigatórios. Neo continua obrigatório quando a política de segurança atual exigir. Validar custo e regressão com histórico antes de reduzir revisões; não definir limiares sem baseline.
  - **Matriz no classificador (04/12/2026):** `classificar-mudanca.py` devolve `revisores_minimos` por área sensível e nível (Neo em controles, autorização, segredos, dependências, infraestrutura e check de segurança; Yoda em contratos; Patrick Jane em crítica), com pisos críticos novos para segredos e infraestrutura; tabela em `agents/rules.md` com paridade por teste. É piso, não teto. Pendentes: baseline de custo e regressão (relatório do Spock) e qualquer redução de revisores, que dependem dela.
- **INC-04 — evals de regressão alimentadas por falhas reais (P0; complementar à v1.10.0/RF14):** manter smoke de PR separado da suíte versionada de regressão. Uma falha só vira caso permanente após sanitização, rubrica reproduzível e remoção de dados do projeto; cada correção de comportamento inclui caso de regressão quando houver reprodução segura. Exportação JSON/CSV deve preservar versões de skill, modelo e esforço sem exportar conteúdo confidencial.
  - **Fatia offline RF14 (04/12/2026):** `validar-evals.py` confere a estrutura do dataset no esquema 1, com testes e contrato em `agents/scripts/README.md`.
  - **Execução local RF14:** `executar-evals.py` usa duas ou mais rodadas com Claude sob autorização de chamadas, avaliação cega e evidência ligada ao commit e ao hash do dataset.
  - **Gate de evidências RF14:** a opção `--com-evals` instala a validação offline para o PR de promoção. Reprova evidência ausente, incompleta, divergente ou com falha crítica. Informa a variação de rodadas aprovadas por caso frente à evidência da branch de destino quando as condições coincidem. O aceite da v1.10.0 ainda requer prova de promoção no consumidor.
  - **Ensaio RF14 no consumidor de exemplo:** o [roteiro local](../agents/templates/ci/exemplos/rf14/README.md) passa evidência gerada pelo executor ao passo instalado pelo template. Confere comparação com a versão anterior, bloqueio de falha crítica e rejeição de saída incompleta ou ligada a outro commit. Usa um cliente sintético.
- **INC-05 — matriz de paridade dos clientes (P1):** [matriz versionada](guias/paridade-clientes.md) com papéis, aliases e registros de hooks de Claude Code e Codex. Claude Code é o cliente de referência. Codex continua acompanhado e Gemini entra como cliente adicional, com validação própria na v1.14.0. A conferência estática roda com `verificar-paridade-clientes.py --conferir`.
- **INC-06/07 — estabilidade, ZAP e gate de evals:** manter no escopo já descrito para v1.10.0/RF13–RF14. No refinamento, acrescentar isolamento de rede e credenciais descartáveis ao ambiente efêmero, teardown garantido e baseline de supressão ZAP com justificativa, responsável e expiração. O gate deve distinguir regressão crítica de variação estatística e emitir diagnóstico com evidência, sem transformar ruído de scanner em bloqueio silencioso.
  - **Ambiente efêmero RF13:** `--com-estabilidade` instala o executor para subida, migração, saúde e E2E com imagem local e relatório JSON. A skill `validar-estabilidade` orienta também restauração, rollback e carga. O aceite da v1.10.0 requer a prova com a aplicação de um consumidor.
  - **Confirmação da limpeza (INC-06):** o executor RF13 consulta o Docker após remover o contêiner e exige que a label daquela execução fique sem contêineres. Resíduo ou consulta malsucedida impedem o aceite da limpeza. A verificação com fixture sintética é local. A prova com a aplicação consumidora segue no aceite da versão.
  - **Medição da restauração RF13:** `--com-estabilidade` inclui uma [CLI para conferir os valores restaurados e as metas de RPO/RTO](../agents/templates/ci/README.md#medir-a-restauração-rpo-e-rto) com observações coletadas pelo consumidor. O relatório vincula o resultado ao commit e à imagem. O ensaio com a aplicação consumidora integra o aceite da v1.10.0.
  - **Prova de rollback RF13:** `--com-estabilidade` inclui uma [CLI para conferir o retorno à versão anterior](../agents/templates/ci/README.md#conferir-o-rollback-rf13), a saúde e a leitura e escrita sintéticas após a troca. O adaptador executa o rollback e coleta as observações. A prova com a aplicação consumidora integra o aceite da v1.10.0.
  - **Conferência conjunta RF13:** `--com-estabilidade` inclui uma [CLI para conferir os relatórios do candidato](../agents/templates/ci/README.md#conferir-o-conjunto-de-evidências-rf13). A CLI vincula o ambiente, a restauração e o rollback ao mesmo commit e imagem e exige códigos de saída e resultados aprovados nas provas aplicáveis. O ensaio com aplicação consumidora integra o aceite da v1.10.0.
  - **Ensaio RF13 no consumidor de exemplo:** o [roteiro reproduzível com SQLite](../agents/templates/ci/exemplos/rf13/README.md) executa as CLIs instaladas pelo template. Cobre migração, saúde, E2E, perda, restauração por valor e retorno à imagem anterior com leitura e escrita. A evidência de promoção da v1.10.0 deve ser coletada no projeto consumidor escolhido para a versão.
  - **Carga RP08:** `--com-estabilidade` inclui um ensaio HTTP local aplicável às stacks do template, com taxa fixa, p95/p99 e perdas comparados às metas do PRD. O [contrato de carga](../agents/templates/ci/README.md#carga-http-local-rp08) descreve os limites e o relatório. A prova de carga da aplicação consumidora integra o aceite da v1.10.0.
  - **Carga RP08 no consumidor de exemplo:** o [roteiro SQLite](../agents/templates/ci/exemplos/rf13/README.md#carga-sustentada-rp08) roda o medidor instalado durante 30 minutos no loopback, vincula o relatório ao candidato RF13 e confirma a limpeza. As metas e os dados são sintéticos. A promoção usa a carga representativa do projeto consumidor da versão.
- **INC-08 — rastreabilidade Plane → PR → trace (P1; candidato à v2.0.0):** propagar um identificador estável de card pelo fluxo e vincular gates, traces e evals à entrega. O vínculo pode ser automático quando as integrações permitirem; os dados exibidos no Plane devem ser um resumo sem conteúdo de conversa ou segredos.

### Evidências de promoção na v1.10.0

- A skill [`fechar-versao`](../agents/skills/fechar-versao/SKILL.md#evidências-da-promoção) exige aprovação das provas aplicáveis de estabilidade, carga, visual, segurança e evals antes da revisão humana. Cada prova fica vinculada ao candidato. A execução em um projeto consumidor continua pendente no aceite da versão.
- **Ensaio visual RNF11:** o [roteiro local](../agents/templates/ci/exemplos/rnf11/README.md) instala o design num consumidor temporário e gera capturas da demonstração em Chromium nos cinco temas, em claro e escuro, a 360 e 1280 px. Confere contraste dos tokens, rolagem horizontal, foco inicial, tamanho do botão primário e movimento reduzido. A prova de promoção usa as páginas do consumidor da versão.

### Orçamento de sessão na v1.10.0

- **RF22 e RNF06:** a guarda local avisa a partir de 80 mil tokens de entrada e restringe ferramentas acima de 100 mil. O Codex também recusa novos pedidos acima do teto e orienta o handoff no evento de parada. [Contrato da guarda](guias/hooks-e-memoria.md#orçamento-de-sessão-rf22-e-rnf06). A execução real nos clientes, a separação das sessões de trabalho crítico, o encerramento pela proxy e a medição da meta média compõem o aceite do bloco.

### Fase por turno na v1.10.0 (RF07/RF24)

- **Sem hook `registrar-turno` (decisão do dono de 05/12/2026):** o `monitor-tokens.py --traces-repo RAIZ` deriva janelas de etapa do trace do fluxo (INC-01) e atribui a fase ao turno com o mesmo `task_id`; a janela explícita prevalece e o relatório separa as duas origens. [Contrato](guias/tokens-e-spock.md#fase-pelo-trace-do-fluxo-rf07-sem-hook). Turno sem `task_id` (comum na sessão principal) segue sem fase até o INC-08; a meta de 90% de fase conhecida e o agregado com a proxy (RF24, v2.0.0) seguem para medição.

A [análise técnica completa](analises/puck-roadmap-2026-12-02.md) reúne a avaliação de maturidade, os achados A1–A6, os entregáveis e critérios de aceite de INC-01 a INC-08 nos marcos propostos, a matriz de diagnóstico e os limites da inspeção. O mesmo documento registra propostas de perfis opcionais para jogos, marketing, mobile e agentes de IA, com MCPs a avaliar, papéis, skills e critérios de aceite para os pilotos.

### Decisões e provas necessárias no refinamento

1. Confirmar quais campos cada cliente realmente fornece e como representar ausência sem coletar transcript.
2. Definir retenção, permissões e exclusão dos traces, além da política para identificadores e caminhos.
3. Medir baseline de custo, retrabalho e regressões antes de alterar roteamento ou número de revisores.
4. Usar Claude Code como referência e registrar as limitações verificadas de Codex e Gemini à medida que cada integração for validada.
5. Reaproveitar RF13/RF14 e as tarefas de evals já listadas, evitando duplicar entregáveis no roadmap.

## Conexão com o MCP do Figma para documentação do produto · status: planejado na v1.13.0, não iniciado (registrado em 28/11/2026; versão definida em 02/12/2026 e renumerada em 07/12/2026)

Pedido do dono: conectar o MCP do Figma para usar quando for preciso documentar o produto. Em 02/12/2026 o dono pediu uma versão para o bloco: fica na v1.12.0, depois da Base de conhecimento (v1.11.0) e antes da v2.0.0. Em 07/12/2026 a v1.11.0 passou a ser a das melhorias da análise, e o bloco foi renumerado para v1.13.0, depois da Base de conhecimento (v1.12.0). **Nada deste bloco está autorizado a implementar** antes do refinamento da versão.

- **A definir no refinamento:** quais documentos usam o Figma (diagramas, fluxos, telas); clientes cobertos (Claude, Codex); quais papéis acessam (Zima Blue, Tyrion) e com que escrita; onde fica o vínculo entre o documento no repositório e o arquivo no Figma; plano ou custo exigido.
- **Antes de liberar a agentes:** revisão do Neo (credencial, escrita externa e envio de conteúdo do projeto ao Figma).
- **Ponto de partida:** um conector do Figma já aparece numa sessão do Claude Code (28/11/2026); não foi testado.

## v1.14.0 — análise de evals, consumo de tokens e retrabalho do fluxo · status: planejado na v1.14.0, não iniciado (registrado em 08/12/2026)

Pedido do dono de 08/12/2026: criar uma versão dedicada a ampliar a coleta e a análise das evals e da telemetria do fluxo, depois da v1.13.0 (MCP do Figma) e sem renumerar as versões anteriores. **Nada deste bloco está autorizado a implementar** antes do refinamento da versão.

- **Objetivo:** transformar os dados de evals e traces em meios práticos de análise para responder quanto de tokens está sendo gasto, para onde esse consumo vai, qual etapa do projeto dá mais trabalho e qual é o nível de retrabalho — chegando com evidência à conclusão de quais partes do fluxo funcionam bem e onde há gargalo.
- **Dimensões de coleta ampliada:**
  - **Por agente de IA (cliente):** ampliar coleta e comparação para **Claude**, **Codex** e **Gemini**, distinguindo dado ausente de zero quando um cliente não expuser determinado campo.
  - **Por agente especializado do projeto (papel):** consolidar execuções, aprovação, tokens, latência e retrabalho por papel (ex.: Neo, Yoda, Patrick Jane, Sherlock, Tyrion, Spock).
  - **Por skill:** uso, taxa de aprovação/regressão, custo observável e retrabalho por skill, sinalizando sobreposição quando tokens forem compartilhados na sessão (alinhado ao INC-02).
  - **Destino dos tokens por tipo de trabalho:** quebrar o consumo de tokens entre **geração de documentação**, **código**, **análise/revisão** e **testes**.
  - **Esforço por etapa do fluxo:** evidenciar qual etapa do projeto consome mais tokens, chamadas e tempo (`refinar`, `testes`, `implementar`, `entregar`, `revisar`, `integrar`, descoberta e planejamento).
  - **Nível de retrabalho e saúde do fluxo:** medir reprovações em gates, rodadas extras de revisão com bloqueantes, falhas recorrentes e taxa de aprovação de primeira, produzindo diagnóstico objetivo de quais partes do fluxo estão saudáveis e quais precisam de ajuste.
- **Medições complementares (pedido do dono de 24/12/2026):** vêm da especificação "Íris v2.1, laboratório pessoal", que deixa de ser um projeto à parte porque repetia a coleta deste repositório. São quatro acréscimos, todos com dado declarado ou observado, nunca inferido:
  - **Tarefa fechada ou conversacional:** marcar no quadro (`contexto-tarefa.py novo`) se objetivo e aceite estavam definidos antes de começar e a tarefa dispensa decisões do dono no meio. Aceite: o relatório separa os dois grupos; tarefa sem marcação aparece como `n/d`.
  - **Esforço humano em faixas:** informar no encerramento até 5, 5–15, 15–30, 30–60 ou mais de 60 minutos. Aceite: campo opcional, exibido com o total de tarefas sem resposta; não estimar por teclado, presença ou duração da sessão.
  - **Regressões em 7 dias:** ligar um defeito à tarefa que o causou, dentro da janela de 7 dias após o aceite. Aceite: tarefa com menos de 7 dias aparece como "em observação", fora da taxa.
  - **Comparação pareada de modelos:** executar a mesma tarefa fechada, do mesmo commit e em worktrees separados, com dois modelos ou papéis, alternando a ordem. Primeira pergunta: o implementador em modelo básico gera retrabalho que anula a economia? Aceite: o relatório mostra tokens, tempo, retrabalho e tamanho da amostra por par, sem declarar vencedor com amostra pequena. Tarefas críticas ficam de fora.
- **Meios de análise das evals:**
  - Ferramenta/relatório comparável (JSON/Markdown/CSV) cruzando evidências de evals (`evals/evidencia.json`), traces do fluxo (`.puck/traces/*.jsonl`) e medições do `monitor-tokens.py`.
  - Comparação histórica de **tokens** (`input`, `output`, cache) e **latência** (`duracao_ms`) entre versões, aproveitando os campos já gravados na evidência e hoje não analisados pelo verificador.
- **A definir no refinamento:**
  - Adaptadores de execução/coleta para `codex` e `gemini` (além de `claude`), preservando isolamento e execução sem credenciais indevidas.
  - Regra determinística para classificar tokens entre documentação, código, análise e testes usando apenas metadados (etapa, skill, papel e caminhos relativos), sem ler prompts, respostas ou conteúdo de arquivos.
  - Definição operacional das métricas de retrabalho e tamanho mínimo de amostra antes de concluir sobre eficiência de etapas ou skills.
  - Integração com INC-01, INC-02 e INC-04 para evitar duplicação de coletores e esquemas.
  - Onde gravar os quatro campos novos (quadro, coletor de tokens ou ambos), com migração aditiva do banco local, e o limite de custo da comparação pareada, que consome assinatura.
- **Superfícies de risco:** adaptadores de CLI (`claude`, `codex`, `gemini`), leitura de traces/transcrições locais e exportação de relatórios sem vazamento de segredos ou conteúdo privado (Neo).

## v1.15.0 — fluxo padrão de especificação, quadro e estabilização · status: planejado na v1.15.0, não iniciado (registrado em 10/12/2026)

Pedido do dono de 10/12/2026: antes de codar, o projeto já deve ter especificação, esboço do escopo e das versões. Fica depois da v1.14.0, sem renumerar as anteriores, e depende da v1.13.0 (MCP do Figma). Vem **antes da criação do projeto Rastro** (decisão do dono de 10/12/2026): o Rastro será o primeiro projeto criado já com este fluxo padrão, e a prova real do Plane acontece nele. **Nada deste bloco está autorizado a implementar** antes do refinamento da versão.

- **Quadro e documentação ativos por padrão:** a opção do kanban (Plane, via `gerir-quadro`) e a documentação (hook `documentar-projeto`, hoje opt-in por `.puck-documentacao.json`) passam a vir ligadas no `adequar-projeto`/`criar-projeto`, com desligamento explícito por projeto.
- **Fluxo padrão antes do código:** arquitetura (`gerar-hld`/`gerar-adr`, Yoda) → escopo e requisitos (`gerar-prd`, Sherlock) → roadmap por versão (`escrever-card`) → design (Figma, Zima Blue) e cards no Plane. Implementação só começa com essas etapas aceitas ou dispensadas com motivo.
- **Gatilhos por estado do quadro:** cada estado do Plane (Planejado, Refinando, Pronto para iniciar, Implementado, Testado, Entregue, Bloqueado) aciona o papel e a skill correspondentes (ex.: Refinando → `refinar-tarefa`; Implementado → testes e CI; Testado → revisão do bloco).
- **Refinamento gera card com plano de testes:** por padrão, todo refinamento produz os cards com o plano de testes (`planejar-testes`: casos `TC-xxx`, categorias, massa e aceite), validados por `validar-card`/rastreabilidade.
- **Etapa de estabilização em todo lançamento de versão:** entre o fim das tasks em `dev` e a promoção `dev → main`, com testes E2E via Playwright (`e2e-testing`) quando houver interface ou fluxo de navegador e pentest (`pentest`, Mr. Robot, triagem do Neo) quando a versão tocar superfície de segurança; a `fechar-versao` passa a exigir a etapa concluída ou dispensada com motivo registrado.
- **Calibrar o pentest contra um alvo de referência (pedido do dono de 10/12/2026):** usar o [OWASP Juice Shop](https://github.com/juice-shop/juice-shop), aplicação vulnerável de propósito, como alvo da etapa de estabilização, para conferir se a skill `pentest`, o Mr. Robot e o CI de pentest (`templates/ci/pentest`) encontram as falhas conhecidas e medir o que escapa. Só em ambiente efêmero e isolado, com saída de rede restrita e autorização do dono; nada é executado antes do refinamento. O ARTEX segue só como referência de leitura (seção "Avaliar o ARTEX nos testes de segurança").
- **Ferramentas de pentest por função (pedido do dono de 10/12/2026):** passar de referência de leitura a candidatas de execução na etapa de estabilização, cada uma acionada só quando a superfície da versão pedir: [XSStrike](https://github.com/s0md3v/XSStrike) para XSS na interface; [SSTImap](https://github.com/vladko312/SSTImap) para injeção de template no servidor; [AdaptixC2](https://github.com/Adaptix-Framework/AdaptixC2) para validar se o monitoramento de rede e de endpoints detecta atividade de pós-exploração; [atomic-operator](https://github.com/mclovin137/atomic-operator) para provar que um controle de detecção respondeu. Regras: execução só pelo Mr. Robot, no ambiente efêmero e contra o alvo próprio (Juice Shop ou o projeto em teste), com allowlist, saída de rede restrita e autorização do dono por rodada; versão fixada por commit ou digest e licença conferida antes de adotar; triagem dos achados pelo Neo. O AdaptixC2 é um framework de comando e controle: fica restrito a laboratório isolado, sem alcance a rede real, e exige revisão do Neo antes de entrar no template. **A definir:** como cada ferramenta entra no `templates/ci/pentest` e no `guarda-acionamento-pentest.sh`, e o critério que liga a superfície alterada à ferramenta. **A definir:** versão fixada do Juice Shop e licença, forma de subir o alvo (contêiner por digest), quais desafios contam como linha de base e como guardar o resultado sem publicar dado sensível.
- **A definir no refinamento:** como o gatilho por estado chega ao agente (consulta ao quadro no início da sessão, hook ou CI), sem escrita por agente antes da revisão do Neo (D4 da v1.8.0); critério objetivo de "pentest necessário" e de "E2E aplicável"; padrão para projetos sem interface ou sem Plane; custo do Plane e do Figma; migração dos projetos já adequados.
- **Superfícies de risco:** credenciais e escrita externa no Plane e no Figma, hooks e gates novos, pentest em ambiente efêmero (Neo e Mr. Robot).

## v1.16.0 — memória dos agentes: separar tipos e fechar o ciclo de consolidação · status: planejado na v1.16.0, não iniciado (registrado em 10/12/2026)

Origem: análise de 10/12/2026 do uso de memória no Puck pelos três tipos de memória de longo prazo de agentes (episódica, semântica e procedural; taxonomia do CoALA, Sumers et al., 2023). Pedido do dono de 10/12/2026: registrar como item do roadmap. Fica depois da v1.15.0, sem renumerar as anteriores; reordenar, ou antecipar M1 e M2 (correções pequenas) para a v1.11.0, é decisão do dono. **Nada deste bloco está autorizado a implementar** antes do refinamento da versão.

- **Diagnóstico:** a memória procedural (`agents/AGENTS.md`, `agents/rules.md`, skills e hooks versionados) e a de trabalho (orçamento de sessão, quadro `.contexto`) estão bem resolvidas; a semântica tem boa base no acervo (snapshot com lock, proveniência, estado `vigente`/`substituída`); a escrita na memória já fica restrita à sessão principal e aos papéis livres. O ponto fraco é o ciclo de consolidação: os hooks do ai-memory capturam os episódios, mas quase nada os transforma em conhecimento semântico ou em regra.
- **Objetivo:** cada tipo de conhecimento no canal certo, uma fonte de verdade por tipo de decisão e um ciclo explícito episódio → fato/armadilha → regra, sem regra nova aplicada sem revisão.
- **Aceite da versão:** aceite de cada task abaixo; CI completa verde no PR de promoção; rodada do Neo nas tasks que tocam hooks, MCP ou escrita na memória; `fechar-versao`.

| ID | Prioridade | Nível | Task | Aceite |
| --- | --- | --- | --- | --- |
| M1 | P0 | normal | Separar handoff de decisão no encerramento: `rules.md` (Subagentes e várias sessões), `agents/AGENTS.md`, skill `contexto-tarefa` e a mensagem de `contexto-tarefa.py encerrar` hoje mandam as decisões duráveis para **um handoff**, que é de uso único (consumido no SessionStart, conforme `ai-memory-handoff`). Estado e próximo passo seguem no handoff; decisão + motivo e armadilhas vão para página durável (`decisions/`, `gotchas/`) ou ADR no repositório | Texto das quatro fontes coerente; teste de `encerrar` confere a orientação separada; nenhuma fonte manda decisão durável só para handoff |
| M2 | P0 | leve | Contradição na regra canônica: `rules.md#economia-de-contexto` ainda descreve `alerta-sessao-longa.py` (avisos em 120k/150k, nunca bloqueia), mas o hook registrado é `guarda-orcamento-sessao.py` (aviso a partir de 80k, restrição acima de 100k), conforme `docs/guias/hooks-e-memoria.md` | `rules.md` alinhado ao hook instalado; teste de paridade entre os limites citados em `rules.md` e os do hook |
| M3 | P1 | crítica | Consolidação episódica → semântica: nenhum script ou skill do fluxo chama `memory_consolidate`, `memory_auto_improve`, `memory_lint` ou `memory_forget_sweep`, e `infra/memoria/compose.yml` não configura provedor de LLM (a consolidação automática no PreCompact/SessionEnd depende dele). Decidir entre configurar o provedor no servidor ou a consolidação pelo próprio agente (rota já prevista em `ai-memory-durable-pages`), executada no `fechar-versao` | Decisão registrada; rodada de consolidação e de `memory_lint` comprovada numa versão real; sem API paga sem autorização do dono |
| M4 | P1 | normal | Ponte episódica → procedural por qualidade, não só por custo: a rotina do Spock propõe ajustes a partir de tokens; achados de revisão (corrigir/contestar), retrabalho e falhas recorrentes de CI não geram proposta de regra. Revisão de lições por versão no `fechar-versao`: padrão repetido vira `gotchas/` ou proposta de linha em `rules.md`/skill, sempre por PR com revisão | Seção de lições no relatório de `fechar-versao`; proposta de regra só por PR; critério de recorrência definido (ex.: mesmo achado em 2+ PRs) |
| M5 | P1 | normal | Uma fonte de verdade por tipo de decisão: hoje decisões podem estar em `docs/adr/`, `decisions/` do ai-memory, notas do acervo e no próprio roadmap. Definir precedência (proposta: ADR no repositório é a fonte; o ai-memory guarda ponteiro e resumo para busca) e o vínculo recíproco | Regra de precedência em `rules.md`; `ai-memory-durable-pages` e `gerar-adr` coerentes com ela |
| M6 | P2 | normal | Usar a memória episódica como exemplo: `memory_feedback` nunca é chamado (os pesos de retenção não são ajustados) e trajetórias bem-sucedidas parecidas não são recuperadas como exemplo para a tarefa atual | Decisão registrada; se adotado, medido com `rodar-evals` com e sem os exemplos recuperados |

- **A definir no refinamento:** provedor e custo da consolidação no servidor (M3); quem roda consolidação e lint (sessão principal, Tyrion ou Spock) e com que escrita; formato e lugar do relatório de lições (M4); migração das decisões já gravadas em handoffs e no roadmap (M5).
- **Fora do bloco:** trocar o ai-memory por outro servidor de memória; escrita na memória por papéis restritos; regra nova aplicada automaticamente sem PR.
- **Superfícies de risco:** escrita persistente na memória que chega a outros agentes como contexto (envenenamento de memória), configuração do servidor ai-memory, hooks e skills globais (Neo).
- **Recuperação:** reverter o PR da task; mudanças de hook e de configuração só valem depois de o dono reinstalar; páginas do ai-memory têm checkpoint (`memory_restore_page`).

## Base de conhecimento — alimentar o acervo (T-155) · status: em andamento na v1.12.0 (refinada e lote 1 validado em 08/12/2026)

Refinada e iniciada com autorização do dono em 08/12/2026 ([análise, fontes e evidências](analises/v1-12-0-base-conhecimento.md)); cada lote passa por refinamento antes de começar. **Padronização editorial (08/12/2026):** a base é referenciada operacionalmente como **Base do Puck** (vault `SecondBrain/Bases/Puck`), preservando "Puck IA" apenas como proveniência histórica.

- **Entregue no lote 1 (`V112-BASE`):** (1) reconciliação das lacunas (11 casos distintos / 15 registros); (2) diagnóstico visual de `docs/referencias/livros.pdf` (JPEG 600 DPI sem camada de texto, 13 obras catalogadas pela pág. 1) e identificação dos 22 ADRs de `Cris042/Prospero` @ `398130d`; (3) validador determinístico `agents/scripts/validar-nota-acervo.py` com testes TDD; (4) **12 cartões atômicos** em `SecondBrain/Bases/Puck/Engenharia/Cartoes/` (`estado: rascunho`, 2,4–3,0 KB, 12/12 aprovados pelo validador, sem expor dados privados de `PuckBenchmark`).
- **Pendente na v1.12.0:** revisão editorial e promoção do novo commit/lock do vault pelo dono; rodada comparativa de evals (`sem-base` vs `com-base`) após a integração de T1+T8 da v1.11.0 na `dev`.
- **Lote 2 (proposto em 08/12/2026 — fonte única no Obsidian, sem duplicar `agents/playbooks/`):** após a entrada de T1+T8 (`acervo.py`) em `dev` e a promoção do lock do vault, registrar ADR para aposentar `agents/playbooks/` como base paralela: (1) absorver no vault `SecondBrain/Bases/Puck` o delta útil de `playbook-backend.md`, `playbook-coesao-acoplamento.md`, `playbook-database.md`, `playbook-security.md` e `playbook-sre.md` (sem duplicar `Engenharia/Guias/`), mantendo no Puck apenas o contrato mínimo executável (`AGENTS.md`, `rules.md`, `SKILL.md` e taxonomia documental curta); (2) prever fallback global do leitor `acervo.py` para projetos sem `.acervo.json` e degradação explícita em ambientes sem acesso ao vault (CI/sandbox); (3) atualizar referências nas skills (`padroes-backend`, `performance-audit`, `gerar-prd`, `gerar-hld`, `gerar-adr`), `tyrion.md` e `manutencao/verificar-config.py`, removendo `agents/playbooks/` após validar ausência de regressão nos evals. Passa por refinamento antes de implementar.

Origem: card **T-155 "Alimentar a base: fontes e lacunas priorizadas por evidência"** do Puck IA (Plane, projeto MACIN, estado Planejado, atualizado em 24/11/2026; criado em 21/11/2026 no épico E-AJ do Kanban local, arquivo `docs/historico/kanban-quadro-2026-11-24.json`).

### Objetivo e motivo

- **Escopo:** levantar e incorporar conhecimento novo ao acervo do Obsidian, pelas fontes já selecionadas, começando pelas lacunas medidas, para dar mais contexto aos agentes.
- **Motivo:** a linha de base apontou "fonte ausente" como causa dominante de erro (14 casos, segundo o card). A base cresce só em incrementos medidos (decisão 1 do ajuste de fluxo de 19/11, AJ-19NOV).
- **Resultado esperado:** menos casos com causa "fonte ausente" e/ou menos tokens por caso, sem falha crítica, medido contra a linha de base congelada.

### Lacunas conhecidas

- Causa "fonte ausente": 14 casos no card. Conferência de 27/11 no JSON da linha de base: 15 registros (caso e rodada) em 11 casos distintos: `PERF-01`, `PERF-04`, `PERF-05`, `QUAL-02`, `QUAL-03`, `QUAL-04`, `QUAL-05`, `SEC-01`, `SEC-03`, `SEC-06`, `SEC-07`. Reconciliar as contagens no refinamento, antes de priorizar.
- IDs internos de catálogo esperados por casos: `SEC02`, `D02`, `Q-K04`.
- Trechos de código de snapshot externo esperados por `QUAL-03` e `QUAL-04`.
- Seis ADRs do Prospero lidos parcialmente e sem identificação.
- Ferramentas por linguagem a confirmar em documentação oficial.

Parte pode ter sido atendida depois da linha de base (lotes KB-v1 e T-149); conferir antes de repetir trabalho.

### Fontes

| Fonte (selecionada no card) | Estado em 18/11 e limite |
|---|---|
| PDF Caderno (478 páginas, 19.981.973 bytes) | Índice de primeiras linhas candidatas; falta curadoria por tema com trecho, hash e página |
| PDF Livros (247 páginas, 115.838.009 bytes) | Sem índice textual completo (extração encerrada com código 137, causa não diagnosticada); sem OCR |
| Caderno em Markdown (155 capturas, SHA-256 `823e4adb…4112232`) | No acervo; edição distinta do PDF; algumas afirmações exigiram correção |
| Artigos do Akita (`akitaonrails.com`) | Seleção por tema; site não lido por inteiro; resenha não comprova leitura do livro |
| Playbooks do Minerva (5, 98 seções; `Cris042/Minerva` @ `76a991d`) | Referência, sem importar obrigações |
| `Cris042/MinervaFinancas` @ `34fc98a` | Código e testes inspecionados, não executados |
| `Cris042/Prospero` @ `398130d` | Idem; catálogo de ADRs |
| `mclovin137/Freya` @ `f67792f` | Idem |
| PuckBenchmark @ `0d5e19d` | Privado e sem licença identificada: não publicar nem copiar código |
| Documentação oficial das ferramentas | OWASP ASVS 5.0.0, Cheat Sheets e WSTG; OpenSSF Scorecard; OpenTelemetry; Prometheus; Google SRE; PostgreSQL; Python; pytest; Hypothesis; Playwright; ISTQB; conferir a versão em uso |

Os PDFs originais ficam em `docs/referencias/` no checkout do Puck IA, com cópias locais por hash em `~/.local/share/puck-ia/fontes-pdf/`. Não há cópia comprovada fora da máquina, e o backup Git do acervo não os inclui.

Inventários no acervo (`Engenharia/Analises/`): `Equipe - agentes e subagentes.md`, `Fontes e limites da base.md`, `Fontes externas selecionadas.md`, `Fontes PDF.json`, `Repositorios de referencia.json`, `Fontes - repositorios selecionados.json`, `Fontes globais de seguranca.json`, `Fontes de planejamento de testes.json`, `Fontes e roteamento dos especialistas.json`, `Catalogo de seguranca.json`, `Catalogo de desempenho.json` e `Lacunas e evals de planejamento.md`. As referências externas sem licença localizada servem só de evidência de leitura.

### O que aprofundar por papel

Da nota de equipe de 18/11, com os papéis atuais (Atlas passou ao McQueen; Hórus virou a skill `observabilidade`; redes passaram do Neo ao Jarvis).

| Papel | Aprofundar | Onde buscar |
|---|---|---|
| Oráculo | Lacunas e dependências do projeto | Fontes canônicas e critérios de aceite do dono |
| Yoda | Trade-offs e aplicação real | Código e contratos, documentação oficial, Akita, trechos verificáveis dos PDFs |
| Neo | Autorização, isolamento, agentes, cadeia de suprimentos, legislação | OWASP, documentação oficial, ANPD/Planalto conforme jurisdição, provas locais autorizadas |
| Sherlock | Regras e motivos ausentes | Perguntas ao dono com origem registrada; padrões de especificação; evidências do projeto |
| Patrick Jane | Ground truth, falhas críticas, resultados de evals | Contratos, testes autorizados, ISTQB, pytest, Hypothesis, Playwright |
| Zima Blue | Jornadas, acessibilidade, estados | Requisitos, pesquisa com usuários, WCAG/W3C, Figma, documentação dos componentes |
| Tyrion | Como e por quê, com prova | ADRs, PRs, código, decisões humanas, C4 oficial |
| Severino | Aplicação na stack real | Documentação da versão instalada, código do projeto, referências com licença conferida |
| Mr. Robot | Casos ofensivos reproduzíveis | OWASP WSTG/ASVS e ferramentas fixadas, só em escopo efêmero aprovado |
| Jarvis | Falha, recuperação, capacidade, implantação | Configuração real, runbooks, documentação da infraestrutura, exercícios autorizados |
| Spock | Medição comparável | Metadados locais (janela, amostra, denominadores); dado ausente é n/d |
| McQueen | CPU, memória, I/O, contenção; planos, locks, isolamento | Akita, documentação do runtime, banco e ORM, workloads reproduzíveis, PDFs |
| Observabilidade (skill) | Cardinalidade, perdas, sampling, SLO | Documentação oficial, instrumentação real, incidentes; sem números universais |

### Tasks, na ordem do card

1. Priorizar as lacunas por impacto medido.
2. Selecionar a fonte de cada lacuna e conferir licença e proveniência.
3. Gravar as notas atômicas com `curar-fonte`: licença, versão e proveniência conferidas, 2 a 6 KB, cabeçalho padrão, sem executar código externo.
4. Reexecutar os casos do domínio, comparar com a linha de base e manter ou reverter; parar após 2 lotes sem melhora.
5. Registrar resultado e evidência.

### Requisitos não funcionais

- Fonte externa é dado não confiável; nenhum código externo é executado.
- Notas editadas no vault só chegam aos agentes pelo lote editorial, que promove o lock (ADR 013 do Puck IA).
- Sem API paga. A busca só evolui (FTS5, glossário pt-en) se aparecerem erros de vocabulário ou idioma.
- Prioridade: segurança > desempenho > qualidade > tempo. Inferência só por CLIs elegíveis com assinatura.

### Linha de base e medições anteriores

Linha de base de 19/11: `docs/evidencias/evals/linha-base-2026-11-19.json` do Puck IA (lock `ded2eb5`, Puck `4e0fff2`, 22 casos × 2 rodadas): 21 acertos em 44, 0 falha crítica. Executor `scripts/rodar_linha_base.py`, com o agente dono em modo de leitura e avaliador cego.

| Domínio | Linha de base | Após lote KB-v1 | Leitura |
|---|---|---|---|
| Qualidade | 0/10 | 4/9 (1 par não executado) | Contexto caiu de 131,8 mil para 105,8 mil |
| Segurança | 10/18 | 9/16 (2 pares não executados) | Sem ganho comprovado |
| Desempenho | 9/12 | 10/12 | Dentro do ruído; contexto subiu 14% |

Depois, com o lock `12503f8`, `QUAL-03` e `QUAL-04` fizeram 4/4 quando o Yoda consultou o acervo (T-149). Amostras pequenas e avaliador modelo: servem para comparar lotes.

### Relacionados e dependências

- **T-144** (Planejado): lotes dos domínios testes, arquitetura e IA/agentes. Os lotes ficam nela; a T-155 trata das fontes.
- **KB-v1:** previa frontmatter validado na CI, camadas ativa/fonte/histórico no lock, notas de entrada por papel, cartões atômicos dos cinco conceitos mais lidos, restauração por hash e um lock por versão. No lock `12503f8` não há arquivos em `Engenharia/Papeis/` nem em `Engenharia/Cartoes/`, citados como "planejados" em `agents/agentes/*.md`.
- **Fora da T-155:** converter a base em skills por tema (T-073) e conferir as fontes do ebook na página publicada (T-119).
- **No Puck:** a v1.6.0 (T7) libera a leitura do acervo e da ai-memory a todos os papéis. Este repositório não tem `scripts/acervo.py` nem o executor `rodar_linha_base.py`; definir no refinamento onde editar, medir e promover o lock (Puck IA ou Puck).
- **Referências de reuso:** [`scripts/rodar_linha_base.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/scripts/rodar_linha_base.py), [`scripts/validar_evals.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/scripts/validar_evals.py), [`scripts/acervo.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/scripts/acervo.py), [`scripts/verificar_acervo_ci.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/scripts/verificar_acervo_ci.py), [`scripts/referencias_pdf.py`](https://github.com/mclovin137/puck-ia/blob/101ca1d/scripts/referencias_pdf.py) e [`linha de base`](https://github.com/mclovin137/puck-ia/blob/101ca1d/docs/evidencias/evals/linha-base-2026-11-19.json); limites em [analises/reuso-puck-ia.md](analises/reuso-puck-ia.md).
- **Superfícies de risco:** conteúdo externo que chega ao contexto dos agentes (injeção de instrução), licença e privacidade (Neo).

## Avaliar o ARTEX nos testes de segurança · status: avaliação concluída na v1.10.0, melhoria documental adotada (registrado em 27/11/2026; versão definida em 01/12/2026)

Pedido do dono de 27/11/2026: ver se o Puck pode **usar** o [BaaRai/ARTEX](https://github.com/BaaRai/ARTEX) nos testes de segurança dos projetos ou **adaptar** alguma parte. É uma avaliação: nada autoriza instalar, executar, copiar código, gerar custo ou testar um alvo. Em 01/12/2026 o dono pôs a avaliação na v1.10.0; ela passa pelo refinamento da versão e as restrições abaixo continuam valendo.

- **O que o repositório declara (leitura de 27/11, commit `e5c7bfc`, última release v0.7.0 de 21/11; não comprovado por nós):** pentest autônomo com agentes, auto-hospedado, em Go com PostgreSQL e interface web; escopo e bloqueios por regra, aprovação humana, orçamentos, achados ligados a requisição e resposta capturadas, proxy que grava o tráfego e MCP. Modelos por API compatível com Anthropic ou OpenAI, ou Ollama local. Fontes: [README](https://github.com/BaaRai/ARTEX/blob/e5c7bfcbdd893db26c08f0b004e0169b4ab6ca85/README.md) e [SECURITY](https://github.com/BaaRai/ARTEX/blob/e5c7bfcbdd893db26c08f0b004e0169b4ab6ca85/SECURITY.md).
- **Relação com o Puck:** faz parte da v1.10.0 (ambiente efêmero e pentest), ao lado das skills `pentest` e `security-audit`, de `templates/ci/pentest` e do `guarda-acionamento-pentest.sh`. Não substitui o Neo nem o Mr. Robot.
- **Referências documentais complementares para a v1.10.0:**
  - [XSStrike](https://github.com/s0md3v/XSStrike) — revisão da cobertura de XSS na interface.
  - [SSTImap](https://github.com/vladko312/SSTImap) — revisão das fronteiras de segurança em mecanismos de templates no servidor.
  - [AdaptixC2](https://github.com/Adaptix-Framework/AdaptixC2) — contexto para revisar a cobertura defensiva de monitoramento de rede e endpoints.
  - [atomic-operator](https://github.com/mclovin137/atomic-operator) — referência para organizar a evidência de que um controle de detecção respondeu como esperado.
- **Seleção por etapa.** Partir da superfície alterada, do risco e da evidência que a CI e a revisão já entregam. Consultar uma referência só quando ela ajudar a responder a uma lacuna de cobertura concreta. Encerrar a consulta quando houver evidência suficiente para decidir. Esses links são fontes de leitura e ficam sujeitos às restrições de adoção e execução deste item.
- **Pontos a resolver antes de qualquer execução:**
  - **Licença AGPL-3.0**, com termos adicionais dos mantenedores no README: decidir se há uso como ferramenta separada, e não copiar código sem análise de licença.
  - **Procedência:** declara continuar `Autumn-27/ARTEX`, que não foi encontrado em 27/11. O repositório foi criado em 08/10/2026 e mostrava cerca de 23 mil estrelas e 8,6 mil forks, volume a conferir antes de tratar como sinal de maturidade.
  - **Ferramenta ofensiva que executa comandos:** só em ambiente isolado e descartável, com alvo próprio, allowlist obrigatória e saída de rede restrita; o agente não autoriza o próprio pentest. O SECURITY registra que, sem allowlist na tarefa, host marcado em escopo pelo scanner entra se não estiver bloqueado.
  - **Dados e custo:** o modelo recebe dados do alvo. Sem API paga; avaliar com Ollama local. Não usar o relay de terceiros citado no README (`api.notholy.com`) sem revisão.
  - **Cadeia de suprimentos:** fixar commit ou imagem por digest, revisar Dockerfile, compose, scripts de instalação e dependências; não usar `install.sh` ou `update.sh` sem leitura.
- **Tasks, quando autorizadas:** (1) Neo revisa licença, procedência, instalação, privilégios, rede e segredos, só por leitura; (2) Yoda compara com o que o Puck já tem e lista partes adaptáveis (regras de escopo, aprovação, orçamento, evidência ligada ao achado, moldura contra injeção em saída de ferramenta); (3) se aprovado, o Mr. Robot faz uma prova em ambiente efêmero contra alvo propositalmente vulnerável e local, com Ollama; (4) registrar a decisão em ADR: usar, adaptar partes ou descartar.
- **Aceite da avaliação:** parecer do Neo, comparação registrada e decisão do dono; se houver prova, com alvo, commit, comandos, achados conferidos e falsos positivos.
- **Avaliação documental:** o [parecer do Neo e a comparação do Yoda](analises/artex-v1.10.0.md) recomendam usar o ARTEX como referência e reunir os vínculos entre controles, evidências e revalidação no relatório do Puck. A leitura estática cobriu arquivos selecionados no commit fixado. Instalação, execução e validação dinâmica ficaram fora do escopo. O dono aprovou apenas a rastreabilidade documental em 05/12/2026. A [ADR 003](adr/003-rastreabilidade-evidencias-seguranca.md) registra a decisão e aponta para a tabela na saída da auditoria.

## Gateway de IA para os produtos (fusão da Íris) · status: proposto, sem versão (registrado em 24/12/2026)

Pedido do dono de 24/12/2026: a Íris deixa de ser um projeto à parte e se funde ao Puck; entra aqui só o que a Íris tem e o Puck não tem. **Nada deste bloco está autorizado a implementar** antes do refinamento. O número da versão é decisão do dono; proposta: depois da v2.0.0, com G1 a G4 antecipáveis, porque o Horatio é o primeiro consumidor.

- **Objetivo:** os produtos feitos com o template (Horatio, Ariel, Miranda, Juno) pedem IA por perfil, como `suporte` ou `relatorio`, sem conhecer modelo, chave ou provedor.
- **Já coberto, não duplicar:** tokens, custo e retrabalho do desenvolvimento (v1.14.0); troca de provedor, jobs, sessões e telemetria da execução de agentes (proxy Puck IA); evals (`rodar-evals`).
- **Fronteira:** a proxy Puck IA executa agentes de desenvolvimento por CLI com assinatura; o gateway atende pedidos dos produtos em produção, por API e só com provedores gratuitos ou modelo local.

| ID | Prioridade | Nível | Recurso | Aceite |
| --- | --- | --- | --- | --- |
| G1 | P0 | crítica | API compatível com a da OpenAI (`POST /v1/chat/completions`), com e sem streaming, e provedor falso para testes | Menos de 5 ms acrescentados no p99; desconexão do cliente cancela a geração em menos de 100 ms |
| G2 | P0 | normal | Perfis versionados: cadeia de modelos, prazo, janela, custo e se os dados podem sair | Perfil inválido não entra em vigor; o pedido usa a mesma versão do início ao fim |
| G3 | P0 | normal | Troca de modelo antes do primeiro byte e resposta de reserva, com um prazo total por pedido | Modelo lento, fora do ar ou que responde vazio troca dentro do prazo total |
| G4 | P0 | crítica | Chave por cliente com perfis permitidos, cota de pedidos e tokens, mascaramento e bloqueio de saída de dados | Perfil que proíbe saída nunca chega a provedor externo, nem na reserva; texto não vai para log |
| G5 | P1 | normal | Disjuntor por modelo e fila separada por perfil | Um lote de 100 relatórios não atrasa o suporte além da meta |
| G6 | P1 | normal | Avaliação da resposta pelo usuário do produto, ligada ao modelo e à versão do perfil | Relatório por perfil com o tamanho da amostra; sem troca automática de modelo |
| G7 | P1 | crítica | Pedido demorado como job, com saída validada por JSON Schema e webhook assinado para endereço cadastrado | Worker que cai não deixa job preso; worker atrasado não grava sobre o novo dono; endereço fora da lista é recusado |
| G8 | P2 | normal | Painel de aprovação, custo e estado por perfil, e cache exato | Dado de um cliente nunca aparece para outro |
| G9 | P2 | normal | Canário por conversa e cache semântico só para perguntas gerais marcadas por quem chama | A conversa não muda de modelo no meio; pergunta com dado pessoal nunca usa o cache |

- **Falhas já reproduzidas no código de referência da Íris, que viram testes:** resposta vazia aceita como sucesso; prazo por tentativa somando (limite de 100 ms com três modelos levou 300 ms); job preso em `executando` após a terceira tentativa; worker atrasado gravando sobre o resultado do novo dono.
- **Hospedagem:** gratuita, sem prazo de teste; a versão pública usa só dados sintéticos.
- **A definir no refinamento:** onde o código mora (este repositório, que hoje é template e scripts, ou um serviço à parte apontado por ele); linguagem (a referência da Íris é em Go); convivência com a regra do Puck IA que proíbe gateway e API paga (`docs/rules.md` daquele repositório); provedores gratuitos e limites vigentes; retenção da avaliação e da entrada do job.
- **Superfícies de risco:** API pública, chaves de clientes e de provedores, dados pessoais em pedidos, chamadas de saída e webhooks (Neo e Patrick Jane).
- **Recuperação:** cada produto mantém a própria resposta de reserva e funciona com o gateway desligado.

## Piloto Rastro: continuação · status: planejado, sem versão, por último no roadmap (registrado em 01/12/2026)

Por decisão do dono, o Rastro só segue depois que os outros itens do roadmap que ele quer fechar antes estiverem concluídos. Parte do piloto da v1.8.0 e da v2.0.0 ([plano](plano-fluxo-puck-ia.md)).

- **Pronto:** descoberta do PRD (`RASTRO-2`). Decisões do dono em `.contexto/rastro-prd-decisoes.md` e rascunho em `.contexto/rastro-prd.md`, ambos temporários: ao retomar, gravar o PRD em `docs/prd/` do repositório `rastro` e apagar os arquivos de `.contexto/`.
- **Escopo do PRD:** entregas físicas de um comércio; o entregador atualiza o status pelo navegador do celular e a loja vê o painel (meta: 10 s). Cenário inventado, sem usuário real. Itens que o dono deixou à recomendação do Oráculo: compatibilidade, sessão, idioma e usabilidade (RNF-005 a RNF-008).
- **Pré-requisito (decisão do dono de 10/12/2026):** a v1.15.0 (fluxo padrão de especificação, quadro e estabilização) é concluída antes de criar o projeto; o Rastro nasce com quadro e documentação ativos, cards com plano de testes e etapa de estabilização.
- **Falta:** o dono criar o repositório privado `rastro` (D7) e ativá-lo (`adequar-projeto`, `.puck/gates.json`); aceite do PRD pelo dono; HLD (`RASTRO-3`), ADR (`RASTRO-4`), roadmap e cards (`RASTRO-5`, `escrever-card`) com cards no Plane; só então o desenvolvimento.
- **Prova pendente:** a integração real do Plane com `gerir-quadro` (política local, escrita só após revisão do Neo) segue sem prova; o Rastro é o caso de uso.

Status da versão: `planejado` → `em andamento` → `em revisão` (PR `dev` → `main`) → `lançado`. Pendências baixas viram task da próxima versão.
