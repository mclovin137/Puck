# Sandbox da sessão orquestradora

Devcontainer opcional para rodar a sessão orquestradora (Claude Code ou Codex) com saída de rede restrita a uma allowlist e sem credenciais do host. Faz parte do RNF03 do Puck; o isolamento completo das credenciais depende do sandbox da proxy, previsto para a v2.0.0.

## Arquivos

| Arquivo | Papel |
|---|---|
| `devcontainer.json` | Configuração do contêiner (JSON estrito, sem comentário). Usuário `dev`, só `NET_ADMIN` e `NET_RAW`, volumes nomeados para credenciais e firewall na partida. |
| `Dockerfile` | Imagem `debian:bookworm-slim` fixada por digest, CLIs em versão exata (`build.args`), usuário `dev` (uid 1000) e sudo só para o script do firewall. |
| `iniciar-firewall.sh` | Firewall de saída: política `DROP` em IPv4 e IPv6, DNS só para os resolvedores do contêiner e tcp 443 só para os IPs dos domínios permitidos. Termina com autoverificação. |
| `dominios-permitidos.txt` | Allowlist, um hostname por linha. Fica na imagem em `/etc/sandbox/`; o script nunca lê a cópia do workspace. |
| `scripts/ci/verificar-sandbox.py` | Verificador estático (fora desta pasta): reprova configuração que quebre o isolamento. |

## Uso

1. Confira a configuração: `python3 -I scripts/ci/verificar-sandbox.py .devcontainer` (sai 0; 1 com achados; 2 em erro de leitura ou JSON inválido). Em CI, `--se-existir` aceita projeto sem `.devcontainer`.
2. Abra o projeto no contêiner (VS Code: "Dev Containers: Reopen in Container", ou `devcontainer up --workspace-folder .`). O `postStartCommand` roda `sudo /usr/local/bin/iniciar-firewall.sh` e a sessão só começa depois dele (`waitFor`).
3. Faça login nas CLIs dentro do contêiner (`claude` e `codex`). As credenciais ficam nos volumes `puck-sandbox-claude-*` e `puck-sandbox-codex-*`, fora do workspace.
4. Se um domínio liberado parar de responder (IP de CDN mudou), rode de novo `sudo /usr/local/bin/iniciar-firewall.sh`.

Para mudar a allowlist ou as versões das CLIs, edite `dominios-permitidos.txt` ou `build.args` e reconstrua a imagem (ação do dono). Versões novas saem de `npm view @anthropic-ai/claude-code version` e `npm view @openai/codex version`, sempre em semver exato.

## Garantias

- O contêiner roda como `dev`, não root. O sudo vale só para `/usr/local/bin/iniciar-firewall.sh`, sem argumentos (arquivo em `/etc/sudoers.d/`, modo 0440).
- Sem `--privileged`, rede, pid, ipc ou userns do host, socket do Docker, dispositivos, bind mounts além do workspace, `initializeCommand`, `features` ou `${localEnv:...}`. O verificador reprova cada um desses.
- Saída IPv4 só para tcp 443 nos IPs resolvidos da allowlist e DNS para os resolvedores de `/etc/resolv.conf`; o resto recebe REJECT. IPv6 fica todo bloqueado, salvo loopback e DNS. Se o `ip6tables` falhar e houver IPv6 global, o script sai com erro.
- O script e a allowlist pertencem ao root dentro da imagem; o agente não consegue editá-los.
- A partida falha se `https://example.com` responder ou se `https://api.github.com/zen` não responder.

## Riscos residuais

- As credenciais das CLIs ficam em volumes do contêiner: o código alvo executado na mesma sessão consegue lê-las. O isolamento completo exige o sandbox da proxy (v2.0.0).
- O DNS liberado para o resolvedor permite exfiltração por consulta DNS.
- IPs de CDN mudam: a liberação por IP resolvido na partida pode ficar desatualizada. Rode o script de novo.
- O agente pode rodar o script de novo com sudo (janela curta durante a recarga das regras), mas não pode mudar a lista.
- O verificador confere texto e estrutura, não semântica: confirma que o script contém `iptables -P OUTPUT DROP` e `ip6tables -P OUTPUT DROP`, mas não prova que o firewall está ativo. A prova é a autoverificação do script na partida.

## Fora do escopo

Passo na CI rápida do template, login automático das CLIs, sandbox da proxy e mitigação de exfiltração por DNS.
