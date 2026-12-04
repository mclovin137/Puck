#!/usr/bin/env bash
# Firewall de saída do sandbox da sessão orquestradora (RNF03).
# Política DROP em INPUT/OUTPUT/FORWARD (IPv4 e IPv6); libera loopback, conexões estabelecidas,
# DNS só para os resolvedores de /etc/resolv.conf e tcp 443 para os IPv4 dos domínios da allowlist
# fixa da imagem. Zera só a tabela filter e o ipset próprio; a tabela nat fica (DNS embutido do Docker).
# Falha fechada: as políticas DROP entram antes de ler a lista e resolver DNS; se o script parar no
# meio, a rede fica fechada (só loopback e DNS). Idempotente: pode rodar de novo para atualizar os IPs
# resolvidos. Termina com autoverificação.
set -euo pipefail

LISTA=/etc/sandbox/dominios-permitidos.txt
CONJUNTO=puck-permitidos
NOVO="${CONJUNTO}-novo"
RE_HOST='^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$'
RE_IPV4='^([0-9]{1,3}\.){3}[0-9]{1,3}$'

falhar() {
    echo "iniciar-firewall: $*" >&2
    exit 1
}

avisar() {
    echo "iniciar-firewall: AVISO: $*" >&2
}

[[ $EUID -eq 0 ]] || falhar "precisa rodar como root (sudo /usr/local/bin/iniciar-firewall.sh)"
[[ $# -eq 0 ]] || falhar "não aceita argumentos"

# 1. Fecha a saída IPv4 antes de qualquer leitura ou resolução (falha fechada).
iptables -P INPUT DROP
iptables -P FORWARD DROP
iptables -P OUTPUT DROP

# 2. Resolvedores DNS do contêiner.
resolvedores4=()
resolvedores6=()
while read -r chave valor _; do
    [[ $chave == nameserver && -n ${valor:-} ]] || continue
    if [[ $valor =~ $RE_IPV4 ]]; then
        resolvedores4+=("$valor")
    elif [[ $valor == *:* && $valor =~ ^[0-9a-fA-F:.]+$ ]]; then
        resolvedores6+=("$valor")
    fi
done < /etc/resolv.conf
[[ ${#resolvedores4[@]} -gt 0 || ${#resolvedores6[@]} -gt 0 ]] || falhar "nenhum resolvedor em /etc/resolv.conf"

# 3. IPv4 base: zera só a tabela filter; libera loopback, estabelecidas e DNS para os resolvedores.
iptables -F
iptables -X
iptables -A INPUT -i lo -j ACCEPT
iptables -A INPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
iptables -A OUTPUT -o lo -j ACCEPT
iptables -A OUTPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
for r in "${resolvedores4[@]}"; do
    iptables -A OUTPUT -d "$r" -p udp --dport 53 -j ACCEPT
    iptables -A OUTPUT -d "$r" -p tcp --dport 53 -j ACCEPT
done

# 4. IPv6: tudo bloqueado salvo loopback, estabelecidas e DNS. Falha só é tolerada sem IPv6 global.
# Cada comando tem "|| return 1": dentro do "if !" o set -e não vale.
aplicar_ipv6() {
    ip6tables -P INPUT DROP || return 1
    ip6tables -P FORWARD DROP || return 1
    ip6tables -P OUTPUT DROP || return 1
    ip6tables -F || return 1
    ip6tables -X || return 1
    ip6tables -A INPUT -i lo -j ACCEPT || return 1
    ip6tables -A INPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT || return 1
    ip6tables -A OUTPUT -o lo -j ACCEPT || return 1
    ip6tables -A OUTPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT || return 1
    local r
    for r in "${resolvedores6[@]}"; do
        ip6tables -A OUTPUT -d "$r" -p udp --dport 53 -j ACCEPT || return 1
        ip6tables -A OUTPUT -d "$r" -p tcp --dport 53 -j ACCEPT || return 1
    done
}
if ! aplicar_ipv6; then
    if [[ -n $(ip -6 addr show scope global 2>/dev/null) ]]; then
        falhar "ip6tables falhou e há endereço IPv6 global: saída IPv6 sem bloqueio"
    fi
    avisar "ip6tables indisponível; sem endereço IPv6 global, seguindo só com IPv4"
fi

# 5. Allowlist: descarta comentário e espaços; cada linha útil tem de ser hostname em minúsculas.
[[ -f $LISTA && ! -L $LISTA ]] || falhar "allowlist ausente ou link simbólico: $LISTA"
dominios=()
while IFS= read -r linha || [[ -n $linha ]]; do
    linha="${linha%%#*}"
    linha="${linha#"${linha%%[![:space:]]*}"}"
    linha="${linha%"${linha##*[![:space:]]}"}"
    [[ -z $linha ]] && continue
    [[ ${#linha} -le 253 && $linha =~ $RE_HOST ]] || falhar "linha inválida na allowlist: $linha"
    dominios+=("$linha")
done < "$LISTA"
[[ ${#dominios[@]} -gt 0 ]] || falhar "allowlist vazia"

# 6. Resolve os domínios (registros A); preenche um conjunto novo e troca.
ipset create "$CONJUNTO" hash:net -exist
ipset destroy "$NOVO" 2>/dev/null || true
ipset create "$NOVO" hash:net
for dominio in "${dominios[@]}"; do
    ips=$(dig +short +time=3 +tries=2 A "$dominio" 2>/dev/null || true)
    achou=0
    while IFS= read -r ip; do
        if [[ $ip =~ $RE_IPV4 ]]; then
            ipset add "$NOVO" "$ip" -exist
            achou=1
        fi
    done <<< "$ips"
    [[ $achou -eq 1 ]] || avisar "sem resolução IPv4 para $dominio (ignorado)"
done
ipset swap "$NOVO" "$CONJUNTO"
ipset destroy "$NOVO"

# 7. IPv4: tcp 443 só para os IPs da allowlist; o resto recebe REJECT.
iptables -A OUTPUT -p tcp --dport 443 -m set --match-set "$CONJUNTO" dst -j ACCEPT
iptables -A OUTPUT -j REJECT --reject-with icmp-admin-prohibited

# 8. Autoverificação: fora da lista bloqueado, GitHub liberado.
if curl --silent --output /dev/null --max-time 5 https://example.com; then
    falhar "autoverificação: https://example.com deveria estar bloqueado"
fi
if ! curl --silent --show-error --output /dev/null --max-time 10 https://api.github.com/zen; then
    falhar "autoverificação: https://api.github.com/zen deveria estar liberado"
fi
echo "iniciar-firewall: ok (${#dominios[@]} domínios na allowlist; example.com bloqueado; api.github.com liberado)"
