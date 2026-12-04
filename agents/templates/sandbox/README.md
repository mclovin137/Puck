# Sandbox da sessão orquestradora

Devcontainer opcional para rodar a sessão orquestradora (Claude Code ou Codex) com saída de rede restrita a uma allowlist de IPs resolvidos a partir de domínios. Credenciais do host ficam fora do contêiner só nas condições da seção "Pré-requisitos no host". Faz parte do RNF03 do Puck; o isolamento completo das credenciais depende do sandbox da proxy, previsto para a v2.0.0.

## Arquivos

| Arquivo | Papel |
|---|---|
| `devcontainer.json` | Configuração do contêiner (JSON estrito, sem comentário). Usuário `dev`, só `NET_ADMIN` e `NET_RAW`, volumes nomeados para credenciais, `SSH_AUTH_SOCK` e `BROWSER` vazios e, na partida, firewall seguido da conferência dos canais do host. |
| `Dockerfile` | Imagem `debian:bookworm-slim` fixada por digest, CLIs em versão exata (`build.args`), usuário `dev` (uid 1000) e sudo só para o script do firewall. |
| `iniciar-firewall.sh` | Firewall de saída: fecha IPv4 e IPv6 (`DROP`) antes de ler a lista; libera DNS só para os resolvedores do contêiner e tcp 443 só para os IPs dos domínios permitidos. Termina com autoverificação. |
| `conferir-canais-host.sh` | Roda como `dev` depois do firewall e sai 1 se `SSH_AUTH_SOCK` ou `BROWSER` estiverem definidos ou se o git tiver `credential.helper`. |
| `dominios-permitidos.txt` | Allowlist, um hostname por linha. Fica na imagem em `/etc/sandbox/`; o script nunca lê a cópia do workspace. |
| `scripts/ci/verificar-sandbox.py` | Verificador estático (fora desta pasta): reprova configuração que quebre o isolamento. |

## Pré-requisitos no host

- Caminho principal: o devcontainer CLI (`devcontainer up --workspace-folder .` e `devcontainer exec --workspace-folder . claude`). Ele não tem o canal da extensão do VS Code, e a conferência na partida reprova se algum canal do host aparecer mesmo assim.
- Com o VS Code (Dev Containers), defina nas configurações do host `"dev.containers.copyGitConfig": false` e `"dev.containers.gitCredentialHelperConfigLocation": "none"`. Sem isso a extensão copia o `~/.gitconfig` e instala um credential helper que consulta o host; o `conferir-canais-host.sh` reprova a partida nesse caso.
- Mudanças em `.devcontainer/**` exigem revisão do dono antes do rebuild (CODEOWNERS ou gate). O agente edita o workspace: qualquer edição nessa pasta entra na imagem no próximo rebuild.

## Uso

1. Confira a configuração: `python3 -I scripts/ci/verificar-sandbox.py .devcontainer` (sai 0; 1 com achados; 2 em erro de leitura ou JSON inválido). Em CI, `--se-existir` aceita projeto sem `.devcontainer`.
2. Abra o projeto no contêiner (`devcontainer up --workspace-folder .` ou, com os pré-requisitos acima, "Dev Containers: Reopen in Container"). O `postStartCommand` roda `sudo /usr/local/bin/iniciar-firewall.sh && /usr/local/bin/conferir-canais-host.sh`, e a sessão só começa depois dele (`waitFor`).
3. Confira que o `postStartCommand` terminou sem erro. Se falhar, o contêiner continua utilizável com a rede fechada (só loopback e DNS) ou com um canal do host presente: não comece a sessão; corrija e reconstrua.
4. Faça login nas CLIs dentro do contêiner (`claude` e `codex`). As credenciais ficam nos volumes `puck-sandbox-claude-*` e `puck-sandbox-codex-*`, fora do workspace.
5. Se um domínio liberado parar de responder (IP de CDN mudou), rode de novo `sudo /usr/local/bin/iniciar-firewall.sh`.

Para mudar a allowlist ou as versões das CLIs, edite `dominios-permitidos.txt` ou `build.args` e reconstrua a imagem (ação do dono). Versões novas saem de `npm view @anthropic-ai/claude-code version` e `npm view @openai/codex version`, sempre em semver exato. Mudança em `iniciar-firewall.sh` ou `conferir-canais-host.sh` exige revisar o script e atualizar o SHA-256 fixado no verificador.

## Garantias

- O contêiner roda como `dev`, não root. O sudo vale só para `/usr/local/bin/iniciar-firewall.sh`, sem argumentos (arquivo em `/etc/sudoers.d/`, modo 0440).
- O verificador trabalha por allowlist: `runArgs` só aceita `--cap-add` com `NET_ADMIN`/`NET_RAW`; `mounts` só aceita volume com as chaves `type`, `source`/`src`, `target`/`dst`/`destination` e `readonly`/`ro`, sem aspas; `${localEnv:...}` reprova em qualquer valor; `build.options`, `build.target` e `build.cacheFrom` reprovam; a última instrução `USER` do Dockerfile tem de ser `dev`; `sudoers` e `chown`/`chmod` sobre os scripts ou `/etc/sandbox` só nas linhas do template; os dois scripts têm SHA-256 fixado; `.devcontainer.json` na raiz ou `devcontainer.json` em subpasta reprovam.
- Também reprova `--privileged`, socket do Docker, bind mounts além do workspace, `initializeCommand` e `features`.
- O firewall fecha a saída (`DROP` em IPv4 e IPv6) antes de ler a lista e resolver DNS. Depois libera só tcp 443 para os IPs resolvidos da allowlist e DNS para os resolvedores de `/etc/resolv.conf`; o resto recebe REJECT. IPv6 fica todo bloqueado, salvo loopback e DNS. Se o `ip6tables` falhar e houver IPv6 global, o script sai com erro.
- O script e a allowlist pertencem ao root dentro da imagem; o agente não consegue editar essas cópias.
- O `postStartCommand` sai com erro se `https://example.com` responder, se `https://api.github.com/zen` não responder ou se um canal do host (`SSH_AUTH_SOCK`, `BROWSER`, credential helper) estiver presente. Essa falha não derruba o contêiner: o cliente só avisa, e quem abre a sessão precisa observar o aviso.

## Riscos residuais

- As credenciais das CLIs ficam em volumes do contêiner: o código alvo executado na mesma sessão consegue lê-las. O isolamento completo exige o sandbox da proxy (v2.0.0).
- A liberação é por IP, não por domínio: qualquer host servido pelo mesmo IP de CDN (Cloudflare do npm, Fastly do PyPI, GitHub) fica alcançável, inclusive serviços de terceiros hospedados ali. Os próprios domínios liberados (GitHub, npm, PyPI) são canais de exfiltração com uma conta do atacante (gist, push, publish). A mitigação é um proxy com allowlist por SNI/Host, prevista para a v2.0.0.
- O DNS liberado para o resolvedor permite exfiltração por consulta DNS.
- IPs de CDN mudam: a liberação por IP resolvido na partida pode ficar desatualizada. Rode o script de novo.
- O agente pode rodar o script de novo com sudo; durante a recarga a rede fica fechada, não aberta. Ele não muda a cópia da allowlist na imagem, mas pode editar `.devcontainer/dominios-permitidos.txt` no workspace, e a edição entra no próximo rebuild: por isso a revisão do dono antes do rebuild.
- Com o VS Code, a extensão fala com o contêiner por `docker exec`, fora do firewall. As configurações do host e a conferência na partida fecham os canais conhecidos (agente SSH, abridor de URL, credential helper), mas o canal da extensão em si continua fora do alcance do iptables. O devcontainer CLI é o caminho principal por isso.
- O verificador confere texto e estrutura, não semântica: um Dockerfile ofuscado (glob, variável, outro mecanismo de privilégio, como grupo `sudo`) pode escapar das regras textuais. Não prova que o firewall está ativo; a prova é a autoverificação na partida.

## Fora do escopo

Passo na CI rápida do template, login automático das CLIs, sandbox da proxy, proxy SNI/Host e mitigação de exfiltração por DNS.
