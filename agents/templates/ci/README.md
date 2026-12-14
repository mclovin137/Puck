# Defaults de CI para consumidores

Modelo de branches: PRs de implementação vão para `dev` e rodam `ci-rapida.yml` (segredos, sintaxe, lint e testes). O PR de virada de versão `dev → main` roda `ci.yml` completo, mais `pentest.yml` pela label quando aplicável. `main` só recebe versões fechadas com a skill `fechar-versao`. Configure `dev` como branch base padrão dos PRs de implementação.

Este template é um ponto de partida que exige adaptação por projeto. Ele fecha em falha: ausência dos contratos ou scripts locais não produz check verde. Não executa modelos de linguagem nem presume stack ou comando de teste.

## Contrato exigido

- `docs/lib.md` (modelos em `../docs/`): inventário das bibliotecas diretas e críticas transitivas, com fonte de versão nos manifests/lockfiles e atualização na mesma alteração que modifica essas fontes.
- `docs/rules.md`: regras vigentes do consumidor; não substitua regras locais pela configuração instalada.
- `docs/verificacao.md`: comandos de verificação, alcance e limitações, sem logs ou dados de execução.
- `scripts/ci/lint.sh`: executável e implementado para a stack; a CI rápida exige o arquivo e falha se ele estiver ausente ou se não executar o lint.
- `scripts/ci/code-review.sh`, `security-review.sh`, `test-review.sh` e `architecture-review.sh`: executáveis, revisados e implementados para a stack do consumidor. Code review verifica consistência entre manifests/lockfiles e `docs/lib.md`; arquitetura usa análise adequada à stack declarada e pode publicar métricas informativas. Cada script termina com código diferente de zero quando a verificação falhar ou não puder ser executada. Não use `|| true`, caminhos opcionais nem saída de sucesso em caso de ferramenta ausente.
- `.gitleaks.toml`: configuração auditável (pode estender as regras padrão); Gitleaks roda sobre o histórico completo por imagem `ghcr.io/gitleaks/gitleaks:v8.30.1`. Não suprima alertas sem justificativa verificável.

Adapte o branch de integração e os comandos antes de ativar. Mantenha permissões somente leitura, SHA imutável para Actions, `persist-credentials: false`, cancelamento apenas para execuções concorrentes da CI e o job de gate como check obrigatório da proteção de branch (`gate-rapida` em `dev`, `gate` em `main`; ver "Gate obrigatório"). Falha, cancelamento e job ignorado não equivalem a sucesso.

## Gate obrigatório

O job `gate` (nome fixo, `if: ${{ always() }}`, sem `permissions` próprio) existe em `ci.yml` (`code-review`, `security-review`, `test-review`, `architecture-review`); `ci-rapida.yml` tem o job `gate-rapida` (`testes-e-segredos`), com nome distinto para não colidir com o `gate` da CI completa. Ele roda `python3 scripts/ci/verificar-gate.py <jobs>`, instalado pelo template, com `NEEDS: ${{ toJSON(needs) }}` por `env` (nunca interpolado no `run`).

- Aprova só quando todo job listado está em `needs` com resultado `success`. Recusa (saída 1) `NEEDS` ausente, vazio ou malformado, job ausente, `skipped`, `cancelled`, `failure`, resultado desconhecido e job em `needs` fora da lista (lista desatualizada). Argumentos inválidos ou duplicados saem com 2.
- `needs` e os argumentos do script devem ser o mesmo conjunto; ao adicionar um job obrigatório, atualize os dois.
- Exigir `gate-rapida` na proteção de `dev` e `gate` na de `main` é configuração do dono, fora do repositório. Recomenda-se CODEOWNERS para `.github/workflows/` e `scripts/ci/`, para que mudança no gate exija revisão do dono.
- O script imprime nomes e resultados não `success` com `repr()`, sem quebra de linha crua nem comando de workflow interpretável.
- Limite conhecido: remover um job e o argumento correspondente no mesmo PR passa no script; a defesa é a revisão (mudança em CI) e a proteção de branch.
- Exclusões: os workflows do próprio Puck (`.github/workflows/`) não usam este script; `verificar_resultado_testes.py` (teste pulado/prova nomeada no JUnit) está fora deste bloco.

### Primeiro PR de um consumidor novo

Se o template completo passar de 30 arquivos, divida a instalação em PRs para `dev`. Inclua no primeiro a `ci-rapida.yml`, o esqueleto e seus manifests, a configuração do Gitleaks, `scripts/ci/requisitos-metricas.txt` e os scripts que a CI rápida chama. Inclua também os contratos, a versão fixada e, se escolhido, o controle detectivo com a base inicial gerada pelo fluxo de criação.

Confira o tamanho pelo diff entre a base e o candidato. Aguarde `gate-rapida` e confira a execução do passo de instalação por hash antes de integrar o primeiro PR. Abra os PRs restantes a partir da `dev` atualizada. Depois de instalar a CI completa e adaptar os scripts de revisão do consumidor, confira a saída do passo informativo de métricas no PR de promoção. O gate da CI completa pode ficar verde mesmo quando esse passo falha.

## Arquitetura

O gate inclui `architecture-review` e exige um adaptador declarado em cada consumidor. A CI pode verificar contratos e publicar métricas informativas; não deve executar LLM nem impor limite numérico sem decisão do projeto.

Este adaptador foi desenvolvido para a configuração Python deste repositório. A avaliação somente leitura do projeto `jonatasfernandespimenta/arch-fitness-review` (commit `a07ea4184b431308d6379ec5df2f5245b8590c63`, licença MIT) identificou análise estática acoplada a TypeScript/JavaScript e um interpretador LLM; o pacote não foi instalado nem executado e nenhum código foi copiado. O repositório de origem descrevia caminhos que poderiam converter erro de configuração/analisador em saída vazia, então não foi usado diretamente como gate. Consumidores Java, TypeScript e outras stacks precisam implementar e declarar um adaptador próprio; o template falha sem ele.

### Fronteiras de import (`verificar-arquitetura.py`)

O aplicador copia `scripts/ci/verificar-arquitetura.py` (cópia idêntica de `agents/scripts/`, com teste de paridade) e a `ci-rapida.yml` o executa antes dos testes. O passo exige `docs/arquitetura/restricoes.json` quando o arquivo existe no commit base do PR. Para projetos que ainda não declararam restrições, `--se-existir` permite a ausência do arquivo e exibe um aviso. Violações saem com código 1. Erros de entrada, arquivos não analisáveis e regras sem origens ou destinos correspondentes saem com código 2. Regras e limites da v1 estão na skill `verificar-arquitetura`.

A CI verifica a presença do arquivo existente na base. Alterações no conteúdo das regras, no verificador ou no workflow continuam sujeitas à revisão do PR e ao gate `fronteiras` do fluxo `arquitetura`.

## Métricas de qualidade

O job `test-review` do `ci.yml` tem, depois dos testes, o passo `Métricas de qualidade (informativo)` com `continue-on-error: true`. Ele instala `scripts/ci/requisitos-metricas.txt` por hash num venv em `$RUNNER_TEMP` e imprime complexidade, duplicação e cobertura no resumo do job. É só informação: não entra no `gate` nem reprova o job. `ci-rapida.yml` não roda métricas; só quando o PR altera `scripts/ci/requisitos-metricas.txt` (por exemplo, PR do Dependabot) o passo `Dependências das métricas (só se alteradas)` instala o arquivo por hash e reprova se a instalação falhar. Detalhes em `metricas/README.md`.

## CD

Template opcional em [`cd/`](cd/README.md) (`aplicar-template-projeto.py --com-cd`): `cd-production.yml` por tag, `rollback.yml` manual e scripts `scripts/cd/*.sh` que falham até serem adaptados; referência Cloud Run em `cd/adaptadores/`. Não copie publicação fictícia: sem alvo, processo de recuperação, ambiente protegido e SHA imutável, não há CD. A configuração deste repositório não instala nem ativa publicação.

## Controle detectivo de merges

Template opcional em [`detectivo/`](detectivo/) (`aplicar-template-projeto.py --com-detectivo`), portado do Puck IA (ADR 014, commit `101ca1d`): instala `.github/workflows/historico-merges.yml` e `scripts/ci/verificar-merges-pr.py`. Serve a repositório privado no plano Free, que não tem branch protection nem rulesets. Não impede push direto: a cada push em `dev`/`main`, toda segunda-feira e por disparo manual, reprova commit da cadeia de primeiro pai que não seja o `merge_commit_sha` de um PR mesclado naquela base, PR mesclado que deixou de ser ancestral (ramo rebobinado), histórico reescrito e ramo `dev`/`main` sem base configurada. Permissões só leitura, actions por SHA e `persist-credentials: false`.

Contrato do consumidor: `.github/merges-base.json` = `{"desde": {"main": "<sha>", "dev": "<sha>"}}`, com o sha a partir do qual o histórico é conferido. Sem ele o workflow falha (saída 2), como os `*-review.sh` até serem adaptados; a skill `criar-projeto` grava o arquivo no primeiro PR. Limite: merge por rebase com vários commits gera falso vermelho; use merge commit ou squash.

Limite: quem é vigiado pode desligar o vigia. O checkout usa `ref: dev` e a execução agendada parte da branch padrão (`dev`), então um push direto em `dev` que altere `scripts/ci/verificar-merges-pr.py`, `.github/merges-base.json` ou o próprio workflow (ou o apague) passa a rodar o código alterado ou elimina as execuções, sem alerta. Monitore fora do repositório: falha do workflow e ausência de execução (nenhuma rodada na última semana) contam como alerta; mudança nesses três arquivos só por PR revisado.

## Gate de evals em promoções

`aplicar-template-projeto.py --com-evals` instala `evals.yml` e o verificador offline. Configure `evidencia-evals` como check obrigatório em `main` ou `master` caso o repositório suporte proteção de branch. A execução usa permissões de leitura e não precisa de credencial de modelo.

1. Versione o dataset sanitizado em `evals/dataset.json`. Atualize o candidato com a branch de destino e faça a execução local com `executar-evals.py`.
2. Se a execução concluir sem falha crítica, faça um último commit que altere exclusivamente `evals/evidencia.json`, na branch do PR de promoção. Se o código ou o dataset mudar, gere nova evidência no novo candidato. O pai desse último commit é o candidato validado.
3. Confira o check `evidencia-evals` no PR. Evidência ausente, incompleta, divergente ou com falha crítica reprova. O workflow lê a evidência anterior da branch de destino. Se as condições forem equivalentes, informa a variação de rodadas aprovadas por caso e reprova o caso que perdeu metade ou mais das rodadas aprovadas antes. Reprovação comum sem queda e falta de comparação são informativas.

O check confere estrutura, vínculo e critérios declarados. A autenticidade da execução local e a sanitização continuam sob responsabilidade de quem produz e revisa a evidência. Mantenha a revisão das alterações no workflow e nos validadores. O check precisa estar verde no candidato efetivamente promovido.

O [ensaio RF14](exemplos/rf14/README.md) liga o executor ao passo instalado em um Git temporário com dados sintéticos.

## Ambiente efêmero de estabilidade (RF13)

`aplicar-template-projeto.py --com-estabilidade` instala `scripts/ci/ambiente-efemero.py`. Chame a CLI num runner Linux com Docker Engine local em `/var/run/docker.sock`, com a imagem Linux do candidato já construída. Use a [skill de estabilidade](../../skills/validar-estabilidade/SKILL.md) para os ensaios de recuperação e carga.

```bash
python3 -IB scripts/ci/ambiente-efemero.py --imagem sha256:ID_LOCAL_COMPLETO --commit SHA_COMPLETO > estabilidade.json
```

A imagem deve ter a label `org.opencontainers.image.revision` com o SHA, `/bin/sleep` compatível com `infinity` e quatro executáveis em `/puck-estabilidade/`:

| Arquivo | Comportamento |
| --- | --- |
| `migrar` | Cria o estado sintético e migra a partir de `/dados` vazio |
| `servir` | Inicia em primeiro plano e disponibiliza a aplicação no loopback |
| `saude` | Retorna 0 somente quando a aplicação estiver pronta |
| `e2e` | Usa a interface real no loopback e confere o efeito observável em dados sintéticos |

Um contêiner por execução, sem portas publicadas ou acesso externo à rede. A imagem roda com UID/GID 65532, sem capabilities, com raiz somente leitura, 1 CPU, 512 MiB e 128 processos. Use `/tmp` e `/dados` para escrita temporária. A imagem não pode declarar `VOLUME`. Para serviços separados, adote a alternativa da skill. Use somente imagens confiáveis, com dependências empacotadas e sem credenciais de produção. A label vincula a declaração de revisão e o ID identifica a imagem local. A origem da imagem depende do processo de build do consumidor.

`--prazo` define de 1 a 300 segundos por etapa (padrão 60), incluindo um prazo único para aguardar saúde e um por comando de limpeza. Com argumentos válidos a CLI emite JSON com `versao_esquema`, `commit`, `imagem` e `etapas`, sem dados dos comandos internos. As etapas começam como `nao_executada` e podem registrar `ok`, `falhou`, `tempo_esgotado`, `interrompida` ou `erro_infraestrutura`. Saída **0** aprova todas as etapas e a limpeza. Saída **1** indica uma etapa da aplicação sem sucesso. Saída **2** indica entrada, infraestrutura, interrupção, timeout ou limpeza sem confirmação.

Antes de aprovar a limpeza, o executor exige que o Docker confirme a ausência de contêineres com a label daquela execução. Após uma remoção bem-sucedida, consulta novamente a mesma label. Contêiner residual, erro ou timeout na consulta impedem a saída zero.

Após SIGKILL, falha do daemon ou limpeza sem confirmação, inspecione somente os recursos com a label `org.puck.estabilidade.execucao` e o identificador da execução antes de remover o contêiner descartável correspondente. O executor não remove imagens ou recursos de outras execuções.

### Medir a restauração (RPO e RTO)

`--com-estabilidade` também instala `scripts/ci/medir-restauracao.py`. O adaptador do consumidor executa o backup e a restauração no ambiente descartável e coleta as observações. A CLI compara os valores restaurados e as metas do PRD com os dados coletados.

```bash
python3 -IB scripts/ci/medir-restauracao.py < observacoes.json > restauracao.json
```

Use um objeto JSON UTF-8 de até 16 KiB com os seguintes campos obrigatórios.

| Campo | Valor |
| --- | --- |
| `versao_esquema` | Inteiro `1` |
| `commit` e `imagem` | SHA completo do candidato e ID local completo da imagem testada, no mesmo formato do relatório RF13 |
| `ultima_confirmada` | Objeto com `sequencia` e `instante_ms` da última escrita sintética confirmada antes da perda |
| `ponto_recuperado` | Objeto com `sequencia`, `instante_ms` e o `sha256` esperado para o estado completo até a última escrita recuperada |
| `perda_ms` e `pronto_ms` | Instantes da interrupção simulada e do fim da verificação de prontidão e leitura dos valores restaurados |
| `sha256_restaurado` | SHA-256 observado, em hexadecimal minúsculo, da mesma projeção dos valores lidos após restaurar |
| `metas` | Objeto com `rpo_ms` e `rto_ms` do PRD |

Numere as escritas confirmadas consecutivamente a partir de 1, com um registro por escrita. Faça pelo menos uma escrita recuperável. Use o mesmo relógio monotônico e inteiros não negativos de até 64 bits com sinal para sequências, instantes e metas. Guarde o checksum esperado antes da perda, sobre uma representação determinística que inclua os identificadores e valores de todos os registros da fixture, ordenados por sequência. Calcule o checksum observado da leitura da aplicação restaurada com a mesma representação.

O RPO observado é a diferença entre os instantes das duas escritas. O RTO é o tempo entre perda e prontidão verificada. A diferença entre as sequências informa quantos registros foram perdidos. O relatório vincula as medições ao commit e à imagem, sem incluir os checksums ou dados da fixture. A saída é **0** quando os valores conferem e as duas metas são atendidas, **1** quando há divergência ou alguma meta é excedida e **2** quando a entrada está ausente, incompleta ou inválida. Checksum divergente deixa as medições nulas.

Anexe o relatório à evidência do RF13 junto da prova do adaptador e do rollback. A CLI confere a consistência das observações fornecidas pelo adaptador. A coleta de prontidão, os ensaios com a aplicação consumidora e a prova de rollback seguem o roteiro da [skill de estabilidade](../../skills/validar-estabilidade/SKILL.md).

### Conferir o rollback (RF13)

`--com-estabilidade` instala `scripts/ci/conferir-rollback.py`. O adaptador executa o rollback no ambiente descartável e coleta a identidade da aplicação, o resultado de saúde e as observações de leitura e escrita após a troca.

```sh
python3 -IB scripts/ci/conferir-rollback.py < observacoes-rollback.json > rollback.json
```

O objeto JSON UTF-8 (até 16 KiB, esquema 1, sem campos extras ou chaves duplicadas) contém:

| Campo | Valor |
| --- | --- |
| `versao_esquema` | Inteiro `1` |
| `candidato`, `anterior`, `observado` | Objetos com `commit` (40 hex minúsculos) e `imagem` (ID ou digest no formato `sha256:` seguido de 64 hex minúsculos) |
| `estrategia_dados` | `manter`, `restaurar` ou `reverter_migracao` |
| `saude` | Booleano coletado depois do rollback |
| `leitura` | `esperado` para os dados que devem sobreviver ao procedimento e `observado` para os valores lidos após o rollback |
| `escrita` | `chave_ausente_antes` (booleano), `esperado` para o valor novo e `relido` para o valor obtido em uma leitura separada após a confirmação da escrita |

Fixe a versão anterior esperada antes da troca e colete a versão observada da aplicação que atendeu aos testes. Consulte uma chave sintética nova antes de escrevê-la. Calcule os checksums SHA-256 em 64 hex minúsculos sobre a mesma representação de cada valor esperado e coletado. Use `null` em `leitura.observado` ou `escrita.relido` se a leitura falhar ou o valor estiver ausente.

A saída `0` exige que a identidade observada coincida com a anterior, que o commit e a imagem tenham mudado, que a saúde passe e que os valores batam na leitura e na releitura da chave nova. A saída `1` indica prova reprovada. Ambas emitem JSON com identidades, estratégia e verificações, sem conteúdo ou checksums da fixture. A saída `2` indica entrada inválida e escreve o diagnóstico em stderr. Anexe o relatório e a evidência do adaptador ao RF13, com a confirmação da limpeza.


### Conferir o conjunto de evidências RF13

Com `--com-estabilidade`, use `scripts/ci/conferir-evidencias.py` para conferir se os relatórios vieram do mesmo candidato e se cada prova passou. Informe o commit e o ID local da imagem fixados antes do ensaio, além das metas do PRD quando a aplicação tiver estado persistente.

```sh
python3 -IB scripts/ci/conferir-evidencias.py --commit "$commit" --imagem "$imagem" \
  --rpo-ms 5000 --rto-ms 30000 < pacote-rf13.json
```

O pacote é um objeto JSON UTF-8 de até 16 KiB, sem chaves duplicadas. Inclua os relatórios v1 e os códigos de saída das ferramentas.

| Chave | Relatório |
| --- | --- |
| `codigos` | Objeto com o código de saída capturado para cada relatório presente. Uma saída diferente de zero reprova a prova correspondente. |
| `ambiente` | Saída de `ambiente-efemero.py`, com todas as etapas até a confirmação da limpeza |
| `restauracao` | Saída de `medir-restauracao.py`, com valores conferidos e medições nas metas informadas |
| `rollback` | Saída de `conferir-rollback.py`, com retorno à versão anterior e verificações após a troca |

Para aplicação sem estado persistente, registre a justificativa e use `--sem-estado` no lugar das metas. Nesse modo, o pacote tem `ambiente` e `codigos.ambiente`. O resumo marca restauração e rollback como `nao_aplicavel`.

O código de saída é **0** para conjunto aprovado, **1** para prova reprovada ou divergente e **2** para pacote ou parâmetros inválidos. As saídas 0 e 1 emitem um resumo JSON v1 com o candidato e o estado de cada verificação. Preserve os relatórios originais com seus hashes. A conferência offline cobre a consistência do pacote. A origem dos relatórios e o ensaio na aplicação consumidora são conferidos na promoção.

## Carga HTTP local (RP08)

`--com-estabilidade` também instala `scripts/ci/carga.py`. Inclua o script e o Python na imagem de teste, suba a aplicação com dados sintéticos e execute o ensaio no mesmo ambiente descartável, após a saúde passar e antes da limpeza. Use rede desabilitada, sem publicar portas. O ponto de entrada do RF13 encerra o contêiner ao final do E2E. Use o ciclo de subida e limpeza do consumidor para a execução de carga e capture o JSON no host.

Exemplo de comando dentro do ambiente local. Troque taxa, rota e metas pelos valores do PRD.

```bash
python3 -IB scripts/ci/carga.py --porta 8080 --caminho /fixture \
  --taxa 5 --p95-ms 40 --p99-ms 80 --erros-pct 1
```

O ensaio faz GET em `127.0.0.1` com caminho literal ASCII de até 256 caracteres. Aceita letras, dígitos, `/._~-`, com uma única barra inicial. A janela padrão é de 1800 segundos e pode ser encurtada com `--duracao` para verificar o cenário. A taxa é de 1 a 20 requisições por segundo, com uma em andamento por vez e prazo máximo de dois segundos por tentativa dentro da janela. Slots vencidos são contados como perdidos. Respostas fora de 2xx, falhas de rede e cabeçalhos incompletos ou acima de 16 KiB contam como falhas. Redirecionamentos não são seguidos.

O JSON v1 registra cenário, metas, medições e resultado. Mede p95 e p99 por posto mais próximo até o cabeçalho completo das respostas 2xx. A taxa de erro soma falhas e perdas e divide pelo total previsto. Zero respostas 2xx reprova. O código de saída é **0** se as metas passarem, **1** se o resultado reprovar e **2** em entrada inválida ou interrupção. Preserve o JSON com a identificação do candidato e a confirmação da limpeza. Se o PRD exigir múltiplas rotas, concorrência, taxas maiores ou medir até o corpo da resposta, use o seu adaptador no ambiente descartável.

## Pentest (`pentest.yml`)

Pipeline de segurança pesado, separado da CI de toda PR: roda **somente** por `workflow_dispatch` (perfil `baseline` ou `completo`) ou ao aplicar a label `pentest` numa PR. Etapas: `preflight` (escopo, scripts, imagem DAST por digest, alvos só locais salvo `autorizacao_externa`) → `gates-estaticos` (security-review do projeto e Gitleaks) → `pentest` (ambiente efêmero, seed, testes de segurança pela tela com Playwright, ZAP baseline e, no perfil completo, varredura ativa; gate de achados; artefatos com retenção de 7 dias; teardown sempre) → `gate-pentest`. Procedimento e checklist na skill `pentest`; dono: agente Mr. Robot, com mapa de superfície e triagem do Neo.

Contrato do consumidor (ausência falha):

- `security/pentest/escopo.json` — ver [exemplo](pentest/escopo.exemplo.json). Alvos só loopback, faixa privada ou serviço declarado em `servicos`; IP em notação não canônica, link-local e metadados de nuvem são rejeitados. Alvo externo só se o host estiver em `vars.PENTEST_ALVOS_EXTERNOS_AUTORIZADOS`, mantida pelo dono fora do PR (o Mr. Robot não pode criá-la).
- `scripts/pentest/validar-escopo.py` e `zap-plan.py` — copiar de [`pentest/`](pentest/) sem alterar a lógica; o plano do ZAP aplica exclusões, duração e limite de taxa do escopo.
- `scripts/pentest/ambiente-up.sh`, `seed.sh`, `ui-security.sh`, `gate.sh`, `ambiente-down.sh` — executáveis, idempotentes e sem interação humana: ambiente novo por execução, seed determinístico, specs independentes com `PENTEST_RUN_ID`, teardown completo. `gate.sh relatorio` falha com achado crítico/alto não aceito (aceite de risco só em arquivo versionado com dono e validade).
- `security/pentest/triagem.json` — decisões do Neo por achado (`descartado`/`rebaixado` com evidência); o `gate.sh` **da base** recebe `relatorio` e a triagem da base e bloqueia todo crítico/alto não descartado/rebaixado, inclusive `candidato` e `inconclusivo`. `alertas_aceitos` (falso positivo do ZAP) também só vale a partir da base.
- `vars.ZAP_IMAGE` fixada por digest (`ghcr.io/zaproxy/zaproxy@sha256:…`). Apenas runners hospedados pelo GitHub.

Artefatos só sobem se o gitleaks não achar segredo em `relatorio/`. **Aplicar a label `pentest` ou disparar o workflow equivale a autorizar a execução do código do PR no runner**: só o dono faz isso, depois de revisar o diff; validador e gerador do plano vêm da base do PR.

Para exigi-lo antes de release, **não** use `gate-pentest` como status check obrigatório (job pulado por outra label conta como sucesso no GitHub). Verifique o **job** `pentest` no SHA do candidato (não só a conclusão da execução, que pode ter jobs pulados): `id=$(gh run list --workflow pentest.yml --commit <sha> --json databaseId,conclusion --jq '[.[]|select(.conclusion=="success")][0].databaseId')` e depois `gh run view "$id" --json jobs --jq '.jobs[]|select(.name=="pentest").conclusion'` deve ser `success`.

## Card do PR (INC-08, rascunho)

`aplicar-template-projeto.py --com-card` instala `.github/workflows/card.yml` e os scripts `rastrear-card.py` e `registrar-trace.py` em `scripts/ci/`. O job confere que o corpo do PR tem exatamente uma linha `Card: T-NNN` ou `Sem card: <motivo>`. O corpo é passado por variável de ambiente e gravado em arquivo, sem ser interpretado pelo shell. O trace fica em `.puck/` local, fora do CI, e por isso aqui só a declaração é conferida.
