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

Status da versão: `planejado` → `em andamento` → `em revisão` (PR `dev` → `main`) → `lançado`. Pendências baixas viram task da próxima versão.
