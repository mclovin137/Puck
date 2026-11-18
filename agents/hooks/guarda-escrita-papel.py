#!/usr/bin/env python3
"""PreToolUse (Claude Code): fronteira de escrita por papel de subagente.

Papel = campo `agent_type` do payload (documentado pelo Claude Code: presente quando o hook dispara
dentro de um subagente). Sem `agent_type` (sessão principal, outros papéis) o hook não decide: permite.
Papéis restritos:
  Write/Edit/NotebookEdit: só dentro dos prefixos abaixo, relativos à raiz do projeto.
  Bash: negado, exceto para quem o adaptador lista com Bash (neo, spock).
LIMITE: Bash liberado a neo/spock pode escrever fora da fronteira (redirecionamento, tee, sed -i...).
O hook não faz parsing de shell; a restrição de Bash desses dois papéis vale por instrução e revisão.
Fail-closed: erro do hook ou payload ilegível com papel restrito identificável nega (exit 2); sem
papel restrito identificável, permite. Exit 2 bloqueia a chamada; a razão vai ao stderr.
"""
import json
import os
import re
import sys

CONTEXTO = (".contexto",)
FRONTEIRAS = {
    "yoda": ("docs/adr", "docs/arquitetura") + CONTEXTO,
    "neo": CONTEXTO,  # inclui .contexto/relatorios/ (convenção de relatório do Neo)
    "sherlock": ("docs/prd",) + CONTEXTO,
    "mcqueen": (),
    "atlas": (),
    "horus": (),
    "spock": (),
}
BASH_PERMITIDO = {"neo", "spock"}
FERRAMENTAS_ESCRITA = {"Write", "Edit", "NotebookEdit", "MultiEdit"}


def negar(papel, motivo):
    print(f"BLOQUEADO (guarda-escrita-papel): {papel}: {motivo}. Escrita fora da fronteira do papel; "
          "entregue a proposta ao Oráculo ou ao papel executor.", file=sys.stderr)
    sys.exit(2)


def papel_do_payload(dados):
    bruto = dados.get("agent_type")
    if not isinstance(bruto, str):
        return None
    nome = bruto.strip().lower().rsplit(":", 1)[-1]  # aceita prefixo de plugin "plugin:yoda"
    return nome if nome in FRONTEIRAS else None


def dentro(caminho, base):
    return caminho == base or caminho.startswith(base + os.sep)


def verificar_escrita(papel, dados):
    entrada = dados.get("tool_input")
    if not isinstance(entrada, dict):
        negar(papel, "tool_input ausente")
    alvo = entrada.get("file_path") or entrada.get("notebook_path")
    if not isinstance(alvo, str) or not alvo.strip() or "\x00" in alvo:
        negar(papel, "caminho de escrita ausente ou inválido")
    cwd = dados.get("cwd") if isinstance(dados.get("cwd"), str) else ""
    raiz_bruta = os.environ.get("CLAUDE_PROJECT_DIR") or cwd
    if not raiz_bruta or not os.path.isabs(raiz_bruta):
        negar(papel, "raiz do projeto indeterminada")
    raiz = os.path.realpath(raiz_bruta)
    base = cwd if os.path.isabs(cwd) else raiz
    absoluto = alvo if os.path.isabs(alvo) else os.path.join(base, alvo)
    real = os.path.realpath(absoluto)  # resolve symlinks e ".."
    if not dentro(real, raiz) or real == raiz:
        negar(papel, "caminho fora da raiz do projeto")
    for prefixo in FRONTEIRAS[papel]:
        permitido = os.path.realpath(os.path.join(raiz, prefixo))
        if dentro(permitido, raiz) and dentro(real, permitido) and real != permitido:
            return
    negar(papel, f"{os.path.relpath(real, raiz)} fora de {list(FRONTEIRAS[papel]) or 'nenhum diretório'}")


def decidir(dados):
    papel = papel_do_payload(dados)
    if papel is None:
        return
    ferramenta = dados.get("tool_name")
    if ferramenta in FERRAMENTAS_ESCRITA:
        verificar_escrita(papel, dados)
    elif ferramenta == "Bash" and papel not in BASH_PERMITIDO:
        negar(papel, "Bash não faz parte das ferramentas deste papel")


def main():
    bruto = ""
    try:
        bruto = sys.stdin.read()
        dados = json.loads(bruto)
        if not isinstance(dados, dict):
            raise ValueError("payload não é objeto")
        decidir(dados)
    except SystemExit:
        raise
    except Exception:
        # Fail-closed só quando um papel restrito é identificável no texto bruto.
        m = re.search(r'"agent_type"\s*:\s*"(?:[^"]*:)?(' + "|".join(FRONTEIRAS) + r')"', bruto, re.I)
        if m:
            negar(m.group(1).lower(), "falha ao avaliar a chamada (fail-closed)")
    sys.exit(0)


if __name__ == "__main__":
    main()
