#!/usr/bin/env python3
"""Relata registros estáticos dos adaptadores; não executa nem aprova controles."""
import argparse
import hashlib
import html
import json
import os
import re
import shlex
import stat
import sys
import tomllib
import unicodedata
from itertools import islice
from pathlib import Path

LIMITE = 256 * 1024
INICIO = "<!-- paridade:inicio -->"
FIM = "<!-- paridade:fim -->"
NOME = re.compile(r"[a-z][a-z0-9_-]{0,63}\Z")
MATCHERS_PUBLICOS = {"", "^Bash$", "Agent|Task", "Bash|Monitor|PowerShell",
                     "Bash|Monitor|PowerShell|Write|Edit|MultiEdit|NotebookEdit"}
# Identificador, título, evento, programa no catálogo instalado.
CAPACIDADES = (
    ("composicao", "composição", "SessionStart", "hooks/expor-composicao.py"),
    ("guarda-gate", "guarda do fluxo", "PreToolUse", "hooks/guarda-gate.py"),
    ("segredos-push", "segredos no push", "PreToolUse", "hooks/guarda-push-gitleaks.sh"),
    ("pentest", "acionamento de pentest", "PreToolUse", "hooks/guarda-acionamento-pentest.sh"),
    ("ficha-delegacao", "ficha de delegação", "PreToolUse", "hooks/guarda-ficha-delegacao.py"),
    ("escrita-por-papel", "escrita por papel", "PreToolUse", "hooks/guarda-escrita-papel.py"),
    ("alerta-sessao", "alerta de sessão legado", "UserPromptSubmit", "scripts/alerta-sessao-longa.py"),
    ("orcamento-aviso", "orçamento no pedido", "UserPromptSubmit", "hooks/guarda-orcamento-sessao.py"),
    ("orcamento-ferramentas", "orçamento nas ferramentas", "PreToolUse", "hooks/guarda-orcamento-sessao.py"),
    ("orcamento-parada", "handoff por orçamento", "Stop", "hooks/guarda-orcamento-sessao.py"),
    ("documentacao", "documentação", "Stop", "scripts/documentar-projeto.py"),
    ("coleta", "coleta", "SessionEnd", "hooks/sincronizar-config.sh"),
    ("memoria-subagent-start", "memória ao iniciar subagente", "SubagentStart", "subagent-start"),
    ("memoria-subagent-stop", "memória ao encerrar subagente", "SubagentStop", "subagent-stop"),
    ("autoria-parecer", "autoria do parecer", "SubagentStop", "hooks/registrar-autoria-parecer.py"),
)

# INC-05: Gemini CLI entra como cliente acompanhado, opcional. Eventos equivalentes conforme a
# documentação de hooks do gemini-cli; None = o Gemini não tem evento correspondente.
EVENTOS_GEMINI = {"SessionStart": "SessionStart", "PreToolUse": "BeforeTool", "UserPromptSubmit": "BeforeAgent",
                  "Stop": "AfterAgent", "SessionEnd": "SessionEnd", "SubagentStart": None, "SubagentStop": None}
TITULOS = {"claude": "Claude", "codex": "Codex", "gemini": "Gemini"}


class EntradaInvalida(ValueError):
    pass


class Argumentos(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "erro: argumentos inválidos.\n")


def exigir(condicao):
    if not condicao:
        raise EntradaInvalida()


def caminho_regular(raiz, relativo, pasta=False):
    caminho = raiz
    for parte in Path(relativo).parts:
        exigir(parte not in ("..", "/"))
        caminho = caminho / parte
        exigir(not caminho.is_symlink())
    modo = caminho.stat().st_mode
    exigir(stat.S_ISDIR(modo) if pasta else stat.S_ISREG(modo))
    return caminho


def ler(raiz, relativo):
    caminho = caminho_regular(raiz, relativo)
    with caminho.open("rb") as arquivo:
        bruto = arquivo.read(LIMITE + 1)
    exigir(len(bruto) <= LIMITE)
    return bruto.decode("utf-8")


def nome_seguro(nome):
    exigir(isinstance(nome, str) and NOME.fullmatch(nome))
    return nome.replace("_", "-")


def texto_seguro(texto, limite):
    exigir(isinstance(texto, str) and len(texto) <= limite)
    exigir(all(c.isprintable() and unicodedata.category(c) != "Cf" for c in texto))
    return texto


def adaptadores(raiz, cliente, extensao, opcional=False):
    relativo = f"clientes/{cliente}/agents"
    if opcional and not os.path.lexists(raiz / relativo):
        return {"papeis": [], "adaptadores": 0, "evidencias": []}
    pasta = caminho_regular(raiz, relativo, pasta=True)
    arquivos = sorted(islice(pasta.iterdir(), 129))
    exigir(len(arquivos) <= 128)
    papeis, fontes = {}, []
    for arquivo in arquivos:
        if arquivo.suffix != extensao:
            continue
        nome_seguro(arquivo.stem)
        fonte = f"{relativo}/{arquivo.name}"
        texto = ler(raiz, fonte)
        if cliente in ("claude", "gemini"):
            partes = texto.split("---", 2)
            exigir(len(partes) == 3 and partes[0] == "")
            nomes = re.findall(r"^name: ([^\n]+)$", partes[1], re.M)
            exigir(len(nomes) == 1)
            papel = nome_seguro(nomes[0])
            exigir(papel == nome_seguro(arquivo.stem))
        else:
            exigir(isinstance(tomllib.loads(texto), dict))
            papel = nome_seguro(arquivo.stem)
        exigir(papel not in papeis)
        papeis[papel] = fonte
        fontes.append(fonte)
    exigir(papeis or opcional)
    return {"papeis": sorted(papeis), "adaptadores": len(papeis), "evidencias": fontes}


def aliases_codex(raiz, config):
    agentes = config.get("agents")
    exigir(isinstance(agentes, dict))
    exigir(len(agentes) <= 128)
    aliases = {}
    for nome, dados in sorted(agentes.items()):
        if nome in ("max_threads", "max_depth", "job_max_runtime_seconds"):
            exigir(type(dados) is int and dados > 0)
            continue
        papel = nome_seguro(nome)
        exigir(isinstance(dados, dict))
        ref = dados.get("config_file")
        exigir(isinstance(ref, str))
        partes = ref.split("/")
        exigir(len(partes) == 2 and partes[0] == "agents" and partes[1].endswith(".toml"))
        nome_seguro(partes[1][:-5])
        fonte = f"clientes/codex/{ref}"
        exigir(isinstance(tomllib.loads(ler(raiz, fonte)), dict))
        exigir(papel not in aliases)
        aliases[papel] = fonte
    return aliases


def registros(dados):
    exigir(isinstance(dados, dict) and isinstance(dados.get("hooks"), dict))
    resultado = {}
    exigir(len(dados["hooks"]) <= 64)
    for evento, grupos in dados["hooks"].items():
        texto_seguro(evento, 64)
        exigir(isinstance(grupos, list) and len(grupos) <= 128)
        entradas = []
        for grupo in grupos:
            exigir(isinstance(grupo, dict))
            matcher = texto_seguro(grupo.get("matcher", ""), 160)
            hooks = grupo.get("hooks")
            exigir(isinstance(hooks, list) and len(hooks) <= 128)
            for hook in hooks:
                exigir(isinstance(hook, dict) and isinstance(hook.get("type"), str))
                if hook["type"] == "command":
                    comando = texto_seguro(hook.get("command"), 4096)
                    entradas.append((matcher, comando))
        resultado[evento] = entradas
    return resultado


def reconhece(comando, alvo):
    # Reconhecimento conservador, sem interpretar shell, wrappers ou expansões.
    if any(c in comando for c in ";&|`$<>\\"):
        return False
    try:
        tokens = shlex.split(comando)
    except ValueError:
        return False
    if not tokens:
        return False
    if alvo.startswith("subagent-"):
        return (re.fullmatch(r"__HOME__/\.local/lib/ai-memory/[0-9.]+/ai-memory", tokens[0]) is not None
                and "hook" in tokens and any(tokens[i:i + 2] == ["--event", alvo]
                                              for i in range(len(tokens))))
    esperado = "__HOME__/.agents/" + alvo
    if alvo.endswith(".py"):
        if tokens[0] != "python3":
            return False
        tokens = tokens[1:]
        if tokens[:1] == ["-I"]:
            tokens = tokens[1:]
    return bool(tokens) and tokens[0] == esperado


def relatorio(raiz):
    fontes = {"claude": "clientes/claude/settings.json", "codex": "clientes/codex/hooks.json"}
    hooks = {cliente: registros(json.loads(ler(raiz, fonte))) for cliente, fonte in fontes.items()}
    clientes = {"claude": adaptadores(raiz, "claude", ".md"),
                "codex": adaptadores(raiz, "codex", ".toml")}
    config = tomllib.loads(ler(raiz, "clientes/codex/config.toml"))
    clientes["codex"]["aliases"] = aliases_codex(raiz, config)
    eventos = {"claude": {}, "codex": {}}
    if os.path.lexists(raiz / "clientes/gemini"):
        caminho_regular(raiz, "clientes/gemini", pasta=True)
        fontes["gemini"] = "clientes/gemini/settings.json"
        hooks["gemini"] = (registros(json.loads(ler(raiz, fontes["gemini"])))
                           if os.path.lexists(raiz / fontes["gemini"]) else {})
        clientes["gemini"] = adaptadores(raiz, "gemini", ".md", opcional=True)
        eventos["gemini"] = EVENTOS_GEMINI
    capacidades = {}
    for identificador, titulo, evento, alvo in CAPACIDADES:
        capacidade = {}
        for cliente in fontes:
            proprio = eventos[cliente].get(evento, evento)
            if proprio is None:
                capacidade[cliente] = {"estado": "sem evento", "evidencias": []}
                continue
            evidencias = sorted(set(f"{fontes[cliente]}:{proprio} (matcher={matcher_publico(matcher)})"
                                    for matcher, comando in hooks[cliente].get(proprio, [])
                                    if reconhece(comando, alvo)))
            capacidade[cliente] = {"estado": "registrado" if evidencias else "ausente", "evidencias": evidencias}
        capacidades[identificador] = capacidade
    return {"schema": 1, "escopo": "registro-estatico", "clientes": clientes, "capacidades": capacidades}


def matcher_publico(matcher):
    if matcher in MATCHERS_PUBLICOS:
        return matcher or "todos"
    return "personalizado; sha256=" + hashlib.sha256(matcher.encode("utf-8")).hexdigest()


def celula(texto):
    return html.escape(texto).replace("|", "&#124;").replace("`", "&#96;")


def markdown(dados):
    clientes = dados["clientes"]
    nomes = [c for c in ("claude", "codex", "gemini") if c in clientes]
    cabecalho = " | ".join(TITULOS[c] for c in nomes)
    separador = " | ".join("---" for _ in nomes)
    linhas = [f"| Inventário | {cabecalho} |", f"| --- | {separador} |"]
    linhas.append("| Adaptadores | " + " | ".join(str(clientes[c]["adaptadores"]) for c in nomes) + " |")
    linhas.append("| Papéis normalizados | " + " | ".join(", ".join(clientes[c]["papeis"]) or "nenhum" for c in nomes) + " |")
    linhas.append("| Aliases com alvo válido | " + " | ".join(str(len(clientes[c]["aliases"])) if c == "codex" else "não se aplica"
                                                          for c in nomes) + " |")
    linhas += ["", "| Alias Codex | Adaptador |", "| --- | --- |"]
    for nome, alvo in clientes["codex"]["aliases"].items():
        linhas.append(f"| {nome} | {alvo} |")
    linhas += ["", f"| Capacidade | {cabecalho} |", f"| --- | {separador} |"]
    for identificador, titulo, evento, alvo in CAPACIDADES:
        colunas = []
        for cliente in nomes:
            registro = dados["capacidades"][identificador][cliente]
            texto = registro["estado"]
            if registro["evidencias"]:
                texto += ": " + "; ".join(celula(e) for e in registro["evidencias"])
            colunas.append(texto)
        linhas.append(f"| {titulo} | " + " | ".join(colunas) + " |")
    return "\n".join(linhas) + "\n"


def conferir(raiz, matriz):
    try:
        texto = ler(raiz, "docs/guias/paridade-clientes.md")
    except (OSError, EntradaInvalida):
        return False
    if texto.count(INICIO) != 1 or texto.count(FIM) != 1:
        return False
    antes, inicio, resto = texto.partition(INICIO)
    bloco, fim, depois = resto.partition(FIM)
    return bool(fim) and bloco == "\n" + matriz


def principal(argv=None):
    parser = Argumentos(description=__doc__)
    parser.add_argument("--raiz", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--json", action="store_true", help="relatório JSON sem comandos ou valores livres da configuração")
    parser.add_argument("--conferir", action="store_true", help="retorna 1 se a matriz documental divergir")
    args = parser.parse_args(argv)
    try:
        raiz = args.raiz.resolve(strict=True)
        exigir(raiz.is_dir())
        dados = relatorio(raiz)
        matriz = markdown(dados)
        codigo = 1 if args.conferir and not conferir(raiz, matriz) else 0
    except (OSError, ValueError, TypeError, RecursionError):
        print("erro: entrada inválida ou inacessível.", file=sys.stderr)
        return 2
    print(json.dumps(dados, ensure_ascii=False, sort_keys=True) if args.json else matriz, end="\n" if args.json else "")
    return codigo


if __name__ == "__main__":
    sys.exit(principal())
