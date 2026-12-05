# Changelog

Uma entrada por versão, escrita no PR que vai à `main` e copiada para a mensagem da tag (o workflow `tag-versao.yml` lê a primeira entrada `## vX.Y.Z`). Curto: o que mudou para quem usa, riscos e limites reais, migrações e recuperação, pendências.

## Em desenvolvimento — v1.9.0 · links na composição (issue #106)

- **Mudou:** o perfil recusa links de arquivo ou pasta que escapem da raiz sem consultar o destino externo; resolve cada componente com até 40 saltos. Ao varrer um destino interno podado, recusa links aninhados e marcas de agentes. Links internos limpos e layout pnpm continuam aceitos.
- **Compatibilidade:** também recusa links externos legítimos, como `.env` e atalhos para a pasta-mãe; laços agora recusam. Exige árvore estável durante a conferência. O carregamento real de skills em pastas ignoradas pelos clientes permanece sem prova; a poda não é sandbox do runtime.
- **Recuperação:** reverter o PR; nenhuma instalação automática. Prazo do hook e limites de varredura mantidos; árvores grandes em `/mnt/c` podem esgotar o prazo.

## Em desenvolvimento — v1.9.0 · sandbox da sessão orquestradora (RNF03)

- **Validação do Dockerfile do sandbox:** continuações de linha usam espaços e tabulações ASCII. `COPY` exige destino absoluto e literal e só aceita as cópias do template para os arquivos protegidos. A suíte também verifica a rejeição de nomes de variável de `ENV` fora da allowlist com valores simples.
- **Mudou:** `aplicar-template-projeto.py --com-sandbox` copia um devcontainer opcional para `.devcontainer/` (usuário `dev`, firewall de saída por allowlist que fecha a rede antes de ler a lista e se autoverifica na partida, conferência de canais do host — `SSH_AUTH_SOCK`, `BROWSER`, `GIT_ASKPASS`, `VSCODE_GIT_IPC_HANDLE`, credential helper — e credenciais das CLIs em volumes nomeados) e `scripts/ci/verificar-sandbox.py`, que reprova configuração que quebre o isolamento (sai 0, 1 ou 2): chaves de topo, `containerEnv`/`remoteEnv`, `runArgs`, chaves e alvos de `mounts` e variáveis `${...}` por allowlist, alvo do `workspaceMount` sob `/workspaces/`, configuração alternativa, linhas de privilégio do Dockerfile e SHA-256 fixado dos scripts. Sem a opção, nada muda.
- **Correções da r3 (Neo N9–N12, Patrick Jane N1):** `userEnvProbe: "none"` no template, exigido pelo verificador, para que os dotfiles de `dev` não rodem antes do firewall a cada partida; os dois scripts passam a `#!/bin/bash` e a conferência chama `/usr/bin/git` (hashes atualizados) (N9). O Dockerfile só aceita `FROM`, `ARG`, `ENV` (só `DEBIAN_FRONTEND`), `RUN`, `COPY`, `USER` e `WORKDIR`; `HEALTHCHECK`, `ENTRYPOINT`, `CMD`, `ONBUILD`, `VOLUME`, `SHELL`, `ADD` e `ENV PATH` reprovam (N10). `remoteUser` e `containerUser` têm de ser exatamente `dev`, sem root numérico nem grupo root (N11). O `source` de cada volume é o exato do template para o alvo (N12). Teste para variável proibida depois de uma permitida na mesma string (N1). Residual: os dotfiles persistem entre stop e start; a prova no devcontainer CLI fica com o dono.
- **Riscos e limites:** o código alvo executado na mesma sessão lê as credenciais das CLIs nos volumes (isolamento completo só com o sandbox da proxy, v2.0.0); a liberação é por IP, então qualquer host da mesma CDN fica alcançável, e GitHub, npm e PyPI são canais de exfiltração (proxy SNI/Host na v2.0.0); DNS liberado permite exfiltração; IPs de CDN mudam e exigem rodar o script de novo; com o VS Code, exige `dev.containers.copyGitConfig: false`, `dev.containers.gitCredentialHelperConfigLocation: "none"`, `git.terminalAuthentication: false` e `github.gitAuthentication: false` no host, o canal da extensão (`docker exec`) fica fora do firewall e o caminho não foi provado no cliente (o devcontainer CLI é o caminho suportado); se o `sudo` ou o primeiro `iptables` falharem, a rede fica aberta; falha do `postStartCommand` não derruba o contêiner e precisa ser observada; mudanças em `.devcontainer/**` exigem revisão do dono antes do rebuild; o verificador é estático e não prova o firewall ativo. Sem passo na CI do template.
- **Recuperação:** reverter o PR; projetos que aplicaram a opção removem `.devcontainer/` e `scripts/ci/verificar-sandbox.py`.

## v1.7.1 — 2026-11-28 · correções das guardas (parecer do Neo sobre a v1.7.0)

- **Também vai nesta versão:** o aviso de sessão longa passa a pedir handoff e mensagem de continuação; os PRs 1 e 2 da v1.8.0 (validadores de PRD, card e rastreabilidade; fluxos `descoberta` e `planejamento` com gates documentais). Descritos abaixo.
- **Mudou:** no Claude, `Monitor` e `PowerShell` passam pelo `guarda-gate`, pelo `guarda-push-gitleaks` e pelo `guarda-acionamento-pentest` como o `Bash`. O `guarda-gate` nega ao agente a execução de `manutencao/instalar.sh`, `exportar.sh` e `sincronizar-diario.sh` de repositório ativado, pelo caminho real (inclusive `bash -n` e com o diretório atual fora do repositório); leitura, `git` e `Edit` continuam livres. `.puck/gates.json` e `manutencao/*.py` passam a ser críticos; o `verificar-config.py` reprova política de classificação em outro caminho, sem regra obrigatória ou com nível rebaixado.
- **Riscos e limites:** execução indireta (cópia do script, variáveis, outras linguagens, `make`, `git bisect run`) passa; a sintaxe do PowerShell é lida como a do Bash, então caminhos com `\` escapam; outros comandos que citem os três scripts (`shellcheck`, `sed`, `chmod`, `rm`) são negados. Sem smoke de `Monitor` ou `PowerShell` no Claude Code real. Codex inalterado. Falha anterior, com um caminho novo: um comando com glob grande, chaves e várias opções `-C` levou cerca de 174 s, contra 10 s de limite do `guarda-gate`; o estouro deixa passar (efeito no cliente real não testado). Quatro formas indiretas de executar os três scripts também passam (`| bash /dev/stdin`, `bash "$(ls …)"`, `bash $(echo …)`, `find -exec bash`).
- **Migrações e recuperação:** a proteção só vale depois de o dono rodar `manutencao/instalar.sh` (que o agente deixa de poder executar). Para voltar, reinstalar a tag v1.7.0.
- **Pendências:** achados baixos do parecer (o do tempo limite primeiro); confiar o hook no Codex.

## Incluído na v1.7.1 — aviso de sessão longa pede continuação

- **Mudou:** a partir de 150k de contexto, o `alerta-sessao-longa.py` pede ao agente handoff, tarefa de continuação em `.contexto/<id>-proxima-sessao.md` e mensagem pronta para colar na sessão nova.
- **Riscos e limites:** o hook só injeta texto e não confere se o agente cumpriu; vale só para a sessão principal do Claude.
- **Migrações e recuperação:** reinstalar com `manutencao/instalar.sh`; para voltar, reverter o PR.

## Incluído na v1.7.1 — v1.8.0 PR 2 · fluxos documentais (bloco v1.8.0 ainda em andamento)

- **Mudou:** fluxos `descoberta` (perguntar, redigir, entregar, revisar, integrar) e `planejamento` (planejar, entregar, revisar, integrar), com os gates `prd-valido`, `cards-validos` e `rastreabilidade`, que rodam os validadores instalados. Os três gates reprovam diff fora dos documentos permitidos. Nos cards, abreviações como `Mr. Robot` ou `J. Silva` passam a ser nomes válidos; no PRD, título que só menciona requisito definido deixa de reprovar. `especificacao.py` e os três validadores passam a ser críticos na política. Os gates documentais recusam arquivos de instrução de agente e caminhos ocultos sob `docs/`; só os `README.md` do topo de `docs/prd/` e `docs/cards/` ficam sem validação.
- **Riscos e limites:** ver "Limites dos gates documentais" em [agents/scripts/README.md](agents/scripts/README.md). O aceite do dono é só registrado, sem prova técnica. Projeto com gate extra em `gates.json` de id `prd-valido`, `cards-validos` ou `rastreabilidade` passa a ter o arquivo recusado; renomear o extra.
- **Migrações e recuperação:** vale depois de o dono reinstalar. Para voltar, concluir ou abandonar as tarefas dos fluxos novos antes de reverter o PR: sem os gates no catálogo, o estado delas fica ilegível.
- **Pendências da v1.8.0:** PR3 integrado no #93 e PR4 no #94; piloto Rastro e integração real com o MCP continuam pendentes.

## Incluído nesta branch — v1.9.0 · fluxo `arquitetura` e `verificar-arquitetura` (D5)

- **Mudou:** novo `verificar-arquitetura.py` (só stdlib) lê `docs/arquitetura/restricoes.json` e reprova import proibido entre camadas (`RA-001 caminho:linha importa destino`): Python por `ast`, JS/TS e Java por regex, só imports que resolvem para arquivo do próprio repositório. Saída 0 limpo, 1 violação ou exceção obsoleta, 2 erro (esquema estrito, symlink, arquivo grande, sintaxe inválida, mais de 20 000 arquivos). `--semear` prova em memória que cada regra pega uma violação; `--se-existir` passa sem o JSON. Novo fluxo `arquitetura` (desenhar, entregar, revisar com Neo, McQueen e Patrick Jane, aceitar, integrar) com os gates `fronteiras` (verificador instalado: 0 no repositório, 1 com `--semear`, passo presente na `ci-rapida`) e `adr-aceito` (ADR com `status: aceita` e confirmação do dono digitada no terminal). A `ci-rapida.yml` do template ganha o passo `Fronteiras de arquitetura`, e o aplicador copia o script para `scripts/ci/`. Nova skill `verificar-arquitetura` (dono Yoda) e gatilho em `AGENTS.md`.
- **Riscos e limites:** falsos negativos aceitos na v1 (aliases de TS, pacote bare, Java sem import, outras stacks, ciclo). Um PR que apague `restricoes.json` desliga a verificação na CI (defesa: revisão, CODEOWNERS em `docs/arquitetura/` e o gate). O `adr-aceito` passa com pty forjado, como o `decidir`. Sem prova no runner de um consumidor.
- **Migrações e recuperação:** vale para o Puck depois de o dono reinstalar; projetos já aplicados não recebem o script nem o passo (o aplicador não sobrescreve): copiar à mão. Para voltar, concluir ou abandonar tarefas do fluxo `arquitetura` antes de reverter o PR.

## Incluído nesta branch — v1.9.0 · métricas de qualidade no template de CI (fatia A)

- **Mudou:** o `ci.yml` do template ganha, no job `test-review` e depois dos testes, o passo `Métricas de qualidade (informativo)` (`continue-on-error: true`). Ele instala `lizard` 1.26.1 (com `pathspec` e `pygments`) por hash num venv em `$RUNNER_TEMP` e roda `scripts/ci/metricas-qualidade.py`, que imprime no resumo do job complexidade (funções, CCN médio e máximo, 5 maiores), duplicação (taxa e blocos) e cobertura de linhas (Cobertura ou JaCoCo). O aplicador copia `metricas-qualidade.py` e `requisitos-metricas.txt` para `scripts/ci/`; o Dependabot do template ganha o bloco `pip` para `/scripts/ci`; o `test-review.sh` de Python passa a gerar `coverage.xml`.
- **Limites:** só números, sem limiar nem efeito no `gate`; `ci-rapida.yml` não muda. A instalação por hash foi provada localmente com `uv`; o `python3 -m venv` + `pip` do runner só é provado na CI real do consumidor. Node e Java precisam configurar o reporter de cobertura (ver `agents/templates/ci/stacks/README.md`). Esqueleto por stack fica para a fatia B.
- **Recuperação:** reverter o PR. Projetos já aplicados não mudam (o aplicador não sobrescreve arquivos existentes); para adotar, copiar os dois arquivos e o passo à mão.

## Incluído nesta branch — v1.9.0 · dívidas das métricas e do esqueleto (fatia B2)

- **Mudou:** o resumo das métricas passa a remover dos nomes vindos do repositório todo caractere das categorias Unicode Cc, Cf, Zl e Zp (C0, C1, bidi, zero-width, ALM, BOM, tags e separadores de linha), em vez de só C0 e DEL. A `ci-rapida.yml` do template ganha o passo `Dependências das métricas (só se alteradas)`: quando o PR altera `scripts/ci/requisitos-metricas.txt` (por exemplo, PR do Dependabot), instala o arquivo por hash num venv isolado (`python3 -I`) e roda `lizard --version`, reprovando se falhar (prova que instala, não que o conteúdo do arquivo seja confiável: o diff dele segue exigindo revisão); o aviso de dívida sai do `dependabot.yml`. O teste do esqueleto node falha com `CI=true` em vez de ser pulado, e os workflows do Puck ganham `actions/setup-node` (Node 24) antes da suíte. Novo teste das exclusões do lizard com `fnmatch`.
- **Limites:** prova local do passo novo com `bash -e` e CPython do `uv`; não rodou no runner do GitHub de um projeto consumidor.
- **Recuperação:** reverter o PR.

## Incluído nesta branch — v1.9.0 · `-I` no test-review Python e no pip-audit

- **Mudou:** o `test-review.sh` da stack Python cria o venv com `python3 -I -m venv` e instala com `"$venv/bin/python" -I -m pip install`; a auditoria de dependências instala o `pip-audit` num venv em `$RUNNER_TEMP` (`python3 -I -m venv`, depois `-I -m pip install`) e o executa de lá, porque com `-I` o pip do `python3` do sistema perde o recurso de instalar no user site (parecer r1 do Neo no #117). Com `-I`, um `pip/` ou `venv.py` plantado na raiz do projeto não é importado no lugar do módulo. Testes: contrato de texto dos dois arquivos, `test-review.sh` com um `python3` falso no `PATH` (sem rede) e conferência de que o job `auditoria` só lê e não usa segredo. Pendência do Neo r1 do #115.
- **Limites:** não rodou no runner de um projeto consumidor. O `pip-audit` segue fixado só por versão, sem hash.
- **Recuperação:** reverter o PR.

## Incluído nesta branch — v1.9.0 · pendências da revisão r2 da fatia B2

- **Mudou:** o venv do passo `Métricas de qualidade (informativo)` no `ci.yml` do template passa a ser criado com `python3 -I -m venv`, como já acontecia na `ci-rapida.yml`. Ganha teste, sem rede, o caso em que o PR altera `requisitos-metricas.txt`: um `python3` falso no `PATH` prova que o passo cria o venv isolado e reprova quando a criação falha.
- **Limites:** nenhum dos dois passos rodou no runner de um projeto consumidor.
- **Recuperação:** reverter o PR.

## Incluído nesta branch — v1.9.0 · esqueleto mínimo por stack (fatia B1)

- **Mudou:** `aplicar-template-projeto.py --stack python|node|java` usa os `code/test/security-review.sh` de `templates/ci/stacks/<stack>/` e copia um esqueleto mínimo (manifesto, uma função e um teste que a cobre) para a raiz do projeto; sem `--stack`, nada muda. Python: `pyproject.toml` e `requirements-dev.txt` com pytest 9.2.0 e pytest-cov 7.1.0 fixados por hash; o `test-review.sh` instala por hash num venv fora da árvore. Node: `package.json` sem dependências, lock vazio e `.nvmrc` 24; cobertura pelo `node --test`. Java: `pom.xml` com JUnit 6.1.3, surefire 3.6.1, compiler 3.16.0 e JaCoCo 0.8.16 (`check` de linhas ≥ 0,70); o `test-review.sh` roda `mvn -C` (checksums estritos). `ci-rapida.yml` e o job `test-review` do `ci.yml` ganham `actions/setup-node` v7.2.0 fixado por SHA, só quando existe `.nvmrc`. O `.gitignore` do template passa a ignorar `coverage.xml`, `.coverage`, `coverage/`, `target/`, `node_modules/` e `.venv/`. O `criar-projeto` pergunta a stack no passo 7.
- **Riscos e limites:** prova local por stack (ver `docs/verificacao.md`); nada rodou no runner do GitHub. Java foi provado só com JDK 25 local (`release 17`). Code/security review da stack continuam exigindo ruff/bandit/pip-audit, eslint ou checkstyle/dependency-check na CI completa. Node grava cobertura só no terminal: a métrica de cobertura sai "sem relatório".
- **Recuperação:** reverter o PR. Projetos já aplicados não são tocados.

## Incluído nesta branch — v1.9.0 bloco 2d · criar-projeto e controle detectivo

- **Mudou:** skill `criar-projeto` (40 skills globais) cria repositório novo do zero após autorização explícita do dono: `criar-projeto.py` valida o manifesto, gera o plano de comandos `gh` (argv, com prova por passo, inclusive negativas) e confere as provas registradas, sem rede nem subprocess. `aplicar-template-projeto.py --com-detectivo` instala o controle detectivo de merges portado do Puck IA (ADR 014): `historico-merges.yml` e `scripts/ci/verificar-merges-pr.py`. Contrato em `agents/scripts/README.md#criar-projeto`.
- **Limites:** sem prova real contra o GitHub (criar repositório exige autorização do dono); o script confere o que a skill registrou, não que os comandos rodaram. O detectivo não impede push direto, reprova depois; falha até existir `.github/merges-base.json`; merge por rebase com vários commits dá falso vermelho. Registro na proxy (RF04) fica para a v2.0.0.
- **Recuperação:** reverter o PR (arquivos novos e flag opcional, sem migração nem efeito externo). Repositório já criado pela skill não é apagado automaticamente.

## Incluído nesta branch — B2 · orçamento do guarda-gate

- **Mudou:** o `guarda-gate` compartilha limites e caches dentro de cada decisão, deduplica expansões e verifica manutenção sem materializar todos os alvos. Análise necessária incompleta por complexidade passa a negar com código 2, inclusive sem ativação confirmada, conforme autorização do dono em 29/11/2026. Comandos completos sem alvo protegido continuam passando.
- **Limites:** interrupção temporal exige POSIX e thread principal; prazo interno de 8 s, sem aumentar os 10 s do cliente. Limites e ressalvas em [hooks](agents/hooks/README.md#orçamento-do-guarda-gate-b2). Sem smoke no cliente real; chamadas diretas de ativação por outro hook conservam o comportamento anterior.
- **Recuperação:** reverter o PR. A proteção só vale depois da reinstalação pelo dono; esta mudança não instala nem altera a configuração do cliente.

## Incluído nesta branch — v1.8.0 PR4 · quadro com política local

- **Mudou:** `gerir-quadro` orienta projeto, estados, épicos, cópia de cards e eventos pelo MCP oficial. `politica-quadro.py` valida pacotes sem rede, credenciais ou estado próprio, com autoria independente, provas do SHA e parser/entrada limitados. Contrato em `agents/scripts/README.md`; D4 registrada na ADR 002.
- **Limites:** a política não intercepta o MCP nem autentica papéis. Consulta, releitura e reconciliação dependem da sessão; não há listener, transação distribuída ou prova de integração real neste PR. Rastro continua pendente.
- **Recuperação:** reverter o PR; reinstalação pelo dono. Escritas remotas anteriores exigem reconciliação separada, sem exclusão automática.

## Incluído nesta branch — v1.8.0 PR3 · skills de especificação até o card

- **Mudou:** `escrever-card` usa o molde e os validadores locais, sem integração com Plane; o planejamento usa essa skill e propõe até 10 cards com roadmap em `.contexto/`. A `gerar-prd` usa `docs/prd/` e inclui modo de descoberta; `gerar-hld` pede C4 níveis 1 e 2 quando sustentados e restrições verificáveis `RA-001`. O Sherlock pode escrever em `docs/cards/`.
- **Limites:** a proposta de roadmap não altera `docs/roadmap.md`; o Oráculo decide essa mudança. Os validadores conferem estrutura e rastreabilidade, não qualidade semântica nem implementação.

## Incluído na v1.7.1 — v1.8.0 PR 1 · validadores de especificação (bloco v1.8.0 ainda em andamento)

- **Mudou (PR 1):** scripts `validar-prd.py`, `validar-card.py` e `verificar-rastreabilidade.py` (módulo `especificacao.py`); molde `templates/docs/card.md`; o molde de PRD passa a pedir `Fora de escopo:`, `Prioridade:` por RF e `Meta:` com número por RNF. No PR 1, nenhum fluxo, hook ou CI os executava; o PR 2 os liga aos fluxos.
- **Riscos e limites:** conferem estrutura, não a qualidade do texto; a rastreabilidade não lê o código nem o Plane; cercas e comentários HTML não contam como conteúdo (uma seção só com diagrama é considerada vazia, exceto "Como vamos provar").
- **Migrações e recuperação:** PRDs anteriores podem reprovar até receberem os campos novos; para voltar, reverter o PR.

## v1.7.0 — 2026-11-28 · fluxo com estado e gates, junto com as fronteiras de agentes (v1.6.0)

Esta versão leva à `main` os blocos v1.6.0 e v1.7.0. A v1.6.0 não tem tag própria.

- **Mudou (PR 1, núcleo sem efeito):** fluxos `desenvolvimento` e `correcao-rapida` em `agents/fluxos/`; scripts `fluxo.py`, `registrar-gate.py` e `validar-plano.py`; [ADR 001](docs/adr/001-fluxo-com-estado-e-gates.md). No PR 1 nada era bloqueado.
- **Mudou (PR 2):** hook `guarda-gate.py` registrado nos dois clientes (age só em repositório com `.puck/gates.json`; o Puck não foi ativado); a `ci-rapida` passa a usar uma única consulta `gh pr view` com `statusCheckRollup`, compatível com o `gh` 2.46; scripts e fluxos do gate são críticos na política. Após a revisão do Neo: base do PR conferida na `ci-rapida`, no merge e no `concluir`; `checks` obrigatório no `gates.json`; falha fechada para formas de shell não interpretáveis, `gh api` de escrita e configuração de push. Em repositório ativado, a configuração instalada do usuário é só leitura para o agente; argumentos não literais em `git`/`gh` falham fechado; scripts de skills instaladas podem ser executados.
- **Mudou (PR 3):** hook `guarda-ficha-delegacao.py` (só Claude) e modelo `templates/docs/ficha-delegacao.md`: em repositório ativado, delegação a um papel sem a ficha completa é negada. A ficha passa a usar `nivel` e `orcamento=<respostas>/<tokens>`. Agentes genéricos, `SendMessage` e Codex não são cobertos; sem smoke em cliente real.
- **Mudou (PR 4):** skill `conduzir-fluxo`; plano do fluxo na `refinar-tarefa`; `entregar-tarefa` e `documentar-projeto` usam o resumo; skills que delegam pedem a ficha; plugin `fluxo` 1.4.0. Na `fechar-versao`, o merge em `main`/`master` passa a ser do dono, pela interface.
- **Mudou (PR 5):** o Puck passa a ser um repositório ativado (`.puck/gates.json`): testes unittest, `verificar-config.py` como gate extra de `implementar`, Neo como revisor obrigatório em mudança crítica e o check `testes-e-segredos`. O `verificar-config.py` exige esse arquivo. Toda branch que não seja leve passa a exigir o fluxo (`conduzir-fluxo`).
- **Riscos e limites:** o hook é melhor esforço (ver `agents/hooks/README.md`); no Claude houve smoke de push negado, **no Codex o hook não bloqueia até ser confiado**; permissões 0700/0600 não valem em disco sem permissões POSIX; estado não assinado.
- **Migrações e recuperação:** reinstalar com `manutencao/instalar.sh`. Saídas se o fluxo travar: o dono abre o cliente com `PUCK_GUARDAS_FLUXO=0` (só na sessão), um PR remove o `gates.json` e a checagem, ou reinstalar a tag anterior.
- **Pendências:** confiar o hook no Codex e repetir o smoke; payload do `apply_patch` (ver roadmap).

## Incluído na v1.7.0 — bloco v1.6.0 · fronteiras de agentes fechadas

- **Mudou:** Tyrion, Spock, Sherlock e McQueen passam a ter Bash confinado pelo hook (acervo; Spock também o relatório do monitor); Tyrion escreve só em `docs/` (fora `docs/agentes/` e `docs/rules.md`), `.contexto/`, `README.md` e `CHANGELOG.md`; papéis restritos leem a ai-memory por sete ferramentas, sem `answer`, `global`, `scopes`, `any_owner` nem `reasoning` acima de `minimal`; papel desconhecido vira somente leitura; `atlas` e `horus` saem da lista. Também entram o template sem hooks de outros projetos (`filtrar-hooks.py`) e sem `ultron/`.
- **Riscos e limites:** não provados no Claude Code real o envio de `agent_type`, a carga das ferramentas MCP em papel restrito e a instalação para esses papéis; `workspace`/`project` permitem ler a memória de outro projeto; o hook falha aberto (timeout ou sem `python3`). As correções posteriores ao parecer do Neo (`3b6443a`) não tiveram nova rodada e o QA do Patrick Jane não foi executado: ambos ficam para a revisão desta promoção.
- **Migrações e recuperação:** reinstalar com `manutencao/instalar.sh`; para voltar, reinstalar a partir da tag v1.5.1.
- **Pendências:** teste com papel restrito instalado.

## v1.5.1 — 2026-11-21 · refino antes de implementar e padrão visual do Puck IA

- **Mudou:** todo bloco de tarefas passa por refino antes de implementar (`rules.md`, `refinar-tarefa`); a skill `padrao-visual` e o Zima Blue apontam para o design system "Puck IA · Design visual" nos projetos do Puck IA e nos que ele desenvolve, e o site terá dashboard; o roadmap deixa de limitar a versão a 10 tasks (decisão de 19/11). Entram também as correções #66 (falso verde da v1.5.0) e #68 (Yoda consulta o acervo por Bash confinado pelo hook).
- **Riscos e limites:** só documentação e prompts; sem hook, script ou template alterado. Os 5 temas de `templates/design/` seguem como base até o dono decidir se o design system os substitui. Divergências críticas contra o plano de 18/11 seguem abertas e viraram o bloco v1.6.0, já refinado no roadmap (Tyrion e Spock com Bash confinado, hook com papel desconhecido somente leitura); a implementação não faz parte desta versão.
- **Migrações e recuperação:** reinstalar com `manutencao/instalar.sh`; para voltar, reinstalar a partir da tag v1.5.0.
- **Pendências:** decisão sobre 4 temas contra 5; Kanban global com os estados Refinando/Testado/Entregue; skill `scrum-master`; Bash do Tyrion e do Spock; remover `atlas`/`horus` do hook; reinstalar a instalação local.

## v1.5.0 — 2026-11-19 · economia de tokens (correções do PuckBenchmark)

- **Mudou:** testes fora do contexto: `testar-resumido.py` grava o log completo em `.contexto/testes/` e devolve só contagens, duração e até 5 falhas; `testar-afetados.py` escolhe os testes pelo diff; entregar-tarefa, tdd-workflow, verificar-antes-de-concluir e o Severino passam a usá-los (#62). Orçamento por tarefa (`--orcamento-respostas`/`--orcamento-contexto`) e overhead como fase própria (`--fase overhead --categoria infra|gates|avaliacao|coordenacao`), com alerta acima de 40% da tarefa; início e fim gravados e duração enviada ao coletor; tokens por invocação de skill no Claude; métrica de respostas com fase conhecida (meta ≥ 90%); `monitor-tokens.py --backup`/`--verificar-backup` com SHA-256 e `integrity_check` (#63). Alerta de sessão em degraus (≥ 120 mil: compactar/handoff; ≥ 150 mil: handoff e sessão nova por bloco, uma vez por faixa, nunca bloqueia); regra "uma sessão por versão" e Sonnet como padrão na sessão principal; modelo `templates/contrato/verificar-contrato.py` para testes públicos de contrato (HTTP só local, sem redirect nem proxy, limites de corpo e prazo; CLI com comando em lista) (#61).
- **Riscos e limites:** o caminho pytest do `testar-resumido` foi testado só pela detecção e pelo parser de resumo. O orçamento fica registrado no quadro, mas o monitor ainda não o compara ao uso real. Rastreio de skill no Codex continua heurístico. O arquivo de casos de contrato é código confiável (casos de CLI executam programas). O alerta de sessão só existe no Claude, não no Codex. O alerta de sessão lê o transcript inteiro a cada prompt (limitado pelo timeout de 5 s).
- **Migrações e recuperação:** reinstalar com `manutencao/instalar.sh`. Quadros antigos continuam válidos; `encerrar` envia duração quando há início gravado. Para voltar, reinstalar a partir da tag v1.4.0.
- **Pendências:** comparar orçamento × uso no monitor; hook de rastreio de skill no Codex; baixos do Neo no runner de contrato (stdin > 64 KiB, netos do processo, nome do caso sem sanitizar); itens adiados da v1.4.0 (instalador remover skills retiradas, hook negar papel desconhecido, baixos de telemetria).

## v1.4.0 — 2026-11-19 · skills, medição e endurecimento

- **Mudou:** `planejar-implementacao` incorporada à `refinar-tarefa`; `grilling` virou o modo "estressar decisão" da `explorar-ideia`; `pr-audit` aponta para o checklist do `security-audit`; skills novas `consultar-base`, `curar-fonte` e `rodar-evals`; `humanizer` com limiar de ~300 palavras (#56). Versão sem teto fixo de 10 tasks: agrupar por tema e risco, PRs de até 30 arquivos (#57, decisão do dono de 19/11). `contexto-tarefa novo` aceita `--task-id`/`--fase` e `encerrar` exige `--resultado`; telemetria com nome único por skill e papel, sessão principal atribuída ao Oráculo e metas por grupo (executa: turnos por arquivo; revisa e decide: contexto e respostas); `skillOverrides` documentado para desligar skills por projeto no Claude Code (#58). Hook de escrita nega `.contexto/.docflow` e segredo em `.contexto/` para papéis restritos; vetos explícitos do Jarvis em redes; o instalador mescla hooks em vez de sobrescrever o `settings.json`, preserva hooks de terceiros e chaves locais, remove `disableAllHooks`/`allowManagedHooksOnly` e aborta com `bypassPermissions`; checagem de que adaptadores Atlas e Hórus não sobram (#55).
- **Riscos e limites:** a checagem de segredo do hook olha só o texto novo de cada chamada (edição fracionada, `github_pat_` e base64 passam); o gitleaks no push é a barreira final. Chaves só locais executáveis (`statusLine`, `apiKeyHelper`) são preservadas e listadas no fim da instalação para conferência. Abortar por `bypassPermissions` deixa `~/.agents` atualizado e o settings antigo, com backup. No Codex não há desligamento de skill por projeto.
- **Migrações e recuperação:** reinstalar com `manutencao/instalar.sh` (agora sem apagar hooks de outros projetos). Para voltar, reinstalar a partir da tag v1.3.0. Quadros abertos antes da versão sem `--task-id` seguem válidos, com aviso.
- **Pendências:** remover `atlas`/`horus` do hook quando ele negar papel desconhecido; KB-v1 do Puck IA (camadas, frontmatter, notas por papel e cartões) para as skills `consultar-base` e `curar-fonte` terem base; rodar os 22 casos com `rodar-evals`.

## v1.3.0 — 2026-11-19 · fronteiras e equipe

- **Mudou:** hook `guarda-escrita-papel.py` (PreToolUse, matcher em todas as ferramentas) impõe no Claude a fronteira por papel de subagente: allowlist de ferramentas; Yoda escreve só em `docs/adr`, `docs/arquitetura` e `.contexto`; Neo só em `.contexto`; Sherlock em `docs/prd` e `.contexto`; McQueen e Spock sem escrita; Monitor, PowerShell, MCP, Agent e Skill negados a papéis restritos (#48). Yoda ganha Write/Edit e perde Bash; Spock e Sherlock com `tools:` explícito. Atlas incorporado ao McQueen (desempenho de sistema e de dados); Hórus vira a skill `observabilidade`; diagnóstico de redes passa do Neo ao Jarvis (#49). Equipe em coordena/decide/revisa/executa, "quem executa não aprova", seção "Base do domínio" nos 12 papéis, critério para papel novo e Macintyre cancelado (#50). `docflow.py` e `contexto-tarefa.py` chamam git com ambiente limpo; no `docflow.py` (hook de Stop), só após o opt-in e conferindo a raiz; `exportar.sh` preserva `effortLevel` (#51). Nomes residuais de Ultron trocados por Spock.
- **Riscos e limites:** o fail-closed do hook vale só para erro dentro do Python (timeout ou `python3` ausente deixam passar); instalação parcial com o settings sem o script bloqueia todas as ferramentas. Bash de Neo e Spock não é confinado. Tyrion continua sem Bash (o Claude não restringe comando por agente). O A0/A1 do diagnóstico de redes do Jarvis e "quem executa não aprova" valem por instrução/processo. Fronteira só no Claude; no Codex vale o sandbox.
- **Migrações e recuperação:** reinstalar com `manutencao/instalar.sh` (remove adaptadores `atlas`/`horus` e os arquivos de redes antigos do Neo). `atlas` e `horus` continuam restritos no hook por compatibilidade. Para voltar, reinstalar a partir da tag v1.2.0.
- **Pendências:** remover `atlas`/`horus` do hook com condição (v1.4.0); fusões de skills, `consultar-base`, `curar-fonte`, `rodar-evals`, limiar do `humanizer` e telemetria (v1.4.0); notas `Engenharia/Papeis/` e cartões do acervo (KB-v1 do Puck IA).

## v1.2.0 — 2026-11-18 · equipe por domínio, especialistas e síntese documental

- **Mudou:** a equipe passa a separar agentes de domínio (Oráculo, Yoda, Neo, Sherlock, Patrick Jane, Zima Blue e Tyrion) de subagentes de execução; Tyrion substitui Leonardo da Vinci em comunicação, documentação, artefatos e C4 (#41). Ultron vira Spock na análise de tokens, com aliases históricos preservados (#42, #43). Entram McQueen (desempenho), Atlas (dados) e Hórus (observabilidade) como consultivos somente leitura (#44). Novas skills `documentar-projeto` e `planejar-testes`, com Stop documental opcional por projeto e recibo por sessão (#45). Playbook de coesão, acoplamento e trade-offs (#39) e sincronização da configuração de IA da máquina (#38).
- **Riscos e limites:** muda configuração de agentes e hooks (`clientes/claude/settings.json`, `clientes/codex/hooks.json`); o Stop documental só age em projeto com opt-in e quadro vinculado à sessão. Yoda e Neo continuam com Bash no Claude e "somente leitura" só por instrução: a imposição por hook está planejada para a v1.3.0. McQueen, Atlas e Hórus serão consolidados na v1.3.0 (decisão D4 do dono, 18 nov).
- **Migrações e recuperação:** reinstalar com `manutencao/instalar.sh`; para voltar, reinstalar a partir da tag v1.1.1. O nome `ultron` continua aceito como alias.
- **Pendências:** fronteiras de escrita por papel, remoção de `ultron/`, seção "Base do domínio" nos papéis e consolidação para 12 papéis (v1.3.0); fusões de skills e telemetria (v1.4.0).

## v1.1.0 — 2026-11-08 · tag automática

- **Mudou:** toda integração na `main` com a CI completa verde recebe tag `vX.Y.Z` pelo workflow `tag-versao.yml`, sem pedir autorização; entram também a seção de interação, artefato e revisão (estilo EGM) e o compacto no lugar de parar na sessão longa.
- **Riscos e limites:** o workflow usa `contents: write` só nesse job; cria apenas a tag, sem release, publicação nem deploy; a tag do `GITHUB_TOKEN` não dispara outros workflows.
- **Migrações e recuperação:** nenhuma; tag errada se corrige apagando-a com autorização explícita e recriando.
- **Pendências:** modelo do workflow para projetos consumidores.

## v1.0.0 — 2026-11-08 · fluxo por versão e revisão estilo EGM

- **Mudou:** fluxo por versão (`dev` → `main`), agentes, skills, CI rápida e completa, Ultron, e a seção "Interação, artefato e revisão" em `agents/rules.md`.
- **Riscos e limites:** `main` sem proteção de branch no plano atual; revisão da promoção feita pelo dono.
- **Migrações e recuperação:** nenhuma.
- **Pendências:** CHANGELOG e roadmap criados depois da tag.
