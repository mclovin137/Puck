#!/usr/bin/env bash
# Confere, como dev e depois do firewall, que canais do host não entraram no contêiner (RNF03).
# O cliente do devcontainer (VS Code) pode repassar o agente SSH, o abridor de URL e um credential
# helper do git que consulta o host; esses canais passam por fora do firewall. Sai 1 se algum existir.
set -euo pipefail

falhas=0
falha() {
    echo "conferir-canais-host: $*" >&2
    falhas=1
}

[[ -z ${SSH_AUTH_SOCK:-} ]] || falha "SSH_AUTH_SOCK definido (agente SSH do host repassado)"
[[ -z ${BROWSER:-} ]] || falha "BROWSER definido (abridor de URL do host repassado)"
if helpers=$(git config --get-regexp '^credential\..*helper$' 2>/dev/null) && [[ -n $helpers ]]; then
    falha "credential helper do git configurado: ${helpers//$'\n'/; }"
fi

if [[ $falhas -ne 0 ]]; then
    echo "conferir-canais-host: no host, use dev.containers.copyGitConfig=false e" \
        "dev.containers.gitCredentialHelperConfigLocation=none, ou o devcontainer CLI" >&2
    exit 1
fi
echo "conferir-canais-host: ok (sem SSH_AUTH_SOCK, BROWSER ou credential helper)"
