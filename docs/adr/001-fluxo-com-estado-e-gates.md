# ADR 001: fluxo com estado em disco e gates por código de saída

- **Status:** proposta, aguardando a revisão do Yoda. O dono decidiu em 27/11/2026: ativar o fluxo no Puck no PR 5 do bloco v1.7.0; parecer preso ao commit (D7); os três cortes abaixo; D8 (o agente nunca mescla em `main`/`master`). As demais decisões não têm aceite registrado à parte.
- **Redação:** Severino (PR 1), a partir do brief revisado da v1.7.0. Origem: [plano](../plano-fluxo-puck-ia.md), seções 4.1 e 4.3.

## Contexto

As skills descrevem as etapas em texto, e cumprir depende de o modelo obedecer. Push, abertura de PR e merge precisam depender de gates verificáveis por código de saída. O modelo de ameaça é desobediência ou erro do agente, não adulteração deliberada.

## Decisões

- **D1 Ativação.** Repositório ativado é o que tem `.puck/gates.json` na árvore, em `HEAD` ou em `refs/remotes/origin/{dev,main,master}`. Os hooks só negam por exceção depois de confirmar a ativação. O PR 5 exige o arquivo no Puck.
- **D2 Estado** em `<raiz principal>/.puck/estado/` (pai do git common dir, comum às worktrees), ignorado por `.git/info/exclude`, diretório 0700, arquivos 0600, sem symlink, escrita atômica com `flock`.
- **D3 Base congelada.** `iniciar` grava `base` e `base_sha`; `gates.json`, política e revisores críticos vêm desse commit. Bootstrap (árvore) só quando a ref existe e o caminho falta nela, e aparece no resumo. A definição do fluxo é copiada para o estado com hash.
- **D4 Árvore limpa** antes e depois de cada gate, com o git do usuário; vínculo pelo `HEAD^{tree}`.
- **D5 Só a sessão principal conduz.** Imposto por hook no Claude (PR 2); no Codex é limite.
- **D6 `needs_decision`.** Só `fluxo.py decidir`, com TTY e confirmação em `/dev/tty`; tentativas nunca zeram.
- **D7 Parecer preso ao commit.** Vale o último parecer de cada revisor no HEAD; todos ok e obrigatórios presentes.
- **D8 Merge.** O agente só mescla tarefa com base `dev`, na etapa `integrar`. Base `main`/`master` e promoção são mescladas pelo dono na interface do GitHub; a `fechar-versao` muda no PR 4.

O PR 1 trouxe estado, gates e validação (D2 a D4, D6, D7). O PR 2 traz o `guarda-gate` (D1, D5 e a parte de bloqueio de D8); a `fechar-versao` muda no PR 4.

## Cortes aceitos

| Cortado | No lugar |
|---|---|
| `injetar-classificacao.sh` | Classificação no `avancar` de `refinar`, no parecer e no merge |
| Reserva dinâmica no `guarda-escrita-papel` | Reserva estática do plano e gate `escopo-do-plano` |
| Gate de tag e release | Fica para o fluxo `versao` |

## Divergências do plano 4.1

- Registro de decisão obrigatório em cada etapa.
- Ordem entregar, revisar e integrar, porque a revisão olha o PR e a CI.
- Estado na raiz principal.
- JSON em vez de YAML (só stdlib).

## Escolhas restritivas da implementação

Onde o brief não fechava a regra, vale a opção mais restritiva:

- `gates.json` exige as seis chaves; `revisores_criticos` não pode ser vazio nem sair dos papéis da revisão; `integrar` não aceita extras. Extra de etapa que o fluxo atual não tem não roda nele.
- Diff do escopo e do parecer medido desde o merge-base entre `base_sha` e HEAD. Se a branch incorporar commits novos da base, eles entram no diff.
- `iniciar` recusa também a branch `dev`; `decidir` (conceder ou abandonar) só em `needs_decision`.
- `avancar` exige árvore limpa, os gates da etapa e, das anteriores, os de árvore e a `ci-rapida` no commit atual.
- Caminho sensível no diff força nível crítico e precisa estar literal no plano. `agents.md`, `claude.md`, `.claude/` e `.codex/` são sensíveis em qualquer pasta; os demais prefixos, a partir da raiz.
- Código 126, 127 ou término por sinal é erro, não reprovação. Check `skipping` não é `pass`.
- O registro de decisão guarda também `em` e `concedidas`.
- `guarda-gate`: lexer próprio em vez de `shlex`, para ver substituições de comando e tratar heredoc como dado; a ativação considera também os destinos de `cd`; PR a partir de `dev`, `main`, `master` ou HEAD destacado é negado, inclusive o de promoção; sem tarefa, `--base` é obrigatória; o merge exige também os gates de árvore; comando ilegível com push, `gh pr`, `.puck` ou nome de desligamento é negado.
- Depois da revisão do Neo no PR 2:
  - `ci-rapida`, merge e `concluir` exigem a base do PR igual à base congelada; o merge consulta o PR de novo (prazo de 4 s) e `gh pr edit --base/-B` é negado.
  - `gates.json` (da base) ganha `checks`: cada nome precisa existir como CheckRun com `SUCCESS`; qualquer outro item reprovado ou pendente também impede. Sem check, check exigido ausente ou head do PR atrasado é pendente, sem tentativa.
  - Citar o desligamento em `.claude/settings*.json`, `.codex/**` ou `.envrc` é negado também dentro do repositório, inclusive editar um desses arquivos que já cite o nome.
  - Falha fechada: glob, chaves ou `$'` fora de aspas em comando verificado; `git`/`gh` fora da primeira posição; `shell -c` com opção desconhecida; `gh api` de escrita; `remote.origin.push`, `remote.origin.mirror` ou `remote.pushDefault` definidos.
  - Glob que alcance `.puck` é negado; `tool_input.workdir` (Codex) conta; `2>&1` é aceito.
- Atrito aceito em repositório ativado: negados `rm *.log`, `which git`, `echo git`, `find . -name gh`, `bash -o pipefail -c ...`, `gh api -f` (inclusive consulta), `ls .*` e `git add .puck/gates.json`.
- **Configuração do usuário (decisão do dono, 27/11/2026):** em repositório ativado, o agente não escreve, apaga nem move `~/.claude/settings*.json`, `~/.codex/**` e `~/.agents/**`. A detecção em Bash é por lista de leitores: comando que cite esses caminhos só passa se for inteiramente leitura (`cat`, `grep`, `ls`, `find` sem ação e semelhantes) sem redirecionar para lá, ou execução de `~/.agents/scripts/*.py`. Ficam negados `git` sobre esses caminhos, mensagem `-m` que os cite e scripts em outras pastas de `~/.agents`. Variáveis além de `$HOME` e scripts intermediários não são vistos.
- **Rodada 2 do Neo:** em `git`/`gh`, argumento não literal (glob, chaves, `$'`, `$VAR`, substituição) é negado, salvo o valor entre aspas de `-m` em `commit`, `tag`, `merge` e `notes`; em outros programas, argumento, heredoc ou `<<<` com texto que cite `git`/`gh` é negado (`cat` e `tee` recebem texto como dado); shell lendo de pipe, `xargs`/`parallel`/`find` com `git`, `GIT_*=` antes de `git` e `git config alias.*` são negados; destinos de `cd`, `pushd`, `-C` e `--directory` contam para a configuração do usuário, e destino não resolvível seguido de alteração é negado; scripts de `~/.agents/skills/**` podem ser executados.
- Atrito novo: `grep "git push" docs`, `git add *.py`, `git -C "$d" log`, `echo "ver git log"`, `"$VENV/bin/python" x` e `cd "$d" && make`.
- Caminho do PR 5: criar `.puck/gates.json` (com `checks`) pela ferramenta de escrita e versioná-lo com `git add -A`.
- `apply_patch` não entra no matcher do Codex enquanto o payload real não for confirmado.

## Consequências e limites

- Cada gate exige commit antes; correção depois da revisão pede nova rodada (custo de tokens aceito).
- O nome de um check não prova a origem: outro workflow pode publicar o mesmo nome.
- A `ci-rapida` lê `statusCheckRollup` (o `gh` 2.46 não tem `pr checks --json`): só `SUCCESS` é aprovação, e uma execução antiga que falhou e continue na lista também reprova.
- Em sistema de arquivos sem permissões POSIX (por exemplo `/mnt/c` sem `metadata`), 0700 e 0600 não têm efeito.
- O estado não é assinado: quem escreve no disco pode alterá-lo. `--aprovado-por` é declaração, não prova. TTY falso passa pelo `decidir`.
- Sem migração de dados. Voltar é reinstalar a tag anterior; o estado em `.puck/estado/` pode ser apagado pelo dono.
