# Plano: o fluxo do Puck IA dentro do Puck

**Status em 07/12/2026: histórico.** As versões v1.7.0 a v1.10.0 deste plano foram entregues; o estado atual e as próximas versões ficam no [roadmap](roadmap.md). Por decisão do dono de 07/12/2026, o Puck IA não recebe implementações novas, e as referências de reuso a ele continuam válidas. Onde o texto abaixo difere da implementação, vale o código: fluxos e perfil em JSON (`agents/fluxos/*.json`, `.puck/perfil.json`) e executor de evals `executar-evals.py`.

**Status original:** proposto em 26/11/2026, aguardando refinamento e aceite do dono. **Nível:** crítica (prevê hooks, permissões de agentes, templates de CI e estado de fluxo), então cada versão abaixo passa pelo refinamento do bloco e pela rodada do Neo antes de implementar. Este documento é o plano; não altera nenhum comportamento.

## 1. Decisão e fronteira

Em 26/11/2026 o dono propôs reduzir o escopo do Puck IA: os procedimentos planejados para ele (fluxo de desenvolvimento, papéis, skills, gates, quadro, evals) passam a viver no **Puck**, executados nativamente pelo Claude Code e pelo Codex, e o Puck IA vira uma **proxy menor, acessada por MCP**, que faz o que nenhuma CLI faz sozinha.

| Camada | Responsável por | Não faz |
|---|---|---|
| **Puck** (este repositório) | Fluxo e etapas, papéis, skills, hooks, scripts determinísticos, templates de projeto e de CI, padrão visual, estado do fluxo e evidência dos gates | Chamar outro provedor diretamente; guardar segredo; decidir merge, versão ou pentest |
| **Proxy MCP** (Puck IA reduzido) | Delegar a outro provedor no sandbox, regra de rota, orçamento e encerramento de sessão, trace e uso por job, acervo para subagentes isolados, registro de gates | Conduzir o fluxo, montar o prompt do papel, planejar subtarefas |
| **MCPs oficiais** | GitHub (repositório, PR, release) e Plane (quadro) | Autorizar ação irreversível sem o dono |
| **CI do projeto** | Última barreira: testes, gates obrigatórios, segredos, tamanho do PR | — |

**Critério para cada peça:** se o fluxo quebra quando o modelo desobedece, a peça é hook, script, ferramenta do MCP ou check de CI. Se não quebra, é skill ou texto do papel. Em 21/11/2026 o Codex não seguiu uma instrução de escrita isolada. Os gates mecânicos preservam essa fronteira; a D4 é uma exceção consultiva aceita para o quadro: a política local não intercepta o MCP e depende de a sessão consultá-la e respeitá-la (seção abaixo).

**Decisões já tomadas (26/11/2026):** no Puck IA, `flow` passa a se chamar `modo` (direto, refinar, revisão), e "fluxo" fica para Desenvolvimento, Correção rápida, Descoberta, Arquitetura, Planejamento e Versão; o Codex mantém o comportamento atual de rota; o projeto piloto proposto é o **Rastro** (rastreio de entregas).

**Pendente:** ADR no Puck IA revisando as fronteiras (ADR 002 e 005) e o aceite deste plano.

## 2. Requisitos do Puck IA e onde cada um passa a morar

Fonte: `Projeto/Atores e requisitos.md` do acervo do Puck IA, lock `12503f8`. Legenda do destino: **Puck** (peça neste repositório), **Proxy** (Puck IA reduzido), **CI** (template de workflow do Puck aplicado ao projeto), **Ambos**. "Existe" indica peça já presente no Puck v1.5.1.

### Requisitos funcionais

| ID | Requisito (resumo) | Destino | Peça | Versão |
|---|---|---|---|---|
| RF01 | Pedido com chave idempotente, devolve `job_id` | Proxy | ferramenta `delegar` | v2.0.0 |
| RF02 | Consultar, cancelar e retomar um job | Proxy | `resultado`, `cancelar` | v2.0.0 |
| RF03 | Executar por CLI oficial com timeout e encerramento de filhos | Proxy | executor acpx existente | — |
| RF04 | Projetos autorizados resolvidos por `project_id` | Ambos | proxy existente; `criar-projeto` registra o projeto | v1.9.0 |
| RF05 | Rota por regras YAML com regra e justificativa | Proxy | roteador existente; skill `delegar-modelo` orienta quando pedir | v2.0.0 |
| RF06 | `needs_decision` e fallback | Proxy | existente | — |
| RF07 | Trace por job com rota, duração, tentativas e uso | Ambos | proxy para delegações; fase do orquestrador pelo `monitor-tokens.py --traces-repo` a partir do trace do fluxo (decisão do dono de 05/12/2026: sem hook `registrar-turno`) | v1.10.0 |
| RF08 | Telemetria em fila local com reenvio | Proxy | existente | — |
| RF09 | Planejar subtarefas, delegar e integrar | Puck | `refinar-tarefa` gera o plano; `paralelizar-agentes` e `delegar-modelo` executam | v1.7.0 |
| RF10 | Memória de sessão isolada e retomada | Puck | `contexto-tarefa` e `ai-memory-handoff` (existem); estado do fluxo em `.puck/estado/` | v1.7.0 |
| RF11 | Decisões duráveis no ai-memory | Puck | skills `ai-memory-*` (existem); leitura pelo MCP para todos os papéis | v1.6.0 |
| RF12 | Skills, papéis, templates e padrão visual | Puck | nativo (existe); verificador visual novo | v1.9.0 |
| RF13 | Validar em containers efêmeros com relatório determinístico | CI | template `ambiente-efemero` + skill `validar-estabilidade` | v1.10.0 |
| RF14 | Suíte de evals que bloqueia regressão crítica | Ambos | `rodar-evals` em modo regressão com o executor e o validador trazidos do Puck IA; CI confere o dataset e a evidência | v1.10.0 |
| RF15 | `task_id`, fase e resultado em toda execução | Ambos | fase já existe na telemetria (v1.5.0); `task_id` exigido pela ficha e pelo `delegar` | v1.7.0 |
| RF16 | Template de agentes e skills fixado por versão | Puck | tag do Puck gravada no projeto (`.puck/versao`) e conferida pelo instalador; `--atualizar` só troca a versão e avisa em rebaixamento | v1.9.0 |
| RF17 | Perfil do projeto: desligar, adicionar, sobrescrever | Puck | `.puck/perfil.json` + `verificar-perfil.py` + instalador; skill local em `.agents/skills/` ou `.claude/skills/` | v1.9.0 |
| RF18 | Mais de um fluxo, escolhido pelo tipo de tarefa | Puck | fluxos declarados em `agents/fluxos/*.yaml` + `fluxo.py` | v1.7.0 |
| RF19 | Validar o perfil, mostrar a composição e gravar o hash | Puck | `verificar-perfil.py --composicao`; hash enviado ao `delegar` | v1.9.0 |
| RF20 | Página de conversa | Proxy | existente, vira painel de traces e gates | — |
| RF21 | Classificar por script antes de rotear | Puck | `classificar-mudanca.py` (existe) ampliado: tipo, nível, fluxo; hook `injetar-classificacao` | v1.7.0 |
| RF22 | Orçamento por sessão; planejar, implementar e revisar em sessões separadas no nível crítico | Ambos | hook `guarda-orcamento-sessao` (evolução do `alerta-sessao-longa`); proxy encerra as sessões que abre | v1.10.0 |
| RF23 | Fluxo único de eventos do job | Proxy | existente | — |
| RF24 | Agregar resultados contra metas por script | Ambos | `monitor-tokens.py` e Spock (existem) + relatório da proxy, num agregado só | v1.10.0 |
| RF25 | Modelo observado contra o esperado | Proxy | existente | — |
| RF26 | Ficha de delegação em toda chamada | Puck | template `ficha-delegacao.md` + hook `guarda-ficha-delegacao` | v1.7.0 |

### Requisitos não funcionais

| ID | Requisito (resumo) | Destino | Peça | Versão |
|---|---|---|---|---|
| RNF01 | API só em loopback, Host e Origin | Proxy | existente | — |
| RNF02 | Nenhum segredo em código, trace, memória; gitleaks antes do push | Ambos | `guarda-push-gitleaks.sh` (existe); varredura no `delegar` | — |
| RNF03 | Credenciais das CLIs nunca chegam ao código alvo | Ambos | sandbox da proxy; template de sandbox para a sessão orquestradora | v1.9.0 |
| RNF04 | Scans só em alvos da allowlist; agente não autoriza o próprio pentest | Puck | `guarda-acionamento-pentest.sh` (existe) + allowlist do ambiente efêmero | v1.10.0 |
| RNF05 | 202 sem esperar a inferência | Proxy | existente | — |
| RNF06 | Contexto médio ≤ 120 mil tokens | Ambos | hook de orçamento bloqueante; teto com margem (encerrar ao passar de 100 mil) | v1.10.0 |
| RNF07 | Limites de passos, concorrência, prazo, profundidade e tentativas | Ambos | proxy para delegações; `fluxo.py` conta as tentativas por etapa (três por caminho) | v1.7.0 |
| RNF08 | Gates por código de saída e relatório, nunca por opinião | Puck | `registrar-gate.py` + hook `guarda-gate` | v1.7.0 |
| RNF09 | Check obrigatório ausente bloqueia | CI | job `gate-obrigatorio` no template de CI | v1.9.0 |
| RNF10 | Escrita parcial não se repete; um escritor por arquivo | Puck | reserva de arquivos no `guarda-escrita-papel` + worktree por subagente que escreve | v1.7.0 |
| RNF11 | Contraste AA, foco visível, 44 px, movimento reduzido | Puck | `padrao-visual` e `contraste.py` (existem) + `verificar-visual.py` | v1.9.0 |
| RNF12 | Sem API paga | Ambos | regra existente | — |
| RNF13 | Tudo no WSL, versões fixadas | Ambos | existente | — |
| RNF14 | Decisão, política e evidência persistidas | Ambos | registro de decisão por etapa em `.puck/estado/`, resumido no PR; ADR; trace da proxy | v1.7.0 |
| RNF15 | Núcleo protegido não desligável pelo perfil | Puck | lista `nucleo-protegido` no `verificar-perfil.py`, com teste | v1.9.0 |
| RNF16 | Requisito ↔ caso de teste ↔ task conferidos por script | Puck | `verificar-rastreabilidade.py` | v1.8.0 |
| RNF17 | Classificação, rota, composição e gates sem tokens | Puck | todos os scripts acima; agentes só julgam | — |
| RNF18 | Hash da política e da composição em cada job | Ambos | hook de início de sessão calcula; `delegar` grava | v1.9.0 |

### Requisitos de processo

| ID | Requisito (resumo) | Peça no Puck | Versão |
|---|---|---|---|
| RP01 | Roadmap → PRD → tasks → casos de teste, até 10 tasks por PRD | `escrever-card` (promovida, com o planejamento de roadmap) + `validar-card.py` | v1.8.0 |
| RP02 | Testes antes, ciclo TDD | `tdd-workflow` (existe); etapa "testes primeiro" no fluxo Desenvolvimento | v1.7.0 |
| RP03 | Casos de teste Unit, API, E2E com ID rastreável | `planejar-testes` (existe) + `verificar-rastreabilidade.py` | v1.8.0 |
| RP04 | Repetitivo e evidência por script | princípio geral; todas as peças `*.py` | — |
| RP05 | Templates de código por linguagem | `templates/ci/stacks` (python, node, java existem) estendidos com esqueleto de projeto | v1.9.0 |
| RP06 | API versionada, OpenAPI, DTOs, envelope de erro | `padroes-backend` e `templates/contrato` (existem) | — |
| RP07 | SOLID, Object Calisthenics e Clean Code com verificação automática do mensurável | `pr-audit` (existe) + testes de arquitetura de `verificar-arquitetura` | v1.9.0 |
| RP08 | Desempenho com cenários reproduzíveis e meta no PRD | `performance-audit` (existe) + template `carga` por stack | v1.10.0 |

## Gerir-quadro — fronteira PR4

A D4 usa o MCP oficial com política local, sem fachada ou credencial no script ([ADR 002](adr/002-plane-mcp-e-politica-local.md)). Texto canônico em `docs/cards/` → skill que consulta fontes → pacote local → política → chamada MCP → releitura. O Plane guarda o estado; o pacote/recibo não é um quadro local. O [contrato instalado](../agents/scripts/README.md#política-do-quadro) define as cinco ações, schemas, estados e provas.

Sherlock prepara decisões; Oráculo executa política/MCP e preserva autoria dos pareceres. Nenhuma allowlist de papéis restritos muda. O script confere consistência de declarações, não autenticidade de autoria/CI ou sucesso remoto. Retorno `sem_alteracao` omite escrita; 1/2/3 interrompem. Evento Git/CI isolado não conclui card. Exigências de revisão seguem o risco, sem convocação universal de especialistas.

Antes de escrever, conferir conexão aprovada, identidade exata, todas as páginas e estado recente. Zero/uma/várias correspondências significam preparar criação/reconciliar/suspender. Após timeout, reler e reconciliar antes de repetir; sem resultado inequívoco, suspender. Não excluir duplicatas ou fazer rollback remoto automático. Sem precondição atômica resta corrida entre leitura e escrita.

Restrições verificáveis: RA-001, avaliação pura sem rede/ambiente/subprocessos; RA-002, evento Git não entrega card; RA-003, pacote incompleto/contraditório não permite mutação; RA-004, script não persiste estado do quadro. Testes locais cobrem essas fronteiras; capacidade MCP, concorrência remota e piloto Rastro exigem prova própria. A ausência do MCP não vira alegação de integração concluída.

## 3. O que o Puck já tem e será reaproveitado

- **Agentes (12):** Oráculo, Sherlock, Yoda, Severino, Patrick Jane, Neo, Mr. Robot, McQueen, Jarvis, Zima Blue, Tyrion e Spock, com fronteira de escrita por papel (`guarda-escrita-papel.py`).
- **Skills de especificação:** `explorar-ideia`, `gerar-prd`, `gerar-hld`, `gerar-adr`, `refinar-tarefa`, `planejar-testes`, `mapear-codebase`.
- **Implementação e revisão:** `tdd-workflow`, `padroes-backend`, `criar-migration`, `pr-audit`, `security-audit`, `performance-audit`, `pentest`, `depurar-sistematicamente`, `receber-revisao`, `verificar-antes-de-concluir`, `paralelizar-agentes`.
- **Versão e operação:** `fechar-versao`, `entregar-tarefa`, `diagnosticar-ci`, `observabilidade`, templates de CI rápida, CI completa, CD, rollback, pentest e dependências.
- **Conhecimento e memória:** `consultar-base`, `curar-fonte`, `contexto-tarefa`, `ai-memory-*`, `documentar-projeto`.
- **Medição:** `monitor-tokens.py`, `auditar-tokens-semanal.py`, `alerta-sessao-longa.py`, `metricas-fluxo`, `rodar-evals`, Spock.
- **Padrão visual:** `padrao-visual`, `templates/design` (tokens, componentes, `contraste.py`).
- **Adoção:** `adequar-projeto`, `aplicar-template-projeto.py`, `manutencao/instalar.sh`.

O que falta é: transformar as etapas em fluxo com estado e gates que não dependem de obediência, cobrir a criação do projeto e a especificação até o card, e fechar a versão com estabilidade, carga, visual e evals.

## 4. Peças novas e alteradas

### 4.1 Fluxos e estado

Os fluxos passam a ser **declarados**, não só descritos em texto. Cada arquivo em `agents/fluxos/` lista as etapas, o papel e a skill de cada uma, os gates exigidos para avançar e o limite de tentativas.

```yaml
# agents/fluxos/desenvolvimento.yaml (exemplo do formato)
nome: desenvolvimento
etapas:
  - id: refinar
    papel: oraculo
    skill: refinar-tarefa
    gates: [plano-valido]
  - id: testes
    papel: severino
    skill: tdd-workflow
    gates: [testes-falham-antes]
  - id: implementar
    papel: severino
    skill: tdd-workflow
    gates: [testes-passam, lint, arquitetura]
    tentativas: 3
  - id: revisar
    papeis: [patrick-jane, neo]
    regra: revisor-diferente-do-autor
    gates: [parecer-sem-bloqueante]
  - id: entregar
    skill: entregar-tarefa
    gates: [ci-rapida]
```

| Fluxo | Etapas | Gate de saída |
|---|---|---|
| `descoberta` | perguntas ao dono → PRD → revisão dos critérios | `validar-prd.py`; o aceite do dono é registrado, mas não é conferido pelo gate |
| `arquitetura` (v1.9.0) | HLD → ADRs → pareceres de Neo e McQueen → testes de fronteira | ADR aceito pelo dono + testes de arquitetura falhando numa violação de propósito |
| `planejamento` | PRD → até 10 cards → proposta de roadmap em `.contexto/`; o Oráculo decide alterações em `docs/roadmap.md` | `validar-card.py` + `verificar-rastreabilidade.py` |
| `desenvolvimento` | refinar → testes → implementar → revisar → entregar | CI rápida + parecer sem bloqueante |
| `correcao-rapida` | reproduzir → corrigir com teste → revisar → entregar | teste que reproduz falhando antes e passando depois |
| `versao` | documentação opcional → CI completa → ambiente efêmero → estabilidade e carga → pentest → evals → relatório | todos os gates da versão + autorização do dono |

**`agents/scripts/fluxo.py`** (novo) é a máquina de estados, sem modelo: `iniciar`, `etapa-atual`, `avancar` (só com os gates da etapa registrados com sucesso), `tentativa` (conta e, na terceira falha, grava `needs_decision`), `resumo` (texto curto para o PR). Estado em `.puck/estado/<task_id>.json`, ignorado pelo Git; o resumo vai no corpo do PR.

**Registro de decisão por etapa** (novo, v1.7.0). Ao avançar uma etapa, `fluxo.py avancar` exige um registro curto da decisão tomada nela, gravado em `.puck/estado/<task_id>.json` e resumido no PR:

```json
{"etapa": "arquitetura", "decisao": "eventos de entrega só são acrescentados",
 "alternativas": ["atualizar o status na própria entrega"],
 "motivo": "histórico auditável e eventos fora de ordem", "custo_aceito": "consulta lê a última linha",
 "papel": "yoda", "aprovado_por": "dono", "fontes": ["ADR 003", "PRD RNF02"],
 "trace": "id do job na proxy, quando houver"}
```

Regras: o Oráculo grava o registro a partir dos pareceres e das respostas dos papéis, nunca da transcrição bruta nem do raciocínio interno do modelo; campos vazios ficam explícitos como lacuna ("motivo não registrado"); o texto passa pela mesma varredura de segredo do `contexto-tarefa`; decisão arquitetural durável continua virando ADR, e o registro aponta para ele. A `documentar-projeto` lê esses registros como fonte do "por quê", e o Tyrion, papel de comunicação, apresenta a síntese.

**`agents/scripts/registrar-gate.py`** (novo) roda o comando do gate, grava comando, código de saída, hash da saída e horário. Nunca aceita "passou" informado pelo agente: o gate é o código de saída.

### 4.2 Skills

| Skill | Tipo | O que faz |
|---|---|---|
| `conduzir-fluxo` | nova | Orienta o Oráculo a usar `fluxo.py`: escolher o fluxo pela classificação, acionar o papel e a skill da etapa, registrar gates, parar em `needs_decision` |
| `criar-projeto` | nova | Projeto novo do zero: propõe o manifesto (nome, visibilidade, branches `main` e `dev`, labels, CODEOWNERS, controle detectivo quando não houver proteção de branch), espera o dono autorizar e executa pelo MCP do GitHub ou `gh`, com prova por comando (afirmação, comando, saída esperada, saída real, incluindo a negativa). Depois chama `adequar-projeto` |
| `escrever-card` | promovida do Puck IA | Card com resumo, requisitos, fluxo, casos de teste, layout esperado, critérios de aceite e prova de validação |
| `gerir-quadro` | nova | Cria o projeto no Plane pelo MCP oficial, com script de política local e sem fachada (escrita por agente só após o Neo; depende de o agente chamar o script), os estados padrão e os épicos; move cards por evento do fluxo (plano aceito, PR aberto, merge, versão) |
| `verificar-arquitetura` | nova (v1.9.0) | Fronteiras do HLD e dos ADRs viram testes de arquitetura por stack, que rodam na CI rápida |
| `validar-estabilidade` | nova | Roteiro em ambiente efêmero: subida limpa, migração e restore conferidos por valor, tempo de restauração e perda máxima de dados medidos (RTO e RPO), rollback para a versão anterior, carga contínua de 30 minutos; relatório com hashes |
| `delegar-modelo` | nova | Quando e como pedir outro provedor pela ferramenta `delegar` da proxy, com a ficha; sem a proxy, cai para subagente nativo |
| `gerar-prd` | extensão | Modo descoberta para projeto novo: atores, casos de uso, escopo e fora de escopo, RNF com meta numérica, glossário, perguntas curtas ao dono, uma por vez; pasta padrão `docs/prd/` |
| `gerar-hld` | extensão | C4 níveis 1 e 2 quando sustentados, atributos de qualidade com meta e restrições `RA-001` com regra e forma de verificar |
| `refinar-tarefa` | extensão | Gera o plano da sessão com subtarefas, papel, arquivos que cada uma pode escrever e critério de pronto, no formato que `validar-plano.py` confere |
| `fechar-versao` | extensão | Passa a exigir os gates de `validar-estabilidade`, carga, `verificar-visual.py`, pentest no ambiente efêmero e `rodar-evals` em modo regressão |
| `rodar-evals` | extensão | Modo regressão: casos fixos em `evals/casos/`, limiar por caso crítico, comparação com a última versão, resultado como gate. Passa a ter executor e validador próprios (4.5), hoje só existentes no Puck IA |
| `padrao-visual` | extensão | Tokens de design gravados no projeto por `criar-projeto`; regra de uso só por tokens |
| `documentar-projeto` | extensão | Etapa opcional da versão, desligável pelo perfil; passa a ler os registros de decisão por etapa como fonte do motivo, com Sherlock organizando, Tyrion comunicando e `humanizer` na prosa longa |

Para não inchar o catálogo, `iniciar-projeto` não volta: a criação é `criar-projeto`, e a adequação continua em `adequar-projeto`.

### 4.3 Hooks

| Hook | Evento | Garante | Cliente |
|---|---|---|---|
| `guarda-gate.py` (novo) | PreToolUse em Bash | Bloqueia `git push`, `gh pr create`, `gh pr merge`, `git tag` e `gh release` quando a etapa atual do `fluxo.py` não tem os gates exigidos registrados | Claude e Codex (os dois expõem PreToolUse com matcher `Bash`, como a guarda de push já faz) |
| `guarda-orcamento-sessao.py` (evolui `alerta-sessao-longa.py`) | UserPromptSubmit e PreToolUse | Soma o uso da sessão. Acima de 100 mil tokens de contexto, nega toda ferramenta exceto `contexto-tarefa`, `ai-memory-handoff` e leitura, com a mensagem "limite atingido, gere o handoff e encerre". Detalhes em 4.7 | Claude e Codex |
| `guarda-ficha-delegacao.py` (novo) | PreToolUse em Agent e `mcp__puck-ia__delegar` | Exige ficha com `task_id`, papel, skill, nível, aceite, arquivos permitidos e orçamento | Claude |
| `injetar-classificacao.sh` (novo) | UserPromptSubmit | Roda `classificar-mudanca.py` e injeta tipo, nível e fluxo sugerido no contexto, sem gastar tokens de modelo | Claude e Codex |
| ~~`registrar-turno.py`~~ (não será criado; decisão do dono de 05/12/2026) | — | Fase e `task_id` do turno vêm do trace do fluxo, cruzados na coleta do `monitor-tokens.py --traces-repo` ([guia](guias/tokens-e-spock.md#fase-pelo-trace-do-fluxo-rf07-sem-hook)); uso, papel e skill já vêm das transcrições | Claude e Codex, sem hook novo |
| `guarda-escrita-papel.py` (alteração) | PreToolUse | Além da fronteira por papel, respeita a reserva de arquivos do plano: um escritor por arquivo enquanto a subtarefa estiver aberta | Claude |
| `guarda-acionamento-pentest.sh` (alteração) | PreToolUse | Pentest só contra alvos da allowlist do ambiente efêmero do projeto | Claude e Codex |

Os hooks continuam deixando passar quando o Python não existe ou estoura o tempo (limite conhecido do Claude Code). Por isso cada garantia de hook tem um check equivalente na CI.

**Paridade no Codex.** O Codex expõe `SessionStart`, `UserPromptSubmit`, `PreToolUse` (com matcher `Bash`) e `Stop`, e o `monitor-tokens.py` já lê o uso das sessões dele. Isso basta para gates de Git, orçamento, classificação, telemetria e briefing. Ficam sem paridade por hook: a fronteira de escrita por papel e a ficha de delegação, porque o Codex não informa o papel do subagente nem expõe a criação de subagente ao hook; edição feita pelo `apply_patch` também pode não passar pelo matcher `Bash`. Essas três garantias ficam com a CI, com a proxy (que valida a ficha no `delegar`) e com o `guarda-gate`, que bloqueia o push de qualquer forma. O refinamento da v1.7.0 confirma, com payload real do Codex, quais eventos aceitam bloqueio.

### 4.7 Encerramento de sessão longa e continuação (Claude e Codex)

O estado do trabalho vive em disco (`.puck/estado/`, `.contexto/`, Git), não na conversa; subagentes e testes devolvem só resumos. Por isso trocar de sessão perde pouco.

| Passo | O que acontece | Claude | Codex |
|---|---|---|---|
| 1. Aviso | Faixas antes do teto pedem para fechar o patch atual e não começar outro | `UserPromptSubmit` | `UserPromptSubmit` |
| 2. Bloqueio | Acima de 100 mil tokens de contexto, só leitura, `contexto-tarefa` e `ai-memory-handoff` | `PreToolUse` em todas as ferramentas | `PreToolUse` em `Bash` e recusa de novo pedido no `UserPromptSubmit`; o `Stop` devolve "gere o handoff" enquanto não houver handoff |
| 3. Handoff | Modelo de campos fixos: tarefa, etapa, feito, falta, arquivos sem commit, dúvidas, próximo passo; varredura de segredo | skill `ai-memory-handoff` | a mesma skill, instalada em `~/.agents/skills` |
| 4. Encerramento | Sessão aberta pela proxy: a proxy pede o handoff, espera o turno, encerra (ou cancela pelo ACP no prazo). No terminal: a sessão fica travada e o dono abre outra | igual | igual (a contagem da proxy vem do ACP, independe do cliente) |
| 5. Briefing | `SessionStart` monta, sem modelo: resumo do `fluxo.py`, último handoff, branch, diff e arquivos reservados | igual | igual (o ai-memory já entrega o handoff no `SessionStart` dos dois) |
| 6. Retomada | Confere o diff contra os arquivos reservados; escrita incerta não é refeita, vira `needs_decision`; as tentativas não zeram | igual | igual |

A leitura do uso tem um só parser para os dois clientes, extraído do `monitor-tokens.py`: transcrição do Claude pelo `transcript_path`; rollout do Codex pelo `transcript_path` do payload ou, na falta dele, pelo `session_id`. Compactação automática da CLI não substitui o handoff: ela resume sem mostrar o que ficou de fora. Testes: fixtures dos dois clientes para cada faixa, bloqueio, liberação das três exceções, `Stop` sem handoff, briefing com e sem handoff, payload sem caminho e transcrição corrompida (nega por padrão no bloqueio, avisa no alerta).

### 4.4 Agentes

Nenhum papel novo. Muda o que cada um conduz.

**Acesso ao conhecimento para todos os papéis (decisão do dono, 26/11/2026; entra na v1.6.0 como T7):** todo papel lê o acervo do Obsidian e a memória do ai-memory. Papéis restritos usam Bash confinado a `python3 scripts/acervo.py verificar|buscar|ler|inicio` e uma allowlist nominal das ferramentas de leitura do MCP `ai-memory` (`memory_query`, `memory_recent`, `memory_read_page`, `memory_briefing`, `memory_explore`, `memory_status`, `memory_handoff_list`). Gravar na memória fica com a sessão principal e os papéis livres. Subagentes de outro provedor, que rodam no sandbox da proxy, leem o acervo pela ferramenta `consultar_acervo`.


| Papel | Mudança |
|---|---|
| Oráculo | Conduz os fluxos com `conduzir-fluxo`; é o único que avança etapa no `fluxo.py` |
| Sherlock | Dono da descoberta (`gerar-prd` modo descoberta) e dos cards (`escrever-card`, com o planejamento de roadmap) |
| Yoda | Dono do fluxo de arquitetura e de `verificar-arquitetura` (v1.9.0) |
| Severino | Implementa; nunca avança etapa nem registra gate de revisão |
| Patrick Jane | Revisa testes e confere `verificar-rastreabilidade.py` |
| Neo | Parecer de segurança no desenho e na revisão; triagem do pentest |
| Mr. Robot | Pentest só no ambiente efêmero, com escopo escrito e autorizado |
| McQueen | Metas de desempenho no desenho e análise da carga na versão |
| Jarvis | Ambiente efêmero, restore e rollback de `validar-estabilidade` |
| Zima Blue | Tokens de design no projeto novo e `verificar-visual.py` |
| Tyrion | Documentação opcional da versão |
| Spock | Agregado de tokens, retrabalho e evals por versão; lições viram casos de eval |

### 4.5 Scripts e validadores

Todos em `agents/scripts/`, com teste em `agents/scripts/tests/` e sem chamar modelo:

- `fluxo.py` e `registrar-gate.py` (4.1).
- `validar-prd.py`: seções obrigatórias, IDs únicos, todo RNF com meta numérica, fora de escopo presente.
- `validar-card.py`: seções do card, casos de teste com ID, critério de aceite verificável.
- `validar-plano.py`: subtarefas com papel, dependências sem ciclo, arquivos dentro do permitido, caminhos proibidos (`.git`, `.github`, `AGENTS.md`, configurações de agente).
- `verificar-rastreabilidade.py`: todo requisito tem caso de teste e todo caso de teste tem task (RNF16).
- `verificar-perfil.py`: valida `.puck/perfil.yaml`, mostra a composição efetiva, recusa desligar o núcleo protegido e imprime o hash.
- `verificar-visual.py`: cor e fonte fora dos tokens, contraste pelo `contraste.py` e captura das páginas principais.
- `classificar-mudanca.py` (alteração): passa a devolver também o fluxo sugerido.
- `validar-evals.py` (trazido do `scripts/validar_evals.py` do Puck IA): estrutura do dataset (ID, domínio, risco, papel dono, skill, pergunta, esperado, proibido, fontes, falhas críticas, versão do esquema).
- `rodar-evals.py` (generaliza o `scripts/rodar_linha_base.py` do Puck IA): roda cada caso com o papel dono pela CLI de assinatura (Claude ou Codex), com ferramentas só de leitura e do acervo, e um avaliador cego com a rubrica; condições com e sem a base ou a skill; no mínimo duas rodadas; sem repetição automática (chamada que falha fica "não executado"); grava evidência JSON com commit, versão do Puck, lock do acervo, SHA-256 dos casos, tokens e causa de cada erro. Com a proxy ativa, as chamadas passam pelo `delegar`, e o trace fica ligado ao caso.

### 4.6 Templates

- `templates/ci/ambiente-efemero/`: sobe o projeto do zero em containers, migração, healthcheck e E2E, com relatório determinístico.
- `templates/ci/carga/`: cenário reproduzível por stack, com as metas lidas do PRD; ferramenta registrada no `lib.md` antes de usar.
- `templates/ci/evals.yml`: **não roda modelo** (a CI não tem assinatura e API paga está fora da política). Valida o dataset com `validar-evals.py` e confere a evidência gerada localmente: commit do candidato, SHA-256 dos casos, rodadas mínimas e nenhum caso crítico reprovado. Evidência ausente, de outro commit ou com caso crítico reprovado reprova a promoção.
- `templates/ci/gate-obrigatorio`: job que falha se um check exigido não rodou, foi cancelado ou foi pulado (RNF09).
- `templates/projeto/.puck/`: `perfil.json`, `versao` (tag do Puck) e `.gitignore` para `estado/`.
- `agents/templates/sandbox/` → `.devcontainer/` do projeto (opção `--com-sandbox` do aplicador; o verificador vai para `scripts/ci/verificar-sandbox.py`): devcontainer da sessão orquestradora, com rede restrita e sem credenciais de produção (RNF03). Fica fora de `templates/projeto/` porque tudo ali vai para todo projeto.
- `templates/docs/ficha-delegacao.md` e `templates/docs/card.md`.

## 5. Onde fica cada tipo de dado

| Armazenamento | Guarda | Quem escreve | Regra |
|---|---|---|---|
| Repositório Git do projeto | Código, PRD, HLD, ADR, roadmap, CHANGELOG | Agentes por PR; dono no merge | Fonte de verdade de tudo que é versionado |
| Acervo Obsidian com lock | Referência e decisões longas, com hash e backup | `curar-fonte`, Tyrion | Lido por `consultar-base`; promovido uma vez por versão |
| ai-memory do projeto | Decisões duráveis, handoff entre sessões | skills `ai-memory-*` | Memória derivada; nunca estado de card |
| `.contexto/` | Memória da tarefa corrente | `contexto-tarefa` | Apagada ao concluir, depois do handoff |
| `.puck/estado/` (novo) | Etapa do fluxo, tentativas, gates e registros de decisão por etapa | Somente `fluxo.py` e `registrar-gate.py` | Fora do Git; resumo no PR |
| Plane | Fases, épicos, cards e seus estados | `gerir-quadro` e o notificador da CI | Único lugar do estado dos cards |
| Proxy (SQLite e Langfuse) | Jobs delegados, traces, uso e custo equivalente | Proxy | Lido pela ferramenta `uso` e pelo Spock |
| Telemetria local do Puck | Uso por turno e por papel | `monitor-tokens.py` (fase pelo trace do fluxo) | Sem conteúdo de conversa |
| `evals/casos/` e `evals/evidencias/` no projeto | Casos com entrada, esperado e rubrica; resultados congelados por versão | Spock propõe casos, dono aceita; `rodar-evals.py` grava a evidência | Versionados; a CI confere a evidência na promoção, sem rodar modelo |

Cada fato mora num lugar só. O que aparece em outro lugar é cópia derivada, com origem.

### 5.1 As três memórias: precisa de todas?

O projeto usa três formas de memória além do Git. Cada uma responde a uma pergunta diferente, e nenhuma das outras responde no lugar dela:

| Memória | Pergunta que responde | Vida útil | Por que não dá para trocar |
|---|---|---|---|
| **Acervo do Obsidian** (lock e hash) | "O que sabemos sobre o assunto?" Conceitos, cartões técnicos, referências curadas | Longa; muda uma vez por versão | Conteúdo curado e verificado por hash; a ai-memory guarda observações automáticas, não referência revisada |
| **ai-memory** do projeto | "O que aconteceu antes e o que foi decidido?" Handoff, decisões curtas, lições | Média; atravessa sessões | Captura automática por hook nos dois clientes e busca entre sessões; o `.contexto` some ao fim da tarefa |
| **Memória da tarefa** (`.contexto/` + `.puck/estado/`) | "Onde paramos nesta tarefa?" Etapa, gates, tentativas, decisões da etapa, anotações | Curta; apagada ao concluir, depois do handoff | Estado exato e estruturado; a ai-memory é busca aproximada e não serve para decidir se um gate passou |

**Conclusão: as três continuam necessárias, com dois ajustes.**

1. **Juntar `.contexto/` e `.puck/estado/` numa memória só da tarefa.** Hoje seriam quatro lugares. O `fluxo.py` fica dono da parte estruturada (etapa, gates, tentativas, decisões) e o `contexto-tarefa` da parte livre (anotações), no mesmo diretório e com o mesmo ciclo de vida, sem duplicar campos.
2. **Fronteira escrita contra duplicação.** O acervo não guarda estado de tarefa; a ai-memory não guarda texto de referência (aponta para o cartão do acervo) nem estado de card (está no Plane); a memória da tarefa não guarda decisão durável (no fim, vira registro no PR, ADR ou nota na ai-memory).

**O que medir antes de manter tudo para sempre.** O efeito do acervo já foi medido nos evals (o Yoda foi de 0 para 4 acertos em 4 casos ao consultar a base). O efeito da ai-memory não foi. Na v1.10.0, `rodar-evals` roda os casos de continuação de sessão com e sem a ai-memory; se ela não melhorar a retomada, o handoff passa para a memória da tarefa e a ai-memory sai do caminho obrigatório.

## 6. Contrato esperado da proxy MCP

O Puck funciona sem a proxy (os subagentes nativos fazem a delegação) e usa a proxy quando ela estiver configurada. Ferramentas esperadas:

| Ferramenta | Entrada | Saída |
|---|---|---|
| `delegar` | ficha (com `task_id`), papel, provedor opcional, arquivos | `job_id` imediato (assíncrono) |
| `resultado` | `job_id` | estado; diff ou parecer; ID do trace |
| `cancelar` | `job_id` | estado final |
| `consultar_acervo` | busca ou seção | trecho com origem e hash |
| `registrar_gate` | gate, comando, código de saída, hash | confirmação |
| `uso` | `task_id` ou período | tokens por papel e fase, overhead, custo equivalente |

A sessão orquestradora, quando aberta pela própria proxy, tem orçamento contado e é encerrada pela proxy ao passar do teto. Quando aberta direto no terminal, vale o hook `guarda-orcamento-sessao.py` como segunda camada.

## 7. Versões propostas

Cada versão segue a regra do Puck: refinamento do bloco antes de implementar, PRs de até 30 arquivos para `dev`, rodada do Neo quando tocar hook, permissão ou CI, e promoção pela `fechar-versao`. A **v1.6.0** (fronteiras de agentes) continua primeiro, porque os hooks abaixo dependem da lista única de papéis.

| Versão | Objetivo | Entregas | Aceite |
|---|---|---|---|
| **v1.7.0** — fluxo com estado e gates | Etapas que não dependem de obediência | `agents/fluxos/` (desenvolvimento e correção rápida), `fluxo.py` com o registro de decisão por etapa, `registrar-gate.py`, `guarda-gate.py`, `injetar-classificacao.sh`, ficha e `guarda-ficha-delegacao.py`, reserva de arquivos, `conduzir-fluxo`, `refinar-tarefa` com plano, `validar-plano.py` | Um card do próprio Puck percorre o fluxo; `git push` sem gate é negado (prova negativa); terceira falha gera `needs_decision`; avançar etapa sem registro de decisão é recusado, e a `documentar-projeto` explica o motivo a partir dos registros |
| **v1.8.0** — da ideia ao card | Especificação verificável | Fluxos `descoberta` e `planejamento`; `gerar-prd` e `gerar-hld` estendidos; `escrever-card` (com o planejamento de roadmap), `gerir-quadro`; `validar-prd.py`, `validar-card.py`, `verificar-rastreabilidade.py` | O piloto **Rastro** sai com PRD, HLD, ADR, roadmap e cards no Plane, todos aprovados (o que tem validador, por ele), sem exigir o fluxo de arquitetura nem testes de fronteira, mesmo que a criação do repositório ainda seja manual |
| **v1.9.0** — projeto, CI e padrão visual | Criar e configurar o projeto | Fluxo `arquitetura` e `verificar-arquitetura`; `criar-projeto`, perfil e versão fixada, `verificar-perfil.py`, núcleo protegido, `gate-obrigatorio`, métricas de qualidade no template de CI (complexidade, duplicação e cobertura, medidas e impressas por stack), esqueleto por stack, sandbox do orquestrador, tokens de design e `verificar-visual.py` | Repositório criado pelo fluxo com CI verde no primeiro PR; perfil que tenta desligar o núcleo é recusado |
| **v1.10.0** — versão, orçamento e evals | Fechar versão com prova | `ambiente-efemero`, `carga`, `validar-estabilidade`, `fechar-versao` estendido, `rodar-evals` em modo regressão e `evals.yml`, `guarda-orcamento-sessao.py`, fase pelo trace no `monitor-tokens.py` | Versão de exemplo com estabilidade, carga, pentest, visual e evals provados; sessão acima do teto é bloqueada; **nova rodada do PuckBenchmark com repetições** e controle de cache, comparando tokens por entrega aceita, retrabalho e defeitos com a rodada de 13/11 |
| **v1.11.0** — evals do agente, prova de autoria e coerência | Medir o agente com ferramentas e provar a autoria do parecer | T1 a T12 do roadmap (decisão do dono de 07/12/2026) | Aceite por task no [roadmap](roadmap.md) |
| **v1.12.0** — base de conhecimento | Mais contexto aos agentes por fonte medida | Lotes de notas atômicas com `curar-fonte`, priorizados pelas lacunas da linha de base (T-155) | Menos casos com causa "fonte ausente" e/ou menos tokens por caso, sem falha crítica, contra a linha de base congelada; parar após 2 lotes sem melhora |
| **v1.13.0** — MCP do Figma | Documentar o produto com o Figma | Conexão do MCP do Figma, papéis com acesso (Zima Blue, Tyrion) e vínculo entre documento e arquivo no Figma, a definir no refinamento | Uso definido no refinamento, com revisão do Neo antes de liberar a agentes |
| **v2.0.0** — integração com a proxy e piloto | Multimodelo pelo MCP | `delegar-modelo`, configuração do MCP da proxy nos clientes, hash da composição no `delegar`; piloto **Rastro** até a v0.1.0 | Rastro na v0.1.0 com relatório de tokens por etapa e papel, retrabalho e lições convertidas em casos de eval |

Estimativa de ordem de grandeza, pelo ritmo observado no Puck IA: de 4 a 6 semanas até o piloto na v0.1.0, sem contar a v1.6.0. Não é prazo.

## 8. Achados do PuckBenchmark e o que este plano corrige

Fonte: `reports/comparison.md` do puck-benchmark (rodada de 13/11/2026). Achado sem correção no plano fica marcado como lacuna aberta.

| Achado | Correção no plano | Situação |
|---|---|---|
| Camadas REST→Actor→Service/DAO aprovadas só no C2 (reprovadas no C1 e no C3, parciais no C4), vistas apenas no parecer final | `verificar-arquitetura`: fronteiras viram teste na CI rápida, a violação aparece no PR | Corrigido (v1.9.0) |
| Falhas de contrato do C4 (erro JSON não UTF-8, status de login) reveladas só no aceite externo | Testes públicos de contrato (v1.5.0) passam a ser gate da etapa `implementar` | Corrigido em parte (v1.7.0) |
| Retrabalho sem série comparável: sem início e fim, aceite e tentativas por tarefa | `fluxo.py` grava `task_id`, tentativas e gates por card | Corrigido (v1.7.0) |
| Custo por skill e efeito dos especialistas não disponíveis | `monitor-tokens.py` com papel, skill e `task_id` das transcrições e fase pelo trace do fluxo; o efeito causal ainda exige repetição | Medição corrigida (v1.10.0) |
| Bootstrap dos gates protegidos e configuração do pentest só no fim | `criar-projeto` configura os gates; pentest com ambiente efêmero e allowlist | Corrigido (v1.9.0 e v1.10.0) |
| Gate ausente não pode contar como aprovado | Job `gate-obrigatorio` | Corrigido (v1.9.0) |
| Overhead de coordenação alto e sem rateio | Overhead medido por turno e por papel, com meta abaixo de 40% | Medido, sem garantia de redução: mais gates podem aumentar o overhead |
| Complexidade, duplicação e cobertura desconhecidas | Métricas no template de CI, impressas sem decidir o gate | Corrigido (v1.9.0) |
| Restore sem RPO e RTO | `validar-estabilidade` mede os dois | Corrigido (v1.10.0) |
| Uma execução por cenário, sem repetição nem controle de cache | Nova rodada do benchmark com repetições como aceite da v1.10.0 | Corrigido (v1.10.0) |
| Disponibilidade de modelos não validada antes do congelamento | Pré-checagem da proxy antes de abrir o fluxo; depende do Puck IA | Lacuna aberta (proxy) |

## 9. Orientações de execução

- **Piloto cedo:** o Rastro começa na v1.8.0, mesmo com partes manuais. O piloto decide quais peças fazem falta; peça que o piloto não usar não entra antes da v2.0.0.
- **v1.7.0 enxuta:** só os fluxos `desenvolvimento` e `correcao-rapida`, o estado, os gates e a ficha. Descoberta e planejamento esperam a v1.8.0; arquitetura, a v1.9.0.
- **Claude e Codex orquestram:** gates de Git, orçamento de sessão, handoff, briefing e telemetria valem nos dois (4.3 e 4.7). Fronteira de escrita por papel e ficha de delegação seguem sem hook no Codex, cobertas pela CI e pela proxy; toda garantia de hook tem check equivalente na CI.
- **Teto de planejamento:** manter a meta da política (no máximo 30–40% do esforço em planejamento e revisão), medida pelo `metricas-fluxo` a cada versão.

## 10. Fora do escopo e riscos

- **Paridade no Codex:** gates, orçamento e continuação de sessão valem nos dois clientes; fronteira de escrita por papel, ficha de delegação e edições pelo `apply_patch` dependem de CI e proxy no Codex. Se o refinamento mostrar que algum evento do Codex não aceita bloqueio, a sessão Codex de orquestração passa a ser aberta só pela proxy.
- **Hooks não são barreira absoluta:** Python ausente ou tempo esgotado deixam passar. Toda garantia de hook tem check equivalente na CI.
- **Orçamento conferido entre turnos:** um turno longo só é medido no fim. Por isso o teto tem margem.
- **Criação de repositório e release são ações externas:** sempre com manifesto aprovado pelo dono antes de executar.
- **Plano gratuito privado sem proteção de branch:** vale o controle detectivo e o risco aceito por escrito, como no ADR 014 do Puck IA.
- **Fora deste plano:** novos provedores, paralelismo entre jobs da proxy, escrita pelo Codex, editor de fluxos, painel.

## 11. Próximos passos

1. Dono revisa este plano e responde às pendências da seção 1.
2. ADR no Puck IA com a nova fronteira (proxy MCP) e revisão dos cards T-054 a T-062.
3. Refinamento do bloco v1.7.0, com teste de prontidão do brief por um Severino novo, como na v1.6.0.
4. Este arquivo vira histórico quando os blocos entrarem no `roadmap.md`.
