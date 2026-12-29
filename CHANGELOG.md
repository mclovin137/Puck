# Changelog

Uma entrada por versão, escrita no PR que vai à `main` e copiada para a mensagem da tag (o workflow `tag-versao.yml` lê a primeira entrada `## vX.Y.Z`). Curto: o que mudou para quem usa, riscos e limites reais, migrações e recuperação, pendências.

## Em desenvolvimento — v1.14.0 · evals com Gemini no plano gratuito

- **Mudou:** `executar-evals.py --cliente gemini` roda o candidato e o avaliador pelo Gemini CLI headless (`--output-format json`, `--approval-mode plan`) em ambiente mínimo por allowlist (sem tokens/API keys) com `HOME` descartável e `.gemini/settings.json` fechado (`mcpServers: {}`, ferramentas e extensões desabilitadas), 2 rodadas, até 40 chamadas e intervalo configurável validado (`PUCK_EVALS_INTERVALO_S`), por decisão do dono (só plano gratuito). Despacho explícito por `--cliente` (suporta binário via symlink npm), `esforco: nao-aplicavel` e `CONTRATO.NOME` aceitando ponto (ex.: `gemini-2.5-pro`). O verificador aceita evidência com `cliente: gemini` e `esforco: nao-aplicavel`.
- **Limites:** pendente de smoke real com o `gemini-cli` instalado; tokens vêm de `stats.models.*.tokens`; sem duração por chamada.
- **Recuperação:** reverter o PR.

## Em desenvolvimento — v1.14.0 fatia 4 · coleta do Gemini CLI

- **Mudou:** o `monitor-tokens.py` lê as sessões do Gemini CLI (`--gemini-dir`, padrão `~/.gemini/tmp`) sem seguir symlinks em nenhum componente (`O_NOFOLLOW | O_NONBLOCK`, `S_ISREG`) e grava só contagens: entrada com cache incluído (como no Codex), cache lido, saída, raciocínio, modelo e atividade de escrita/leitura. `empty_json_report`, o relatório e a rotina semanal passam a incluir o cliente `gemini`.
- **Limites:** o formato segue `chatRecordingTypes.ts` do gemini-cli e permanece pendente de validação contra uma instalação real do Gemini CLI antes do uso em produção.
- **Recuperação:** reverter o PR; os eventos `gemini` já gravados ficam no banco local e podem ser apagados com `DELETE FROM usage WHERE client='gemini'`.

## Em desenvolvimento — v1.14.0 fatia 5 · campos da sessão no trace e retenção

- **Mudou:** `fluxo.py avancar` e `concluir` aceitam `--cliente` (claude, codex ou gemini), `--modelo` (allowlist `MODELO`) e `--esforco`, e gravam os valores no trace, validados antes de alterar o estado. Novo `registrar-trace.py limpar [--dias 90] [--aplicar]` para a retenção de 3 meses decidida pelo dono, operando pelo descritor `PastaSegura` (`dir_fd`) com conferência de `(st_dev, st_ino)` e `st_nlink == 1`.
- **Limites:** os campos são declarados por quem conduz o fluxo, não capturados por hook. Tarefas abertas e traces inválidos nunca são apagados.
- **Recuperação:** reverter o PR. O que `--aplicar` apagou não volta, por isso o padrão só lista.

## Em desenvolvimento — INC-05 · Gemini na matriz de paridade

- **Mudou:** `verificar-paridade-clientes.py` passa a incluir o Gemini como terceira coluna quando `clientes/gemini/` existe. Os eventos são traduzidos (`PreToolUse` → `BeforeTool`, `Stop` → `AfterAgent` etc.), e o que não tem equivalente aparece como "sem evento". A matriz versionada mostra o Gemini com zero adaptadores e todas as capacidades ausentes.
- **Limites:** nenhum hook ou adaptador do Gemini foi criado; o `clientes/gemini/README.md` lista o que validar antes. O instalador não copia a pasta.
- **Recuperação:** apagar `clientes/gemini/` e regenerar a matriz.

## Em desenvolvimento — v1.14.0 · análise × conversa na rotina do Spock

- **Mudou:** `auditar-tokens-semanal.py` aceita e sanitiza `subcategorias` de `sem_escrita` (só `analise`, `conversa` e `n/d`) e as mostra no relatório, logo abaixo da categoria; `prompt.md` do Spock passa a referenciar `subcategorias`.
- **Limites:** sem o detalhe (coletor antigo), o relatório fica igual ao anterior; o detalhe não entra nas metas de economia.
- **Recuperação:** reverter o PR.

## Em desenvolvimento — v1.14.0 · tokens por etapa e tipo de trabalho

- **Mudou:** `monitor-tokens.py` cruza etapa (pelo trace) com a atividade dominante da resposta em `fase_por_trace.por_fase[].por_atividade`. `analisar-fluxo.py` agrupa isso por tipo de trabalho em `tokens_por_fase[].por_tipo_de_trabalho` (onde `sem_escrita` entra como `analise_ou_conversa`) e mostra a tabela no Markdown.
- **Limites:** só respostas com `task_id` dentro da janela de uma etapa entram; a atividade é a categoria dominante, não uma divisão dos tokens dentro da resposta.
- **Recuperação:** reverter o PR.

## Em desenvolvimento — v1.14.0 fatia 3 · análise separada de conversa no consumo de tokens

- **Mudou:** o `monitor-tokens.py` grava `reads`, uma contagem de chamadas de leitura por resposta, e o `por_atividade` detalha `sem_escrita` em `analise`, `conversa` (sem leitura/escrita reconhecida) e `n/d`.
- **Limites:** heurística pelo nome da ferramenta e do subcomando; leitura feita por script interpretado não é reconhecida. Bancos antigos ganham a coluna, e as respostas anteriores aparecem como `n/d`.
- **Recuperação:** reverter o PR; a coluna `reads` passa a ser ignorada.

## Em desenvolvimento — v1.14.0 · analisador offline do fluxo (fatia 1)

- **Mudou:** novo `agents/scripts/analisar-fluxo.py`. Junta traces do fluxo (`--traces-repo`), evidências de evals (`--evidencia`) e o JSON do `monitor-tokens` (`--monitor`) num relatório JSON, Markdown ou CSV: aprovação de primeira, reprovações, escaladas e duração por etapa; papéis e skills cruzando as três fontes; destino dos tokens por tipo de trabalho; histórico de evals com tokens e latência, comparado só nas mesmas condições; e sinais de gargalo com amostra mínima. Refinamento da versão em `docs/analises/v1-14-0-refinamento.md`.
- **Limites:** só lê o que os coletores já gravam; campos nulos do trace (cliente, modelo, tokens) ficam n/d até as fatias críticas. Limiares aceitos pelo dono em 12/12/2026. Associação, não causa. Não é gate de promoção.
- **Recuperação:** reverter o PR; o script não grava nada e não é chamado por hook nem CI.
- **Fatia 2:** a rotina semanal do Spock roda o analisador instalado na janela de 7 dias e acrescenta a seção "Análise do fluxo" ao relatório, com allowlist própria. Falha do analisador deixa a seção indisponível sem derrubar a rotina. `--traces-repo` existe na rotina, mas o timer ainda não o usa.

## Em desenvolvimento — v1.13.0 fatia 4 · Figma no Codex

- **Mudou:** `clientes/codex/config.toml` declara o MCP oficial do Figma (`https://mcp.figma.com/mcp`) com `default_tools_approval_mode = "prompt"` (toda chamada pede confirmação humana) e atualiza `docs/guias/paridade-clientes.md`.
- **Limites:** smoke real com `codex mcp login figma` segue pendente. No Codex não há `guarda-escrita-papel`, então a conferência de `docs/design/figma.json` e a proibição de enviar código privado dependem da confirmação humana em cada chamada.
- **Recuperação:** remover o bloco `[mcp_servers.figma]` e reinstalar a configuração.

## Em desenvolvimento — v1.13.0 fatia 3 · prova real no FigJam

- **Mudou:** visão de contêineres do Puck em `docs/design/arquitetura.md`, projetada num FigJam pelo MCP do Figma e registrada em `docs/design/figma.json`. O `agents/hooks/gitleaks.toml` ancora a exceção ao valor literal exato do `file_key` aprovado pelo dono (14/12/2026) na linha exata desse arquivo.
- **Limites:** a leitura de uma tela real do Figma para implementar permanece pendente; o board FigJam citado deve permanecer com compartilhamento restrito (repositório público).
- **Recuperação:** reverter o PR remove o vínculo e a exceção.

## Em desenvolvimento — v1.13.0 fatia 2 · escrita no Figma só em arquivo registrado

- **Mudou:** o `guarda-escrita-papel` nega escrita no Figma com `fileKey` fora de `docs/design/figma.json`, para qualquer chamador. O Tyrion ganha leitura e `generate_diagram` no Figma (decisão do dono de 12/12/2026).
- **Limites:** a lista de ferramentas de leitura segue os nomes do MCP oficial e precisa ser revista quando ele mudar; uma ferramenta nova de escrita com `fileKey` já cai na regra por padrão. O Codex não tem esse hook.
- **Recuperação:** reverter o PR e reinstalar os hooks.

## Em desenvolvimento — v1.13.0 · fatia 1: vínculo com o Figma

- **Mudou:** contrato `docs/design/figma.json` e `agents/scripts/validar-vinculo-figma.py`, validador offline. Cada item liga um documento do repositório a um nó do Figma e diz quem é a fonte (`repositorio` para diagramas, `figma` para telas). A Zima Blue e o Tyrion passam a registrar os nós no vínculo.
- **Limites:** não chama o Figma; a trava de escrita por `file_key` é a fatia 2 (crítica).

## Em desenvolvimento — v1.12.0 · lote 2, PR B: retirada de `agents/playbooks/`

- **Mudou:** remove `agents/playbooks/` (backend, coesão e acoplamento, banco, documentação, segurança e SRE), as descrições da pasta no README, no `agents/README.md` e nos guias, e o prefixo dela no `verificar-config.py`. O instalador apaga apenas os 7 arquivos gerenciados em `~/.agents/playbooks` (removendo a pasta só se ficar vazia). As referências já apontavam para os guias da Base do Puck desde o PR A (#179).
- **Decisão e pendência:** retirada autorizada pelo dono em 28/12/2026 (ADR 004 aceita); o comparativo de evals sem/com base e a promoção do lock do vault seguem como pendência de acompanhamento.
- **Recuperação:** reverter o PR e reinstalar.

## Em desenvolvimento — higiene de branches (INC-02)

- **Mudou:** novo `manutencao/listar-branches-orfas.py`. Ele lista as branches já mescladas em `dev` ou `main` (inclusive por squash), sem PR aberto, sem tag e com o último commit a 30 dias ou mais. Só lê pelo `gh api` e não apaga nada.
- **Limites:** a remoção continua manual, com autorização a cada vez. Ligar "apagar branch após merge" é configuração do repositório, feita pelo dono.

## Em desenvolvimento — INC-01 · pastas do fluxo por descritor (N5) e lista de permissão no trace (N4)

- **Mudou:** `.puck/estado` e `.puck/traces` passam a ser abertas por descritor, componente a componente e sem seguir symlink (`agents/scripts/pasta_segura.py`). Trava, leitura e gravação do estado, trace e logs do gate usam o descritor, e a troca de uma pasta por symlink depois da abertura não redireciona mais a escrita (N5 do Neo). O trace aceita só `cliente` em `claude`, `codex` ou `gemini` (os nomes do `monitor-tokens`), `modelo` das famílias conhecidas e `card_id` em `T-NNN` ou chave do Plane (N4).
- **Limites:** a raiz do repositório continua aberta seguindo links, como antes. O hook `registrar-autoria-parecer.py` e a leitura dos recibos no `registrar-gate.py` também passam a usar o descritor. Um processo do mesmo usuário fora dos hooks continua podendo reescrever os arquivos.
- **Recuperação:** reverter o PR e reinstalar; `pasta_segura.py` precisa ir junto com `fluxo.py` e `registrar-trace.py`, porque o instalador copia a pasta inteira.

## Em desenvolvimento — saída do gateway LiteLLM

- **Mudou:** sai `infra/gateway/` (LiteLLM, etapa G1), com `gateway-config.py` e os testes. A Íris assume o papel: mesmos nomes `puck/local` e `puck/leve`, só modelos locais, chave por hash e texto fora do log. Os casos do validador foram exportados e passam na Íris.
- **Limites:** a Íris não atende `/v1/messages` (formato da Anthropic) e ainda não foi usada com um Ollama de verdade. `infra/**` continua com piso crítica.
- **Migração, só para quem subiu o gateway:** antes de atualizar, `docker compose -f infra/gateway/compose.yml down`; depois, apagar `~/.config/puck-gateway`.
- **Recuperação:** reverter o PR.

## Em desenvolvimento — guarda-gate com menos atrito em branch sem tarefa

- **Mudou:** sem tarefa na branch, o `guarda-gate` aceita `git push` e `git push -u` sem argumentos quando o upstream é `origin/<branch atual>` (nega `pushRemote` desviado e `push.default` fora de simple, current ou upstream); aceita `gh pr create --head` igual à branch atual; e, por autorização do dono de 10/12/2026, aceita `gh pr merge --match-head-commit <HEAD>` em `dev` para diff leve, com o PR aberto, head igual ao HEAD e todos os checks verdes, incluindo os `checks` do `gates.json`. Antes, esse merge ficava sempre com o dono.
- **Revisão do Neo (B1 e N1):** antes do merge sem tarefa, o hook confere que a `origin/dev` local é a `dev` do servidor. A consulta usa `gh api repos/{owner}/{repo}/git/ref/heads/dev`, no mesmo repositório em que o `gh` mescla. Assim, mover a referência local, trocar o `origin` por `set-url` ou usar `insteadOf` não libera um diff crítico (B1 e B2 do Neo). Sem tarefa, `gh pr create` passa a aceitar só `--base dev`.
- **Limites:** a consulta ao PR (`gh pr view`, 4 s) e à `dev` do servidor (`gh api`, 4 s) negam em falha ou resposta inesperada. Com `origin/dev` desatualizada, o merge pede `git fetch origin`. **Risco residual (N2, anterior a este PR):** `url.*.insteadOf`, `url.*.pushInsteadOf`, `remote.origin.pushurl` e `push.followTags` não são conferidos, porque o uso legítimo global de `insteadOf` é comum. Fica para a próxima rodada. Base `main`/`master` e diffs normal ou crítica continuam como antes.
- **Recuperação:** reverter o PR e reinstalar a configuração; o hook só muda depois de o dono instalar.

## Em desenvolvimento — conexão com a Íris por MCP

- **Mudou:** `aplicar-template-projeto.py --com-iris` instala `.mcp.json` com o MCP de leitura da Íris em loopback fixo (`http://127.0.0.1:8787/mcp`). O ADR 005 separa o uso: produto por HTTP, agente por MCP.
- **Limites:** o caminho foi provado com um servidor descartável e o Claude Code; a validação ponta a ponta no Claude Code e Codex contra a Íris real com Ollama segue pendente (IR2). `.mcp.json` existente não é alterado.
- **Recuperação:** apagar o bloco `iris` do `.mcp.json` e revogar a chave.

## Em desenvolvimento — v1.12.0 · base de conhecimento, validador curar-fonte e lote 1 de cartões (T-155)

- **Mudou:** adiciona `agents/scripts/validar-nota-acervo.py` (com testes TDD e contrato em `agents/scripts/README.md`) para validar offline o formato de notas atômicas da skill `curar-fonte` (frontmatter obrigatório, faixa 2–6 KiB, recusa de symlinks, detecção de segredos óbvios e padrões de injeção). Registra o refinamento, a reconciliação das 11 lacunas de "fonte ausente", o catálogo dos 22 ADRs do Prospero, o índice visual das 13 obras de `livros.pdf` e os hashes SHA-256 dos 12 cartões atômicos gerados em `SecondBrain/Bases/Puck/Engenharia/Cartoes/` em `docs/analises/v1-12-0-base-conhecimento.md`, padronizando as referências operacionais da base para **Puck**.
- **Limites:** o validador é estático (não substitui revisão editorial nem licença); os 12 cartões nascem em `estado: rascunho` no vault local e exigem revisão/promoção de lock pelo dono; a rodada comparativa de evals aguarda T1+T8 da v1.11.0.
- **Recuperação:** reverter o PR no Puck; no vault, os cartões novos ficam isolados em `Engenharia/Cartoes/` sem alterar o lock vigente.

## v1.11.0 — 2026-12-09 · evals, autoria de parecer e novas stacks

- `--com-acervo` instala o leitor com validação de commit, manifesto e hashes. Com `--condicao com-base`, o executor medeia as consultas e registra a condição, o lock e as leituras concluídas. A regressão compara condições equivalentes e reprova quando um caso perde metade ou mais das rodadas aprovadas.
- Os evals de código aplicam as alterações permitidas em cópias descartáveis. O Docker local usa imagem fixada e rede desativada. O aceite fica no executor. O executável do cliente roda no host e precisa ser confiável.
- O gate de parecer pode exigir um recibo vinculado à saída do revisor no Claude Code, à tarefa, ao papel e ao commit. A autoria no Codex permanece pendente. O gate de vermelho pode exigir base verde e códigos de falha explícitos.
- A CI rápida do template exige lint. O aplicador oferece PHP, Go, Spring Boot e Quarkus e preserva o esqueleto Java genérico. O README e a documentação dos agentes foram alinhados à configuração registrada.
- Claude Code passa a ser o cliente principal. Codex continua na matriz de paridade. Gemini entra como cliente adicional no planejamento da v1.14.0.
- Para adotar os hooks, reinstale a configuração. Nos consumidores, atualize o workflow e o lint juntos. Para recuar, reverta as alterações no consumidor, reinstale a configuração anterior ou rode os evals na condição `sem-base`, conforme o recurso adotado.

## v1.10.0 — 2026-12-07 · versão, orçamento e evals

- `--com-estabilidade` instala as ferramentas para conferir partida, migração, saúde, E2E, restauração, rollback e carga HTTP em ambiente efêmero.
- `--com-evals` instala o gate de evidência de regressão da promoção. O executor local liga cada resultado ao commit do candidato e ao dataset sanitizado. A skill `fechar-versao` orienta a conferência conjunta das provas.
- A guarda de sessão avisa a partir de 80 mil tokens de entrada e restringe ferramentas acima de 100 mil nos clientes configurados. A decisão usa a última medida registrada na transcrição. O monitor de tokens pode atribuir fase pelo trace do fluxo quando o turno tem identificador de tarefa.
- Para adotar os hooks, reinstale a configuração a partir da versão publicada. Os templates são opcionais. Para voltar, reinstale a configuração da `v1.9.0` e reverta as alterações aplicadas no consumidor.

## v1.9.0 — 2026-12-07 · projeto, CI e padrão visual

- `criar-projeto` prepara projetos com esqueletos em Python, Node ou Java. O perfil declara skills locais e protege o núcleo. O instalador fixa a versão do Puck por projeto. O hash da composição muda com o novo hook e passa a refletir a pasta inteira de cada skill declarada.
- Os templates de CI exigem os checks declarados e verificam fronteiras de importação na CI rápida. A CI completa informa complexidade, duplicação e cobertura. O esqueleto Node grava LCOV e exige ao menos 70% de cobertura de linhas. A auditoria Python instala o pip-audit e suas dependências por hash.
- O fluxo de arquitetura registra a decisão e aplica restrições verificáveis. O design inclui tokens e um verificador de cores, fontes e contraste. O [ensaio visual](agents/templates/ci/exemplos/rnf11/README.md) cobre a demonstração em Chromium.
- O [sandbox opcional](agents/templates/sandbox/README.md) passou pelo ensaio de partida e reinício com Dev Container CLI e volumes sem login. O código da mesma sessão ainda pode ler os volumes de credenciais. O isolamento completo depende da proxy. O ensaio registrou um aviso de compatibilidade entre a versão de Node da imagem e a exigida pelo pacote do Claude Code.

Para adotar os novos hooks e skills, reinstale a configuração a partir desta tag. Projetos existentes podem adotar os templates gradualmente. Para recuperar a configuração anterior, reinstale a partir da `v1.8.0` e reverta as alterações aplicadas em cada consumidor.

## v1.8.0 — 2026-12-06 · especificação até o card

Esta versão completa os fluxos de descoberta e planejamento com as skills de especificação, a política local do Plane e a correção B2 das guardas. Os validadores e os gates documentais já foram publicados na v1.7.1.

### B2 · orçamento do guarda-gate

- **Mudou:** o `guarda-gate` compartilha limites e caches dentro de cada decisão, deduplica expansões e verifica manutenção sem materializar todos os alvos. Análise necessária incompleta por complexidade passa a negar com código 2, inclusive sem ativação confirmada, conforme autorização do dono em 29/11/2026. Comandos completos sem alvo protegido continuam passando.
- **Limites:** interrupção temporal exige POSIX e thread principal; prazo interno de 8 s, sem aumentar os 10 s do cliente. Limites e ressalvas em [hooks](agents/hooks/README.md#orçamento-do-guarda-gate-b2). Smoke no cliente real relatado pelo dono em 01/12/2026, sem log anexado; chamadas diretas de ativação por outro hook conservam o comportamento anterior.
- **Recuperação:** reverter o PR. A proteção só vale depois da reinstalação pelo dono; esta mudança não instala nem altera a configuração do cliente.

### v1.8.0 PR4 · quadro com política local

- **Mudou:** `gerir-quadro` orienta projeto, estados, épicos, cópia de cards e eventos pelo MCP oficial. `politica-quadro.py` valida pacotes sem rede, credenciais ou estado próprio, com autoria independente, provas do SHA e parser/entrada limitados. Contrato em `agents/scripts/README.md`; D4 registrada na ADR 002.
- **Limites:** a política não intercepta o MCP nem autentica papéis. Consulta, releitura e reconciliação dependem da sessão; não há listener, transação distribuída ou prova de integração real neste PR. Rastro continua pendente.
- **Recuperação:** reverter o PR; reinstalação pelo dono. Escritas remotas anteriores exigem reconciliação separada, sem exclusão automática.

### v1.8.0 PR3 · skills de especificação até o card

- **Mudou:** `escrever-card` usa o molde e os validadores locais, sem integração com Plane; o planejamento usa essa skill e propõe até 10 cards com roadmap em `.contexto/`. A `gerar-prd` usa `docs/prd/` e inclui modo de descoberta; `gerar-hld` pede C4 níveis 1 e 2 quando sustentados e restrições verificáveis `RA-001`. O Sherlock pode escrever em `docs/cards/`.
- **Limites:** a proposta de roadmap não altera `docs/roadmap.md`; o Oráculo decide essa mudança. Os validadores conferem estrutura e rastreabilidade, não qualidade semântica nem implementação.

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
