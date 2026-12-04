# Sandbox da sessão orquestradora (Claude Code/Codex) com saída restrita por allowlist.
# Imagem base fixada por digest; CLIs em versão exata vinda de build.args do devcontainer.json.
FROM debian:bookworm-slim@sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e

ARG CLAUDE_CODE_VERSION
ARG CODEX_VERSION
ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates conntrack curl git iptables ipset dnsutils iproute2 jq python3 sudo nodejs npm \
    && rm -rf /var/lib/apt/lists/*

RUN test -n "$CLAUDE_CODE_VERSION" \
    && test -n "$CODEX_VERSION" \
    && npm install -g --no-fund --no-audit \
        "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}" "@openai/codex@${CODEX_VERSION}" \
    && npm cache clean --force

# Usuário sem privilégio; pastas de credenciais criadas com dono dev para os volumes nomeados herdarem.
RUN groupadd --gid 1000 dev \
    && useradd --uid 1000 --gid 1000 --create-home --shell /bin/bash dev \
    && mkdir -p /home/dev/.claude /home/dev/.codex \
    && chown dev:dev /home/dev/.claude /home/dev/.codex

# Scripts e allowlist pertencem ao root: o agente não os altera; sudo só para o firewall, sem argumentos.
# As linhas de chown, chmod e sudoers abaixo são conferidas literalmente pelo verificar-sandbox.py.
COPY iniciar-firewall.sh /usr/local/bin/iniciar-firewall.sh
COPY conferir-canais-host.sh /usr/local/bin/conferir-canais-host.sh
COPY dominios-permitidos.txt /etc/sandbox/dominios-permitidos.txt
RUN chown root:root /usr/local/bin/iniciar-firewall.sh /usr/local/bin/conferir-canais-host.sh /etc/sandbox/dominios-permitidos.txt \
    && chmod 0755 /usr/local/bin/iniciar-firewall.sh /usr/local/bin/conferir-canais-host.sh \
    && chmod 0644 /etc/sandbox/dominios-permitidos.txt \
    && printf 'dev ALL=(root) NOPASSWD: /usr/local/bin/iniciar-firewall.sh ""\n' > /etc/sudoers.d/puck-firewall \
    && chmod 0440 /etc/sudoers.d/puck-firewall \
    && visudo -cf /etc/sudoers.d/puck-firewall

USER dev
WORKDIR /home/dev
