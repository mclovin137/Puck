#!/usr/bin/env python3
"""PreToolUse (Claude Code): fronteira de escrita por papel de subagente, em modelo de allowlist.

Papel = campo `agent_type` do payload, presente dentro de subagente e em sessão aberta com `--agent`.
Três casos:
  - ausente ou null (sessão principal) e PAPEIS_LIVRES: o hook não decide, permite;
  - FRONTEIRAS (restritos): allowlist abaixo;
  - qualquer outro valor (inclusive string vazia, não string, Explore, Plan, general-purpose): papel
    desconhecido, somente leitura (FERRAMENTAS_LIVRES); todo o resto é negado, inclusive `mcp__*`.
Para papel restrito, TODA ferramenta fora da allowlist é negada (Monitor, PowerShell, Agent...):
  - leitura/consulta: Read, Grep, Glob, WebFetch, WebSearch, TodoWrite (o adaptador do papel
    define quais ele realmente tem); Skill é negada (skill em fork poderia delegar a papel livre);
  - Write/Edit/MultiEdit/NotebookEdit: só sob a fronteira do papel (diretórios em FRONTEIRAS e arquivos
    em ARQUIVOS_RAIZ, menos os VETADOS); TODOS os campos de caminho presentes (file_path, notebook_path, path,
    edits[*].file_path) são validados;
  - Bash: neo livre; os demais só os comandos de BASH_POR_PAPEL (consulta ao acervo por
    script relativo ou leitor instalado em modo isolado; spock também o coletor em modo relatório),
    em comando único, sem metacaracteres de shell;
  - ai-memory: só os nomes literais de MEMORIA_LEITURA, sem os argumentos que ampliam o alcance
    (ARGUMENTOS_AMPLOS) e com `reasoning` só ausente, null
    ou "minimal". Qualquer outro `mcp__*` é negado.
Caminho: realpath (symlink e `..`) contra a raiz do projeto; o diretório ou arquivo permitido não pode
ser symlink.
LIMITES: (1) Bash do neo pode escrever fora da fronteira (sem parsing de shell); vale por instrução e
revisão. (2) Fail-closed só cobre erro DENTRO do Python; timeout do hook, python3 ausente ou erro de
sintaxe deixam passar (exit diferente de 2 não bloqueia no Claude Code), o que vale para todo o Bash
confinado. (3) A raiz vem de CLAUDE_PROJECT_DIR, senão do `cwd` do payload (que muda após `cd`).
(4) Comparação de caminhos diferencia caixa; em /mnt/c (NTFS) caixas diferentes apontam o mesmo arquivo.
(5) A checagem de segredo sob .contexto/ olha só o texto novo de cada chamada: edição fracionada pode
montar um segredo; github_pat_ e base64 não são detectados; `content` não-string passa. A barreira final
é o gitleaks no push (guarda-push-gitleaks.sh). (6) O prefixo de plugin é descartado: um plugin com
agente chamado como papel livre herda a liberdade. (7) Com payload ilegível, nega se o texto bruto
trouxer `"agent_type": "<nome não livre>"`, mesmo que venha da sessão principal (falso positivo aceito);
`agent_type` vazio ou não string em payload ilegível passa. (8) `scripts/acervo.py` do projeto roda como
está: é código do repositório. (9) workspace/project nas consultas à memória não são restringidos.
Exit 2 bloqueia a chamada; a razão vai ao stderr.
"""
import json
import os
import re
import stat
import sys

CONTEXTO = (".contexto",)
FRONTEIRAS = {
    "yoda": ("docs/adr", "docs/arquitetura") + CONTEXTO,
    "neo": CONTEXTO,  # inclui .contexto/relatorios/ (convenção de relatório do Neo)
    "sherlock": ("docs/prd", "docs/cards") + CONTEXTO,
    "mcqueen": (),
    "tyrion": ("docs",) + CONTEXTO,
    "spock": (),
}
ARQUIVOS_RAIZ = {"tyrion": ("README.md", "CHANGELOG.md")}  # arquivos exatos da raiz, além dos diretórios
# Negados mesmo dentro da fronteira (comparação em minúsculas): definições de agente e regras do projeto.
VETADOS = {"tyrion": (("docs", "agentes"), ("docs", "rules.md"))}
PAPEIS_LIVRES = {"severino", "jarvis", "patrick-jane", "zima-blue", "mr-robot", "oraculo"}
# Lista única de papéis: fora dela é desconhecido. Paridade com clientes/claude/agents/ coberta por teste.
CONHECIDOS = PAPEIS_LIVRES | set(FRONTEIRAS)
# Nomes literais, comparados com o tool_name cru (sem lower/strip).
MEMORIA_LEITURA = frozenset(
    "mcp__ai-memory__memory_" + nome
    for nome in ("query", "recent", "read_page", "briefing", "explore", "status", "handoff_list")
)
ARGUMENTOS_AMPLOS = ("answer", "global", "scopes", "any_owner")  # LLM ou alcance além do projeto
# Encadeamento, pipe, redirecionamento, substituição, barra invertida, quebra de linha e expansões.
METACARACTERES = r";&|`$()<>\\\r\n\x00{}*?\[\]~\t"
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
# v1.13.0 fatia 2 (rascunho): Figma. Escrita com fileKey só em arquivo de docs/design/figma.json, para TODO
# chamador (inclusive a sessão principal). Leitura e criação de arquivo novo não dependem do vínculo.
FIGMA = re.compile(r"mcp__[A-Za-z0-9_-]*figma[A-Za-z0-9_-]*__([a-z_]+)\Z", re.IGNORECASE)
FIGMA_LEITURA = frozenset({"get_design_context", "get_screenshot", "get_metadata", "get_figjam", "get_variable_defs",
                           "get_code_connect_map", "get_code_connect_suggestions", "get_context_for_code_connect",
                           "search_design_system", "get_libraries", "get_comments", "whoami"})
FIGMA_SEM_ARQUIVO = frozenset({"create_new_file", "generate_diagram"})
FIGMA_POR_PAPEL = {"tyrion": FIGMA_LEITURA | {"generate_diagram"}}  # decisão do dono de 12/12/2026
VINCULO_FIGMA = ("docs", "design", "figma.json")
LIMITE_VINCULO = 256 * 1024


def negar(papel, motivo):
    print(f"BLOQUEADO (guarda-escrita-papel): {papel}: {motivo}. Fora da allowlist/fronteira do papel; "
          "entregue a proposta ao Oráculo ou ao papel executor.", file=sys.stderr)
    sys.exit(2)


def normalizar(bruto):
    return bruto.strip().lower().rsplit(":", 1)[-1]  # aceita prefixo de plugin "plugin:yoda"


def papel_do_payload(dados):
    """None = sessão principal. Valor vazio ou não string vira "" (papel desconhecido)."""
    bruto = dados.get("agent_type")
    if bruto is None:
        return None
    return normalizar(bruto) if isinstance(bruto, str) else ""


def rotulo(papel):
    """Nome seguro para a mensagem: uma palavra, sem controle nem texto livre."""
    return re.sub(r"[^A-Za-z0-9_.-]", "_", papel)[:64] or "(sem-nome)"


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
    arquivos = []
    for nome in ARQUIVOS_RAIZ.get(papel, ()):
        nominal = os.path.join(raiz, nome)
        if os.path.realpath(nominal) == nominal:
            arquivos.append(nominal)
    sob_contexto = False
    for alvo in caminhos_da_chamada(papel, entrada):
        if not isinstance(alvo, str) or not alvo.strip() or "\x00" in alvo:
            negar(papel, "caminho de escrita inválido")
        absoluto = alvo if os.path.isabs(alvo) else os.path.join(base, alvo)
        real = os.path.realpath(absoluto)  # resolve symlinks e ".."
        if not dentro(real, raiz) or real == raiz:
            negar(papel, "caminho fora da raiz do projeto")
        if real not in arquivos and not any(dentro(real, d) and real != d for d in permitidos):
            fronteira = list(FRONTEIRAS[papel] + ARQUIVOS_RAIZ.get(papel, ()))
            negar(papel, f"{os.path.relpath(real, raiz)} fora de {fronteira or 'nenhum diretório'}")
        for caminho in (os.path.normpath(absoluto), real):  # nome pedido e destino real
            minusculas = tuple(os.path.relpath(caminho, raiz).lower().split(os.sep))
            if any(minusculas[:len(v)] == v for v in VETADOS.get(papel, ())):
                negar(papel, "docs/agentes/ e docs/rules.md ficam fora da fronteira do papel")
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


def raiz_acervo(papel, dados):
    cwd = dados.get("cwd") if isinstance(dados.get("cwd"), str) else ""
    raiz_bruta = os.environ.get("CLAUDE_PROJECT_DIR") or cwd
    if not raiz_bruta or not os.path.isabs(raiz_bruta) or not os.path.isabs(cwd):
        negar(papel, "raiz do projeto ou cwd indeterminado para a consulta ao acervo")
    raiz = os.path.realpath(raiz_bruta)
    if os.path.realpath(cwd) != raiz:
        negar(papel, "consulta ao acervo só com o diretório atual na raiz do projeto")
    return raiz


def verificar_script_acervo(papel, dados):
    raiz = raiz_acervo(papel, dados)
    script = os.path.join(raiz, "scripts", "acervo.py")
    if os.path.islink(script) or os.path.realpath(script) != script or not os.path.isfile(script):
        negar(papel, "scripts/acervo.py ausente, não regular ou com symlink")
    if not os.path.isfile(os.path.join(raiz, ".acervo.json")):
        negar(papel, ".acervo.json ausente: projeto sem acervo")


def verificar_script_instalado(papel, relativo):
    if not os.path.isabs(HOME) or re.search("[ '\"#" + METACARACTERES + "]", HOME):
        negar(papel, "HOME indeterminado ou com caractere de shell")
    script = os.path.join(HOME, *relativo)
    if os.path.realpath(script) != os.path.join(os.path.realpath(HOME), *relativo) or not os.path.isfile(script):
        negar(papel, f"{relativo[-1]} instalado ausente, não regular ou com symlink")


def verificar_script_monitor(papel, dados):
    verificar_script_instalado(papel, MONITOR)


def verificar_acervo_global(papel, dados):
    raiz_acervo(papel, dados)
    verificar_script_instalado(papel, ACERVO_INSTALADO)


def regra_acervo(*subcomandos):
    padrao = rf"python3 scripts/acervo\.py (?:{'|'.join(subcomandos)})(?: [^{METACARACTERES}]*)?"
    operacoes = {
        "verificar": "verificar",
        "buscar": rf"buscar {TERMO_ACERVO}(?: --limite [0-9]{{1,2}})?",
        "ler": rf"ler {TERMO_ACERVO}(?: --sumario| --secao {TERMO_ACERVO})?",
    }
    globais = "|".join(operacoes[sub] for sub in subcomandos if sub in operacoes)
    global_instalado = rf"python3 -I {re.escape(CAMINHO_ACERVO_GLOBAL)} --global (?:{globais})"
    return [(re.compile(padrao), verificar_script_acervo),
            (re.compile(global_instalado), verificar_acervo_global)]


HOME = os.path.expanduser("~")
MONITOR = (".agents", "scripts", "monitor-tokens.py")
ACERVO_INSTALADO = (".agents", "templates", "acervo", "acervo.py")
CAMINHO_ACERVO_GLOBAL = os.path.join(HOME, *ACERVO_INSTALADO)
TERMO_ACERVO = rf"""(?:[^ "'#{METACARACTERES}-][^ "'#{METACARACTERES}]*|"[^"{METACARACTERES}]+"|'[^'{METACARACTERES}]+')"""
REGRA_MONITOR = (
    re.compile(rf"python3 {re.escape(os.path.join(HOME, *MONITOR))} --somente-relatorio"
               r"(?: --json)?(?: --dias (?:[1-9]|[1-8][0-9]|90))?"),
    verificar_script_monitor,
)
ACERVO_COMPLETO = regra_acervo("verificar", "buscar", "ler", "inicio")
BASH_LIVRE = {"neo"}
# {papel: [(regex, verificador)]}: vale o primeiro fullmatch e só o verificador dele.
BASH_POR_PAPEL = {
    "yoda": regra_acervo("buscar", "ler", "inicio"),
    "tyrion": regra_acervo("verificar", "ler", "buscar"),
    "sherlock": ACERVO_COMPLETO,
    "mcqueen": ACERVO_COMPLETO,
    "spock": [*ACERVO_COMPLETO, REGRA_MONITOR],
}
AJUDA_BASH = {
    "yoda": "`python3 scripts/acervo.py buscar|ler|inicio`",
    "tyrion": "`python3 scripts/acervo.py verificar|ler|buscar`",
    "sherlock": "`python3 scripts/acervo.py verificar|buscar|ler|inicio`",
    "mcqueen": "`python3 scripts/acervo.py verificar|buscar|ler|inicio`",
    "spock": "`python3 scripts/acervo.py verificar|buscar|ler|inicio` ou "
             f"`python3 {os.path.join(HOME, *MONITOR)} --somente-relatorio [--json] [--dias 1..90]`",
}


def verificar_bash(papel, dados):
    if papel in BASH_LIVRE:
        return
    entrada = dados.get("tool_input")
    comando = entrada.get("command") if isinstance(entrada, dict) else None
    if isinstance(comando, str):
        for padrao, verificador in BASH_POR_PAPEL.get(papel, ()):
            if padrao.fullmatch(comando.strip()):
                verificador(papel, dados)
                return
    ajuda = AJUDA_BASH.get(papel, "nenhum comando")
    if papel in BASH_POR_PAPEL:
        ajuda += f" ou Python isolado no leitor instalado ({CAMINHO_ACERVO_GLOBAL} --global)"
    negar(papel, f"Bash só para {ajuda} sem metacaracteres de shell")


def verificar_memoria(papel, dados):
    entrada = dados.get("tool_input")
    if not isinstance(entrada, dict):
        negar(papel, "tool_input ausente na consulta à memória")
    for campo in ARGUMENTOS_AMPLOS:
        valor = entrada.get(campo)
        if not (valor is None or valor is False or valor == []):
            negar(papel, f"argumento {campo} da memória não é permitido a papel restrito")
    if entrada.get("reasoning") not in (None, "minimal"):
        negar(papel, "argumento reasoning da memória só ausente ou minimal para papel restrito")


def chaves_figma_registradas(dados):
    """file_key de docs/design/figma.json, lido sem seguir symlink; None se ausente ou inválido."""
    cwd = dados.get("cwd") if isinstance(dados.get("cwd"), str) else ""
    raiz_bruta = os.environ.get("CLAUDE_PROJECT_DIR") or cwd
    if not raiz_bruta or not os.path.isabs(raiz_bruta):
        return None
    caminho = os.path.realpath(raiz_bruta)
    try:
        fd = os.open(caminho, os.O_RDONLY | os.O_DIRECTORY)
        for parte in VINCULO_FIGMA:
            proximo = os.open(parte, (os.O_RDONLY if parte.endswith(".json") else os.O_RDONLY | os.O_DIRECTORY)
                              | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = proximo
        with os.fdopen(fd, "rb") as arquivo:
            if not stat.S_ISREG(os.fstat(arquivo.fileno()).st_mode):
                return None
            bruto = arquivo.read(LIMITE_VINCULO + 1)
        dados_vinculo = json.loads(bruto.decode("utf-8")) if len(bruto) <= LIMITE_VINCULO else None
    except (OSError, ValueError, UnicodeError, RecursionError):
        return None
    if not isinstance(dados_vinculo, dict) or dados_vinculo.get("versao") != 1 \
            or not isinstance(dados_vinculo.get("itens"), list):
        return None
    return {i["file_key"] for i in dados_vinculo["itens"] if isinstance(i, dict) and isinstance(i.get("file_key"), str)}


def verificar_figma(papel, dados, operacao):
    """Escrita com fileKey: só arquivo registrado. Devolve sem decidir o resto (fronteira do papel)."""
    if operacao in FIGMA_LEITURA or operacao in FIGMA_SEM_ARQUIVO:
        return
    entrada = dados.get("tool_input") if isinstance(dados.get("tool_input"), dict) else {}
    chave = entrada.get("fileKey", entrada.get("file_key"))
    if chave is None:
        return
    registradas = chaves_figma_registradas(dados)
    if registradas is None:
        negar(papel or "sessao-principal", "escrita no Figma sem docs/design/figma.json válido")
    if not isinstance(chave, str) or chave not in registradas:
        negar(papel or "sessao-principal", "fileKey fora de docs/design/figma.json")


def decidir(dados):
    papel = papel_do_payload(dados)
    ferramenta_bruta = dados.get("tool_name")
    figma = FIGMA.match(ferramenta_bruta) if isinstance(ferramenta_bruta, str) else None
    if figma:
        verificar_figma(rotulo(papel) if papel is not None else None, dados, figma[1].lower())
        if papel in FIGMA_POR_PAPEL:
            if figma[1].lower() in FIGMA_POR_PAPEL[papel]:
                return
            negar(papel, f"ferramenta {ferramenta_bruta} fora da allowlist")
    if papel is None or papel in PAPEIS_LIVRES:
        return
    ferramenta = dados.get("tool_name")
    valida = isinstance(ferramenta, str) and bool(ferramenta.strip())
    nome = ferramenta.strip().lower() if valida else ""
    if papel not in CONHECIDOS:
        if nome in FERRAMENTAS_LIVRES:
            return
        negar(rotulo(papel), "papel desconhecido; adicione-o a CONHECIDOS (até lá, somente leitura)")
    if not valida:
        negar(papel, "tool_name ausente ou inválido")
    if nome in FERRAMENTAS_LIVRES:
        return
    if ferramenta in MEMORIA_LEITURA:
        verificar_memoria(papel, dados)
    elif nome in FERRAMENTAS_ESCRITA:
        verificar_escrita(papel, dados)
    elif nome == "bash":
        verificar_bash(papel, dados)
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
        # Fail-closed quando o texto bruto identifica um papel que não é livre.
        for nome in map(normalizar, re.findall(r'"agent_type"\s*:\s*"([^"]+)"', bruto)):
            if nome not in PAPEIS_LIVRES:
                negar(rotulo(nome), "falha ao avaliar a chamada (fail-closed)")
    sys.exit(0)


if __name__ == "__main__":
    main()
