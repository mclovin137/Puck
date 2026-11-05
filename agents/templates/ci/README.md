# Defaults de CI para consumidores

Modelo de branches: PRs de implementação vão para `dev` e rodam só `ci-rapida.yml` (segredos e sintaxe). O PR de virada de versão `dev → main` roda `ci.yml` completo, mais `pentest.yml` pela label quando aplicável. `main` só recebe versões fechadas com a skill `fechar-versao`. Configure `dev` como branch base padrão dos PRs de implementação.

Este template é um ponto de partida que exige adaptação por projeto. Ele fecha em falha: ausência dos contratos ou scripts locais não produz check verde. Não executa modelos de linguagem nem presume stack ou comando de teste.

## Contrato exigido

- `docs/lib.md` (modelos em `../docs/`): inventário das bibliotecas diretas e críticas transitivas, com fonte de versão nos manifests/lockfiles e atualização na mesma alteração que modifica essas fontes.
- `docs/rules.md`: regras vigentes do consumidor; não substitua regras locais pela configuração instalada.
- `docs/verificacao.md`: comandos de verificação, alcance e limitações, sem logs ou dados de execução.
- `scripts/ci/code-review.sh`, `security-review.sh`, `test-review.sh` e `architecture-review.sh`: executáveis, revisados e implementados para a stack do consumidor. Code review verifica consistência entre manifests/lockfiles e `docs/lib.md`; arquitetura usa análise adequada à stack declarada e pode publicar métricas informativas. Cada script termina com código diferente de zero quando a verificação falhar ou não puder ser executada. Não use `|| true`, caminhos opcionais nem saída de sucesso em caso de ferramenta ausente.
- `.gitleaks.toml`: configuração auditável (pode estender as regras padrão); Gitleaks roda sobre o histórico completo por imagem `ghcr.io/gitleaks/gitleaks:v8.30.1`. Não suprima alertas sem justificativa verificável.

Adapte o branch de integração e os comandos antes de ativar. Mantenha permissões somente leitura, SHA imutável para Actions, `persist-credentials: false`, cancelamento apenas para execuções concorrentes da CI e o job `gate` como check obrigatório da proteção de branch. Falha, cancelamento e job ignorado não equivalem a sucesso.

## Arquitetura

O gate inclui `architecture-review` e exige um adaptador declarado em cada consumidor. A CI pode verificar contratos e publicar métricas informativas; não deve executar LLM nem impor limite numérico sem decisão do projeto.

Este adaptador foi desenvolvido para a configuração Python deste repositório. A avaliação somente leitura do projeto `jonatasfernandespimenta/arch-fitness-review` (commit `a07ea4184b431308d6379ec5df2f5245b8590c63`, licença MIT) identificou análise estática acoplada a TypeScript/JavaScript e um interpretador LLM; o pacote não foi instalado nem executado e nenhum código foi copiado. O repositório de origem descrevia caminhos que poderiam converter erro de configuração/analisador em saída vazia, então não foi usado diretamente como gate. Consumidores Java, TypeScript e outras stacks precisam implementar e declarar um adaptador próprio; o template falha sem ele.

## CD

Não copie um workflow de publicação por padrão. Configure CD apenas após declarar o alvo, o processo de publicação e recuperação, o ambiente protegido com aprovação exigida, a validação da execução CI bem-sucedida para o mesmo SHA de 40 caracteres e o script `scripts/cd/publicar.sh`. A publicação deve receber somente esse SHA imutável. Ausência de qualquer pré-condição deve falhar; não substitua por `echo`, `true` ou deploy de exemplo. A configuração deste repositório não instala nem ativa publicação.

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
