# Sandbox da sessão orquestradora

Devcontainer opcional para rodar a sessão orquestradora (Claude Code ou Codex) com saída de rede restrita a uma allowlist de IPs resolvidos a partir de domínios. Credenciais do host ficam fora do contêiner só nas condições da seção "Pré-requisitos no host". Faz parte do RNF03 do Puck; o isolamento completo das credenciais depende do sandbox da proxy, previsto para a v2.0.0.

## Arquivos

| Arquivo | Papel |
|---|---|
| `devcontainer.json` | Configuração do contêiner (JSON estrito, sem comentário). Usuário `dev`, `userEnvProbe` `none` (o cliente não roda os dotfiles de `dev` antes do firewall), só `NET_ADMIN` e `NET_RAW`, volumes nomeados para credenciais, `SSH_AUTH_SOCK`, `BROWSER`, `GIT_ASKPASS` e `VSCODE_GIT_IPC_HANDLE` vazios e, na partida, firewall seguido da conferência dos canais do host. |
| `Dockerfile` | Imagem `debian:bookworm-slim` fixada por digest, CLIs em versão exata (`build.args`), usuário `dev` (uid 1000) e sudo só para o script do firewall. |
| `iniciar-firewall.sh` | Firewall de saída: fecha IPv4 e IPv6 (`DROP`) antes de ler a lista; libera DNS só para os resolvedores do contêiner e tcp 443 só para os IPs dos domínios permitidos; zera o rastreio de conexões (`conntrack -F`). Termina com autoverificação. |
| `conferir-canais-host.sh` | Roda como `dev` depois do firewall, com `/bin/bash` e `/usr/bin/git` por caminho absoluto (o `PATH` de `dev` não escolhe o que roda), e sai 1 se `SSH_AUTH_SOCK`, `BROWSER`, `GIT_ASKPASS` ou `VSCODE_GIT_IPC_HANDLE` estiverem definidos ou se o git tiver `credential.helper`. |
| `dominios-permitidos.txt` | Allowlist, um hostname por linha. Fica na imagem em `/etc/sandbox/`; o script nunca lê a cópia do workspace. |
| `scripts/ci/verificar-sandbox.py` | Verificador estático (fora desta pasta): reprova configuração que quebre o isolamento. |

## Pré-requisitos no host

- Caminho suportado: o devcontainer CLI (`devcontainer up --workspace-folder .` e `devcontainer exec --workspace-folder . claude`). Ele não tem os canais da extensão do VS Code, e a conferência na partida reprova se algum canal do host aparecer mesmo assim.
- Com o VS Code (Dev Containers), defina nas configurações do host `"dev.containers.copyGitConfig": false`, `"dev.containers.gitCredentialHelperConfigLocation": "none"`, `"git.terminalAuthentication": false` e `"github.gitAuthentication": false`. Sem as duas primeiras a extensão copia o `~/.gitconfig` e instala um credential helper que consulta o host; sem as duas últimas a extensão Git define `GIT_ASKPASS` e `VSCODE_GIT_IPC_HANDLE` no terminal integrado, e o git do contêiner pede a credencial GitHub ao VS Code do host. O `remoteEnv` zera essas variáveis, mas o caminho VS Code não foi provado no cliente: a exclusão de credenciais só é garantida pelo devcontainer CLI.
- Mudanças em `.devcontainer/**` exigem revisão do dono antes do rebuild (CODEOWNERS ou gate). O agente edita o workspace: qualquer edição nessa pasta entra na imagem no próximo rebuild.

## Uso

1. Confira a configuração: `python3 -I scripts/ci/verificar-sandbox.py .devcontainer` (sai 0; 1 com achados; 2 em erro de leitura ou JSON inválido). Em CI, `--se-existir` aceita projeto sem `.devcontainer`.
2. Abra o projeto no contêiner (`devcontainer up --workspace-folder .` ou, com os pré-requisitos acima, "Dev Containers: Reopen in Container"). O `postStartCommand` roda `/usr/bin/sudo /usr/local/bin/iniciar-firewall.sh && /usr/local/bin/conferir-canais-host.sh` (sudo por caminho absoluto, sem depender do `PATH`), e a sessão só começa depois dele (`waitFor`).
3. Confira que o `postStartCommand` terminou sem erro. Se falhar, o contêiner continua utilizável e a rede pode estar aberta: se o próprio `sudo` ou o primeiro `iptables` falharem, nada fecha; se o `ip6tables` falhar sem IPv6 global, só o IPv4 fecha; depois do passo 1 do script, a rede fica fechada (só loopback e DNS). Uma falha da conferência deixa um canal do host presente. Em qualquer caso, não comece a sessão; corrija e reconstrua.
4. Faça login nas CLIs dentro do contêiner (`claude` e `codex`). As credenciais ficam nos volumes `puck-sandbox-claude-*` e `puck-sandbox-codex-*`, fora do workspace.
5. Se um domínio liberado parar de responder (IP de CDN mudou), rode de novo `sudo /usr/local/bin/iniciar-firewall.sh`.

Para mudar a allowlist ou as versões das CLIs, edite `dominios-permitidos.txt` ou `build.args` e reconstrua a imagem (ação do dono). Versões novas saem de `npm view @anthropic-ai/claude-code version` e `npm view @openai/codex version`, sempre em semver exato. Mudança em `iniciar-firewall.sh` ou `conferir-canais-host.sh` exige revisar o script e atualizar o SHA-256 fixado no verificador.

## Ensaio de partida e reinício

Use um projeto descartável vazio, sem credenciais. Aplique o template com `--com-sandbox` e confira a configuração com `python3 -I scripts/ci/verificar-sandbox.py .devcontainer`. A partir da raiz do consumidor:

1. Rode `devcontainer up --workspace-folder .` e guarde o `containerId` da resposta. Confira que o `postStartCommand` bloqueia `example.com` e permite `api.github.com` na autoverificação.
2. Com `docker exec --user dev`, coloque `touch /home/dev/.puck-ensaio-bashrc` na primeira linha de `/home/dev/.bashrc`. Execute `/bin/bash -ic true` como `dev`, confirme que o marcador foi criado e apague o marcador. A linha deve permanecer no `.bashrc`.
3. Rode `docker stop <containerId>` e novamente `devcontainer up --workspace-folder .`. Exija o mesmo `containerId` e outra execução bem-sucedida de `postStartCommand`. Use `docker exec --user dev <containerId> /usr/bin/test ! -e /home/dev/.puck-ensaio-bashrc` para conferir a ausência do marcador sem abrir um shell interativo.
4. Identifique com `docker inspect` os dois volumes nomeados do contêiner. Remova o contêiner de ensaio e apenas os volumes vazios criados para ele.

O controle positivo do passo 2 evita interpretar um marcador defeituoso como sucesso. A autoverificação do firewall cobre os dois destinos testados e a conferência de canais cobre o ambiente da partida.

## Garantias

- O contêiner roda como `dev`, não root. O sudo vale só para `/usr/local/bin/iniciar-firewall.sh`, sem argumentos (arquivo em `/etc/sudoers.d/`, modo 0440).
- O verificador trabalha por allowlist: `remoteUser` e `containerUser` são exatamente `dev` (`00`, `+0`, `000:0` e `dev:0` também dão root no Docker); `userEnvProbe` é exatamente `none`; as chaves de topo do `devcontainer.json` são as do template (mais `$schema` e `workspaceMount`), então `onCreateCommand`, `updateContentCommand`, `postCreateCommand`, `postAttachCommand`, `overrideCommand`, `privileged`, `capAdd`, `securityOpt`, `initializeCommand`, `image`, `features` e `customizations` reprovam; `containerEnv` e `remoteEnv` só aceitam as chaves do template; `runArgs` só aceita `--cap-add` com `NET_ADMIN`/`NET_RAW`; `mounts` só aceita volume com as chaves `type`, `source`/`src`, `target`/`dst`/`destination` e `readonly`/`ro`, sem aspas, com alvo `/home/dev/.claude` ou `/home/dev/.codex`, `source` exato por alvo (`puck-sandbox-claude-${devcontainerId}` e `puck-sandbox-codex-${devcontainerId}`, sem trocar um pelo outro) e sem `source` repetido; o alvo do `workspaceMount` fica sob `/workspaces/`, sem `..`; em qualquer string do JSON, `${...}` só aceita `devcontainerId`, `localWorkspaceFolder`, `localWorkspaceFolderBasename` e `containerWorkspaceFolder` (`${localEnv:`, `${env:` e `${containerEnv:` reprovam); `postStartCommand` e `waitFor` são os do template; `build.options`, `build.target` e `build.cacheFrom` reprovam; o Dockerfile só usa `FROM`, `ARG`, `ENV` (só `DEBIAN_FRONTEND`), `RUN`, `COPY`, `USER` e `WORKDIR`, então `HEALTHCHECK` (roda antes do firewall), `ENTRYPOINT`, `CMD`, `ONBUILD`, `VOLUME`, `SHELL`, `ADD` e `ENV PATH=...` reprovam; a última instrução `USER` do Dockerfile tem de ser `dev`; `sudoers` e `chown`/`chmod` sobre os scripts ou `/etc/sandbox` só nas linhas do template; os dois scripts têm SHA-256 fixado; `.devcontainer.json` na raiz ou `devcontainer.json` em subpasta reprovam.
- Também reprova socket do Docker e bind mounts além do workspace.
- O verificador do Dockerfile aceita CRLF, tabulações e comentários acentuados, e rejeita caracteres de controle e instruções com caracteres fora do ASCII. `COPY` exige destino literal absoluto. Para os scripts do sandbox, a allowlist e os diretórios que os contêm, só passam as linhas de cópia do template.
- O firewall fecha a saída (`DROP` em IPv4 e IPv6) antes de ler a lista e resolver DNS. Depois libera só tcp 443 para os IPs resolvidos da allowlist e DNS para os resolvedores de `/etc/resolv.conf`; o resto recebe REJECT. IPv6 fica todo bloqueado, salvo loopback e DNS. Se o `ip6tables` falhar e houver IPv6 global, o script sai com erro. Depois das regras, `conntrack -F` derruba o rastreio das conexões abertas antes do firewall (sem o módulo, só avisa).
- O script e a allowlist pertencem ao root dentro da imagem; o agente não consegue editar essas cópias.
- O `postStartCommand` sai com erro se `https://example.com` responder, se `https://api.github.com/zen` não responder ou se um canal do host (`SSH_AUTH_SOCK`, `BROWSER`, `GIT_ASKPASS`, `VSCODE_GIT_IPC_HANDLE`, credential helper) estiver presente. Essa falha não derruba o contêiner: o cliente só avisa, e quem abre a sessão precisa observar o aviso.

## Riscos residuais

- As credenciais das CLIs ficam em volumes do contêiner: o código alvo executado na mesma sessão consegue lê-las. O isolamento completo exige o sandbox da proxy (v2.0.0).
- A liberação é por IP, não por domínio: qualquer host servido pelo mesmo IP de CDN (Cloudflare do npm, Fastly do PyPI, GitHub) fica alcançável, inclusive serviços de terceiros hospedados ali. Os próprios domínios liberados (GitHub, npm, PyPI) são canais de exfiltração com uma conta do atacante (gist, push, publish). A mitigação é um proxy com allowlist por SNI/Host, prevista para a v2.0.0.
- O DNS liberado para o resolvedor permite exfiltração por consulta DNS.
- Os dotfiles de `dev` (`~/.bashrc`, `~/.profile`) ficam na camada do contêiner e persistem entre stop e start. A cada start, o namespace de rede volta sem as regras do iptables. Com `userEnvProbe` `none`, o cliente não roda esses arquivos antes do `postStartCommand`, e os scripts da partida usam bash e git por caminho absoluto. O [ensaio de reinício](#ensaio-de-partida-e-reinício) cobre o `.bashrc` no Dev Container CLI. Outro processo que abra um shell de login de `dev` antes do firewall ainda pode executar os dotfiles.
- IPs de CDN mudam: a liberação por IP resolvido na partida pode ficar desatualizada. Rode o script de novo.
- O agente pode rodar o script de novo com sudo; durante a recarga a rede fica fechada, não aberta. Ele não muda a cópia da allowlist na imagem, mas pode editar `.devcontainer/dominios-permitidos.txt` no workspace, e a edição entra no próximo rebuild: por isso a revisão do dono antes do rebuild.
- Com o VS Code, a extensão fala com o contêiner por `docker exec`, fora do firewall. As configurações do host e a conferência na partida fecham os canais conhecidos (agente SSH, abridor de URL, askpass do git, credential helper), mas a conferência roda no ambiente do `postStartCommand`, não no do terminal integrado, e o canal da extensão em si continua fora do alcance do iptables. Esse caminho não foi provado no cliente; o devcontainer CLI é o caminho suportado.
- O verificador confere texto e estrutura, não semântica: um Dockerfile ofuscado (glob, variável, outro mecanismo de privilégio, como grupo `sudo`) pode escapar das regras textuais. Não prova que o firewall está ativo; a prova é a autoverificação na partida. A eficácia do `conntrack -F` contra uma conexão já aberta não foi provada (depende do módulo e do `nf_conntrack_tcp_loose` do host).

## Fora do escopo

Passo na CI rápida do template, login automático das CLIs, sandbox da proxy, proxy SNI/Host e mitigação de exfiltração por DNS.
