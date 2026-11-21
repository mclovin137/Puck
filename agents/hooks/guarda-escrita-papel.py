#!/usr/bin/env python3
"""PreToolUse (Claude Code): fronteira de escrita por papel de subagente, em modelo de allowlist.

Papel = campo `agent_type` do payload (documentado: presente quando o hook dispara dentro de um
subagente). Sem `agent_type` restrito (sessão principal, outros papéis) o hook não decide: permite.
Para papel restrito, TODA ferramenta fora da allowlist é negada (Monitor, PowerShell, mcp__*, Agent...):
  - leitura/consulta: Read, Grep, Glob, WebFetch, WebSearch, TodoWrite (o adaptador do papel
    define quais ele realmente tem); Skill é negada (skill em fork poderia delegar a papel livre);
  - Write/Edit/MultiEdit/NotebookEdit: só sob a fronteira do papel; TODOS os campos de caminho
    presentes (file_path, notebook_path, path, edits[*].file_path) são validados;
  - Bash: neo e spock livres; yoda só para consulta ao acervo (`python3 scripts/acervo.py
    buscar|ler|inicio ...`, sem metacaracteres de shell); demais papéis negados.
Caminho: realpath (symlink e `..`) contra a raiz do projeto; o diretório permitido não pode ser symlink.
LIMITES: (1) Bash de neo/spock pode escrever fora da fronteira (sem parsing de shell); vale por
instrução e revisão. (2) Fail-closed só cobre erro DENTRO do Python; timeout do hook, python3 ausente ou
erro de sintaxe deixam passar (exit diferente de 2 não bloqueia no Claude Code). (3) A raiz vem de
CLAUDE_PROJECT_DIR, senão do `cwd` do payload (que muda após `cd`). (4) Comparação de caminhos
diferencia caixa; em /mnt/c (NTFS) caixas diferentes apontam o mesmo arquivo.
(5) A checagem de segredo sob .contexto/ olha só o texto novo de cada chamada: edição fracionada pode
montar um segredo; github_pat_ e base64 não são detectados; `content` não-string passa. A barreira final
é o gitleaks no push (guarda-push-gitleaks.sh).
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
    # restritos para uma instalação antiga que ainda tenha os adaptadores. O instalador remove esses
    # adaptadores e falha se sobrar algum. A saída da lista aqui fica para quando o hook negar papel
    # desconhecido (hoje papel fora de FRONTEIRAS é ignorado, então remover abriria escrita livre).
    "atlas": (),
    "horus": (),
    "spock": (),
}
BASH_PERMITIDO = {"neo", "spock"}
# Yoda só consulta o acervo: comando único, subcomandos de leitura, sem metacaracteres de shell
# (encadeamento, pipe, redirecionamento, substituição, barra invertida, quebra de linha).
BASH_ACERVO = {"yoda"}
COMANDO_ACERVO = re.compile(r"python3 scripts/acervo\.py (?:buscar|ler|inicio)(?: [^;&|`$()<>\\\r\n\x00{}*?\[\]~\t]*)?")
FERRAMENTAS_ESCRITA = {"write", "edit", "multiedit", "notebookedit"}
FERRAMENTAS_LIVRES = {"read", "grep", "glob", "webfetch", "websearch", "todowrite"}
# Skill fica fora: skill com `context: fork` poderia delegar a um papel livre (parecer Neo, rodada 2).
CAMPOS_CAMINHO = ("file_path", "notebook_path", "path")
# Estado do Stop documental (agents/scripts/docflow.py): fora da fronteira de qualquer papel restrito.
ESTADO_DOCFLOW = ".docflow"
# Mesma checagem de segredo de agents/scripts/contexto-tarefa.py (SEGREDOS); paridade coberta por teste.
SEGREDOS = [
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----|-----BEGIN"),
]
CAMPOS_CONTEUDO = ("content", "new_string", "new_source")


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
    sob_contexto = False
    for alvo in caminhos_da_chamada(papel, entrada):
        if not isinstance(alvo, str) or not alvo.strip() or "\x00" in alvo:
            negar(papel, "caminho de escrita inválido")
        absoluto = alvo if os.path.isabs(alvo) else os.path.join(base, alvo)
        real = os.path.realpath(absoluto)  # resolve symlinks e ".."
        if not dentro(real, raiz) or real == raiz:
            negar(papel, "caminho fora da raiz do projeto")
        if not any(dentro(real, d) and real != d for d in permitidos):
            negar(papel, f"{os.path.relpath(real, raiz)} fora de {list(FRONTEIRAS[papel]) or 'nenhum diretório'}")
        partes = os.path.relpath(real, raiz).split(os.sep)
        if partes[0] == CONTEXTO[0]:
            if len(partes) > 1 and partes[1].lower() == ESTADO_DOCFLOW:
                negar(papel, ".contexto/.docflow é estado do hook documental e fica fora da fronteira")
            sob_contexto = True
    if sob_contexto:
        checar_segredo(papel, entrada)


def textos_de_conteudo(entrada):
    for campo in CAMPOS_CONTEUDO:
        if isinstance(entrada.get(campo), str):
            yield entrada[campo]
    edits = entrada.get("edits")
    if isinstance(edits, list):
        for item in edits:
            if isinstance(item, dict) and isinstance(item.get("new_string"), str):
                yield item["new_string"]


def checar_segredo(papel, entrada):
    for texto in textos_de_conteudo(entrada):
        if any(padrao.search(texto) for padrao in SEGREDOS):
            negar(papel, "o conteúdo parece conter segredo; remova antes de gravar no quadro")


def verificar_script_acervo(papel, dados):
    """O comando é relativo: exige cwd = raiz do projeto e scripts/acervo.py regular, sem symlink, com .acervo.json."""
    cwd = dados.get("cwd") if isinstance(dados.get("cwd"), str) else ""
    raiz_bruta = os.environ.get("CLAUDE_PROJECT_DIR") or cwd
    if not raiz_bruta or not os.path.isabs(raiz_bruta) or not os.path.isabs(cwd):
        negar(papel, "raiz do projeto ou cwd indeterminado para a consulta ao acervo")
    raiz = os.path.realpath(raiz_bruta)
    if os.path.realpath(cwd) != raiz:
        negar(papel, "consulta ao acervo só com o diretório atual na raiz do projeto")
    script = os.path.join(raiz, "scripts", "acervo.py")
    if os.path.islink(script) or os.path.realpath(script) != script or not os.path.isfile(script):
        negar(papel, "scripts/acervo.py ausente, não regular ou com symlink")
    if not os.path.isfile(os.path.join(raiz, ".acervo.json")):
        negar(papel, ".acervo.json ausente: projeto sem acervo")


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
        if papel in BASH_PERMITIDO:
            return
        if papel in BASH_ACERVO:
            entrada = dados.get("tool_input")
            comando = entrada.get("command") if isinstance(entrada, dict) else None
            if isinstance(comando, str) and COMANDO_ACERVO.fullmatch(comando.strip()):
                verificar_script_acervo(papel, dados)
                return
            negar(papel, "Bash só para `python3 scripts/acervo.py buscar|ler|inicio` sem metacaracteres de shell")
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
