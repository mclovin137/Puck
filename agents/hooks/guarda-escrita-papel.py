#!/usr/bin/env python3
"""PreToolUse (Claude Code): fronteira de escrita por papel de subagente, em modelo de allowlist.

Papel = campo `agent_type` do payload (documentado: presente quando o hook dispara dentro de um
subagente). Sem `agent_type` restrito (sessão principal, outros papéis) o hook não decide: permite.
Para papel restrito, TODA ferramenta fora da allowlist é negada (Monitor, PowerShell, mcp__*, Agent...):
  - leitura/consulta: Read, Grep, Glob, WebFetch, WebSearch, TodoWrite (o adaptador do papel
    define quais ele realmente tem); Skill é negada (skill em fork poderia delegar a papel livre);
  - Write/Edit/MultiEdit/NotebookEdit: só sob a fronteira do papel; TODOS os campos de caminho
    presentes (file_path, notebook_path, path, edits[*].file_path) são validados;
  - Bash: só neo e spock.
Caminho: realpath (symlink e `..`) contra a raiz do projeto; o diretório permitido não pode ser symlink.
LIMITES: (1) Bash de neo/spock pode escrever fora da fronteira (sem parsing de shell); vale por
instrução e revisão. (2) Fail-closed só cobre erro DENTRO do Python; timeout do hook, python3 ausente ou
erro de sintaxe deixam passar (exit diferente de 2 não bloqueia no Claude Code). (3) A raiz vem de
CLAUDE_PROJECT_DIR, senão do `cwd` do payload (que muda após `cd`). (4) Comparação de caminhos
diferencia caixa; em /mnt/c (NTFS) caixas diferentes apontam o mesmo arquivo.
Exit 2 bloqueia a chamada; a razão vai ao stderr.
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
    # Compatibilidade (v1.3.0): atlas e horus deixaram de existir como agentes; os nomes seguem
    # restritos para uma instalação antiga que ainda tenha os adaptadores. Remover na v1.4.0.
    "atlas": (),
    "horus": (),
    "spock": (),
}
BASH_PERMITIDO = {"neo", "spock"}
FERRAMENTAS_ESCRITA = {"write", "edit", "multiedit", "notebookedit"}
FERRAMENTAS_LIVRES = {"read", "grep", "glob", "webfetch", "websearch", "todowrite"}
# Skill fica fora: skill com `context: fork` poderia delegar a um papel livre (parecer Neo, rodada 2).
CAMPOS_CAMINHO = ("file_path", "notebook_path", "path")


def negar(papel, motivo):
    print(f"BLOQUEADO (guarda-escrita-papel): {papel}: {motivo}. Fora da allowlist/fronteira do papel; "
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


def caminhos_da_chamada(papel, entrada):
    caminhos = []
    for campo in CAMPOS_CAMINHO:
        if campo in entrada:
            caminhos.append(entrada[campo])
    if "edits" in entrada:
        edits = entrada["edits"]
        if not isinstance(edits, list):
            negar(papel, "campo edits inválido")
        for item in edits:
            if not isinstance(item, dict):
                negar(papel, "item de edits inválido")
            if "file_path" in item:
                caminhos.append(item["file_path"])
    if not caminhos:
        negar(papel, "caminho de escrita ausente")
    return caminhos


def verificar_escrita(papel, dados):
    entrada = dados.get("tool_input")
    if not isinstance(entrada, dict):
        negar(papel, "tool_input ausente")
    cwd = dados.get("cwd") if isinstance(dados.get("cwd"), str) else ""
    raiz_bruta = os.environ.get("CLAUDE_PROJECT_DIR") or cwd
    if not raiz_bruta or not os.path.isabs(raiz_bruta):
        negar(papel, "raiz do projeto indeterminada")
    raiz = os.path.realpath(raiz_bruta)
    base = cwd if os.path.isabs(cwd) else raiz
    permitidos = []
    for prefixo in FRONTEIRAS[papel]:
        nominal = os.path.normpath(os.path.join(raiz, prefixo))
        if os.path.realpath(nominal) == nominal:  # diretório permitido não pode ser symlink
            permitidos.append(nominal)
    for alvo in caminhos_da_chamada(papel, entrada):
        if not isinstance(alvo, str) or not alvo.strip() or "\x00" in alvo:
            negar(papel, "caminho de escrita inválido")
        absoluto = alvo if os.path.isabs(alvo) else os.path.join(base, alvo)
        real = os.path.realpath(absoluto)  # resolve symlinks e ".."
        if not dentro(real, raiz) or real == raiz:
            negar(papel, "caminho fora da raiz do projeto")
        if not any(dentro(real, d) and real != d for d in permitidos):
            negar(papel, f"{os.path.relpath(real, raiz)} fora de {list(FRONTEIRAS[papel]) or 'nenhum diretório'}")


def decidir(dados):
    papel = papel_do_payload(dados)
    if papel is None:
        return
    ferramenta = dados.get("tool_name")
    if not isinstance(ferramenta, str) or not ferramenta.strip():
        negar(papel, "tool_name ausente ou inválido")
    nome = ferramenta.strip().lower()
    if nome in FERRAMENTAS_LIVRES:
        return
    if nome in FERRAMENTAS_ESCRITA:
        verificar_escrita(papel, dados)
    elif nome == "bash":
        if papel not in BASH_PERMITIDO:
            negar(papel, "Bash não faz parte das ferramentas deste papel")
    else:
        negar(papel, f"ferramenta {ferramenta} fora da allowlist")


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
