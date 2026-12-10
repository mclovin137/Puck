#!/usr/bin/env python3
"""PreToolUse (Claude Code e Codex): push, abertura e merge de PR dependem dos gates do fluxo.

Aplica gates em repositório ativado (.puck/gates.json na árvore, HEAD ou origin/{dev,main,master}).
Análise necessária incompleta nega mesmo quando a ativação ainda é desconhecida.
Exit 2 nega; exit 0 não decide. PUCK_GUARDAS_FLUXO=0 no ambiente do cliente desliga (só o dono).
Camada contra erro e desobediência, não contra adulteração deliberada: variáveis, aliases do git ou do
gh, scripts intermediários e linguagens que chamam o git não são interpretados.
"""

import fnmatch
import glob
import json
import os
import re
import signal
from subprocess import TimeoutExpired
import sys
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar

PASTA_SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "scripts")
BASES = ("dev", "main", "master")
REFS = tuple(f"refs/remotes/origin/{b}" for b in BASES)
NOMES_DESLIGAMENTO = ("PUCK_GUARDAS_FLUXO", "disableAllHooks")
CITA_PUCK = re.compile(r"\.puck(?![\w-])", re.IGNORECASE)
ATRIBUICAO = re.compile(r"[A-Za-z_]\w*\+?=")
SHELLS = {"bash", "sh", "zsh", "dash"}
SCRIPTS_FLUXO = {"fluxo.py", "registrar-gate.py"}
SO_SESSAO_PRINCIPAL = {"fluxo.py": {"iniciar", "avancar", "concluir", "decidir"},
                       "registrar-gate.py": {"parecer-sem-bloqueante"}}
# Prefixos que executam outro comando: o alvo é analisado, mas a forma nunca é aceita.
ENVOLTORIOS = {"env", "command", "builtin", "exec", "nohup", "time", "timeout", "nice", "stdbuf", "setsid",
               "sudo", "doas", "xargs", "flock", "find", "parallel"}
RESERVADAS = {"!", "{", "}", "if", "then", "else", "elif", "fi", "do", "done", "while", "until"}
ALVOS = {"git", "gh", "rm", "eval"} | SHELLS
# Programas que recebem um comando em um argumento: texto com espaços é analisado como script.
EXECUTORES = ENVOLTORIOS | {"script", "su", "watch", "ssh", "ionice", "chroot", "unshare", "runuser", "strace"}
ESCRITA_API_LONGAS = ("--field", "--raw-field", "--input")
# Configuração instalada na pasta do usuário: em repositório ativado, o agente só lê e executa os scripts.
LEITORES = {"cat", "head", "tail", "grep", "egrep", "fgrep", "rg", "ls", "stat", "wc", "file", "diff", "cmp",
            "readlink", "realpath", "sha256sum", "md5sum", "echo", "printf", "test", "[", "jq", "du", "find"}
# Ferramentas que gravam dentro da pasta indicada: apontar para a pasta do usuário alcança a configuração.
EXTRATORES = {"tar", "bsdtar", "unzip", "rsync", "cpio", "7z", "patch"}
INTERPRETADORES_GIT = {"submodule", "rebase", "bisect", "filter-branch", "for-each-repo", "config", "difftool"}
CITA_GIT = re.compile(r"\b(git|gh)\b")
SEPARADORES = re.compile(r"[\s;&|`$()<>]")
EXPANSAO = re.compile(r"[A-Za-z0-9_{(@*#?!$-]")  # o que, depois de `$`, o shell expande
FIND_MUTANTE = ("-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls")
OPCOES_GIT_COM_VALOR = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env",
                        "--super-prefix", "--exec-path"}
FERRAMENTAS_ESCRITA = {"write", "edit", "multiedit", "notebookedit"}
FERRAMENTAS_SHELL = ("bash", "shell", "monitor", "powershell")
# Trocam a configuração instalada (inclusive estas guardas) pelo conteúdo da árvore: só o dono executa.
MANUTENCAO = {f"manutencao/{n}.sh" for n in ("instalar", "exportar", "sincronizar-diario")}


class Negar(Exception):
    def __init__(self, motivo, passo="fluxo.py etapa-atual"):
        super().__init__(motivo)
        self.passo = passo


class Ilegivel(ValueError):
    pass


class AnaliseIncompleta(BaseException):
    """Interrupção de controle que não pode virar um resultado permissivo."""


class WatchdogIndisponivel(AnaliseIncompleta):
    pass


ORCAMENTO_SEGUNDOS = 8
UNIDADES_FS = 4096
FORMAS_FINAIS = 256
DESTINOS = 32
PASSOS = 8192


class ContextoDecisao:
    def __init__(self):
        self.fim = time.monotonic() + ORCAMENTO_SEGUNDOS
        self.fs = self.formas = self.destinos = self.passos = 0
        self.realpaths = {}
        self.globs = {}
        self.raizes = {}
        self.ativacoes = {}
        self.configuracoes = {}
        self.formas_vistas = set()
        self.destinos_vistos = set()

    def cobrar(self, campo, limite, quantidade=1):
        if time.monotonic() >= self.fim:
            raise AnaliseIncompleta("prazo de análise excedido")
        novo = getattr(self, campo) + quantidade
        if novo > limite:
            raise AnaliseIncompleta("orçamento de análise excedido")
        setattr(self, campo, novo)


_CONTEXTO = ContextVar("guarda_gate_contexto_decisao", default=None)


def contexto_atual():
    return _CONTEXTO.get()


def propagar_limite(erro):
    """Capturas legadas não podem transformar limite em ausência de ativação no B2."""
    if contexto_atual() is not None and isinstance(erro, (RecursionError, TimeoutExpired)):
        raise AnaliseIncompleta(f"limite de análise ({type(erro).__name__})") from erro


def cobrar_fs(quantidade=1):
    contexto = contexto_atual()
    if contexto is not None:
        contexto.cobrar("fs", UNIDADES_FS, quantidade)


def cobrar_passo(quantidade=1):
    contexto = contexto_atual()
    if contexto is not None:
        contexto.cobrar("passos", PASSOS, quantidade)


def realpath(caminho):
    contexto = contexto_atual()
    bruto = caminho if os.path.isabs(caminho) else os.path.join(os.getcwd(), caminho)
    if contexto is None:
        cobrar_fs()
        return os.path.realpath(bruto)
    if bruto not in contexto.realpaths:
        cobrar_fs()
        contexto.realpaths[bruto] = os.path.realpath(bruto)
    return contexto.realpaths[bruto]


def glob_iglob(padrao):
    """Enumera incrementalmente; só publica o cache depois de consumir tudo."""
    contexto = contexto_atual()
    bruto = padrao if os.path.isabs(padrao) else os.path.join(os.getcwd(), padrao)
    if contexto is not None and bruto in contexto.globs:
        yield from contexto.globs[bruto]
        return
    cobrar_fs()  # início de padrão
    encontrados = []
    try:
        for achado in glob.iglob(bruto):
            cobrar_fs()  # resultado, inclusive duplicado por outro padrão
            encontrados.append(achado)
            yield achado
    except BaseException:
        raise
    else:
        if contexto is not None:
            contexto.globs[bruto] = tuple(encontrados)


def cobrar_forma(texto):
    contexto = contexto_atual()
    if contexto is None or texto in contexto.formas_vistas:
        return
    contexto.cobrar("formas", FORMAS_FINAIS)
    contexto.formas_vistas.add(texto)


def cobrar_destino(texto):
    contexto = contexto_atual()
    if contexto is None or texto in contexto.destinos_vistos:
        return
    contexto.cobrar("destinos", DESTINOS)
    contexto.destinos_vistos.add(texto)


@contextmanager
def fronteira_decisao():
    existente = contexto_atual()
    if existente is not None:
        yield existente
        return
    contexto = ContextoDecisao()
    token = _CONTEXTO.set(contexto)
    handler_anterior = temporizador_anterior = None
    tentou_armar = False
    try:
        if (threading.current_thread() is not threading.main_thread()
                or not all(hasattr(signal, n) for n in ("SIGALRM", "ITIMER_REAL", "getitimer", "setitimer"))):
            raise WatchdogIndisponivel("watchdog POSIX indisponível")
        try:
            handler_anterior = signal.getsignal(signal.SIGALRM)
            temporizador_anterior = signal.getitimer(signal.ITIMER_REAL)
        except (AttributeError, OSError, RuntimeError, ValueError) as erro:
            raise WatchdogIndisponivel(f"watchdog POSIX indisponível ({type(erro).__name__})") from erro
        if temporizador_anterior != (0.0, 0.0):
            raise WatchdogIndisponivel("watchdog indisponível: timer preexistente ativo")
        try:
            signal.signal(signal.SIGALRM, _alarme)
            tentou_armar = True
            restante = contexto.fim - time.monotonic()
            if restante <= 0:
                raise AnaliseIncompleta("prazo de análise excedido")
            signal.setitimer(signal.ITIMER_REAL, restante)
        except (AttributeError, OSError, RuntimeError, ValueError) as erro:
            raise WatchdogIndisponivel(f"watchdog POSIX indisponível ({type(erro).__name__})") from erro
        yield contexto
    except (RecursionError, TimeoutExpired) as erro:
        raise AnaliseIncompleta(f"limite de análise ({type(erro).__name__})") from erro
    finally:
        erro_limpeza = None
        try:
            if tentou_armar:
                try:
                    signal.setitimer(signal.ITIMER_REAL, 0)
                except (AttributeError, OSError, RuntimeError, ValueError) as erro:
                    erro_limpeza = erro
        finally:
            try:
                if tentou_armar:
                    signal.signal(signal.SIGALRM, handler_anterior)
            except (AttributeError, OSError, RuntimeError, ValueError) as erro:
                erro_limpeza = erro
            finally:
                _CONTEXTO.reset(token)
        if erro_limpeza is not None:
            raise AnaliseIncompleta("falha ao restaurar watchdog") from erro_limpeza


def _alarme(_sinal, _quadro):
    raise AnaliseIncompleta("prazo de análise excedido")


class Palavra(str):
    """Palavra do shell com o que ele ainda expandiria: glob, chaves e $'...'."""

    glob = chaves = ansi = variavel = solta = False


def palavra_shell(valor, cru, ansi, variavel=False, solta=False):
    """`cru` tem só os caracteres fora de aspas (os demais viram `q`)."""
    p = Palavra(valor)
    cru = re.sub(r"\$\{[^}]*\}|\$[*?]", "", cru)
    p.ansi, p.variavel, p.solta = ansi, variavel or solta, solta
    p.glob = cru not in ("[", "[[") and re.search(r"[*?]|\[[^\]]*\]", cru) is not None
    p.chaves = re.search(r"\{[^{}]*(,|\.\.)[^{}]*\}", cru) is not None
    return p


# --- Tokens do shell ---------------------------------------------------------------------------------

class Analise:
    """Comandos simples encontrados, incluindo os de substituições e de shells aninhados."""

    def __init__(self):
        self.comandos = []   # listas de palavras
        self.palavras = []   # toda palavra, inclusive alvo de redirecionamento
        self.heredocs = []   # corpos de heredoc (dados, salvo quando alimentam um shell)
        self.entradas = []   # (alvo de `<`, comando que o recebe)
        self.composto = set()
        self.opaco = set()   # formas que escondem o comando: candidato e negado
        self.saidas = []     # alvos de redirecionamento de saída
        self.originais = []  # comandos antes de remover prefixos e envoltórios


def ler_comandos(texto, analise, i=0, fecha=None):
    """Lexer mínimo: aspas, escapes, comentários, operadores, $(...), crases e heredocs."""
    comando, palavra, pendentes = [], None, []
    citada = False  # a palavra atual teve aspas ou escape (decide se o heredoc expande)
    cru, ansi = "", False
    variavel = solta = False  # expansão com `$` ou crase: dentro de aspas duplas ou fora delas
    redireciona = None
    profundidade = 0

    def fim_palavra():
        nonlocal palavra, redireciona, citada, cru, ansi, variavel, solta
        if palavra is None:
            return
        palavra = palavra_shell(palavra, cru, ansi, variavel, solta)
        cru, ansi, variavel, solta = "", False, False, False
        analise.palavras.append(palavra)
        if redireciona == "texto":
            analise.heredocs.append((palavra, comando))
        if redireciona == "saida":
            analise.saidas.append(palavra)
        if redireciona == "entrada":
            analise.entradas.append((palavra, comando))
        if redireciona == "<<":
            pendentes.append((palavra, comando, citada))
        elif redireciona is None:
            comando.append(palavra)
        redireciona = None
        palavra, citada = None, False

    def fim_comando():
        nonlocal comando
        fim_palavra()
        if comando:
            analise.comandos.append(comando)
        comando = []

    def substituicao(posicao, terminador):
        analise.composto.add("substituição de comando")
        return ler_comandos(texto, analise, posicao, terminador)

    n = len(texto)
    while i < n:
        cobrar_passo()
        c = texto[i]
        if fecha == ")" and c == ")" and profundidade == 0 or fecha == "`" and c == "`":
            fim_comando()
            return i + 1
        if c == "$" and texto[i + 1:i + 2] in ("'", '"'):
            ansi = True
            palavra = palavra or ""
            i += 1
            continue
        if c == "`" or c == "$" and EXPANSAO.match(texto, i + 1):
            solta = True
        if c in "'\"\\":
            citada = True
            cru += "q"
        if c == "'":
            j = texto.find("'", i + 1)
            if j < 0:
                raise Ilegivel("aspas simples sem fim")
            palavra = (palavra or "") + texto[i + 1:j]
            i = j + 1
        elif c == '"':
            palavra = palavra or ""
            i += 1
            while i < n and texto[i] != '"':
                if texto[i] == "`" or texto[i] == "$" and EXPANSAO.match(texto, i + 1):
                    variavel = True
                if texto[i] == "\\" and i + 1 < n and texto[i + 1] in '"\\$`\n':
                    palavra += texto[i + 1]
                    i += 2
                elif texto.startswith("$(", i):
                    i = substituicao(i + 2, ")")
                    palavra += "$()"
                elif texto[i] == "`":
                    i = substituicao(i + 1, "`")
                    palavra += "$()"
                else:
                    palavra += texto[i]
                    i += 1
            if i >= n:
                raise Ilegivel("aspas duplas sem fim")
            i += 1
        elif c == "\\":
            if texto[i + 1:i + 2] != "\n":
                palavra = (palavra or "") + texto[i + 1:i + 2]
            i += 2
        elif texto.startswith("$(", i):
            i = substituicao(i + 2, ")")
            palavra = (palavra or "") + "$()"
        elif c == "`":
            i = substituicao(i + 1, "`")
            palavra = (palavra or "") + "$()"
        elif c in " \t\r":
            fim_palavra()
            i += 1
        elif c == "#" and palavra is None:
            j = texto.find("\n", i)
            i = n if j < 0 else j
        elif c == "\n":
            fim_comando()
            i += 1
            for delimitador, dono, sem_expansao in pendentes:
                corpo = []
                while i < n:
                    j = texto.find("\n", i)
                    linha, i = (texto[i:], n) if j < 0 else (texto[i:j], j + 1)
                    if linha.strip() == delimitador:
                        break
                    corpo.append(linha)
                dados = "\n".join(corpo)
                analise.heredocs.append((dados, dono))
                if not sem_expansao:
                    expansoes(dados, analise)
            pendentes = []
            if texto[i:].strip():
                analise.composto.add("quebra de linha")
        elif c == ">" and palavra == "2" and cru == "2" and re.match(r">&1(?![^\s;&|()<>])", texto[i:]):
            palavra, cru = None, ""  # `2>&1` só junta as saídas: aceito
            i += 3
        elif c in "<>":
            if palavra is not None and palavra.isdigit():
                palavra, cru = None, ""  # descritor, como em 2>
            fim_palavra()
            analise.composto.add("redirecionamento")
            if texto.startswith("<<<", i):
                redireciona, i = "texto", i + 3
            elif texto.startswith("<<", i):
                redireciona, i = "<<", i + 2
                if texto[i:i + 1] == "-":
                    i += 1
            else:
                inicio, i = i, i + 1
                while texto[i:i + 1] in (">", "&", "|"):
                    i += 1
                redireciona = "saida" if ">" in texto[inicio:i] else "entrada"
        elif c in ";&|()":
            fim_comando()
            analise.composto.add(f"operador {c}")
            profundidade += (c == "(") - (c == ")")
            i += 1
        else:
            palavra = (palavra or "") + c
            cru += c
            i += 1
    if fecha:
        raise Ilegivel("substituição sem fim")
    fim_comando()
    return n


def expansoes(corpo, analise):
    """Heredoc sem aspas no delimitador executa $(...) e crases do corpo."""
    for achado in re.finditer(r"(?<!\\)(\$\(|`)", corpo):
        analise.composto.add("substituição de comando")
        ler_comandos(corpo, analise, achado.end(), ")" if achado[1] == "$(" else "`")


def nome(palavra):
    return palavra.rsplit("/", 1)[-1]


def script_de_shell(argv):
    """(texto, resto) de `bash|sh -c|-lc '<x>'`; None sem -c. Opção desconhecida junto de -c levanta Ilegivel."""
    if not argv or nome(argv[0]) not in SHELLS:
        return None
    for posicao, opcao in enumerate(argv[1:-1], 1):
        if re.fullmatch(r"-[leiux]*c", opcao):
            return argv[posicao + 1], argv[posicao + 2:]
        if not (re.fullmatch(r"-[leiux]+", opcao) or opcao in ("--login", "--noprofile", "--norc")):
            break
    if any(re.fullmatch(r"[-+][A-Za-z]*c[A-Za-z]*", opcao) for opcao in argv[1:]):
        raise Ilegivel("shell -c com opção desconhecida")
    return None


def analisar(entrada):
    """str (Claude) ou lista de argumentos (Codex) -> Analise com um nível de shell desembrulhado."""
    analise = Analise()
    if isinstance(entrada, list):
        if not all(isinstance(p, str) for p in entrada):
            raise Ilegivel("comando em lista com item não textual")
        analise.comandos, analise.palavras = [list(entrada)], list(entrada)
    else:
        ler_comandos(entrada.strip(), analise)
    # Forma exata `shell -c x`: o comando analisado é x.
    if len(analise.comandos) == 1 and not analise.composto:
        try:
            achado = script_de_shell(analise.comandos[0])
        except Ilegivel:
            achado = None  # marcado como opaco em expandir
        if achado and not achado[1]:
            return analisar(achado[0])
    expandir(analise, 0)
    return analise


def mensagem(argv, posicao):
    """argv[posicao] é o valor, entre aspas, de -m/--message em um comando git que grava mensagem."""
    palavra = argv[posicao]
    if palavra.solta or palavra.glob or palavra.chaves or palavra.ansi:
        return False
    if nome(argv[0]) != "git" or partes_git(argv)[1] not in ("commit", "tag", "merge", "notes"):
        return False
    return bool(re.fullmatch(r"-[A-Za-z]*m|--message", argv[posicao - 1])
                or re.match(r"-[A-Za-z]*m.|--message=", palavra))


def formas_opacas(argv):
    """Motivos para não confiar no que o comando executa."""
    programa, base = argv[0], nome(argv[0])
    achados = set()
    if (getattr(programa, "glob", False) or getattr(programa, "chaves", False) or getattr(programa, "ansi", False)
            or getattr(programa, "variavel", False) and not re.match(r"\$\{?HOME\}?/[^$`]*\Z", programa)):
        achados.add("programa não literal")
    if re.match(r"git-(push|send-pack|clean)", base):
        achados.add("subcomando do git chamado como programa")
    citam = any(SEPARADORES.search(a) and CITA_GIT.search(a) for a in argv[1:])
    if base in ("git", "gh"):
        for posicao, a in enumerate(argv[1:], 1):
            if isinstance(a, Palavra) and (a.glob or a.chaves or a.ansi or a.variavel) and not mensagem(argv, posicao):
                achados.add("argumento não literal em git/gh")
        if base == "git":
            globais, sub, resto = partes_git(argv)
            if sub == "config" and any(a.casefold().startswith("alias.") for a in resto):
                achados.add("alias do git")
            executa = sub in INTERPRETADORES_GIT or any(g[0] == "-c" for g in globais)
        else:
            executa = argv[1:2] in (["alias"], ["extension"])
        if executa and citam:
            achados.add("texto executável citando git ou gh")
        return achados
    if any(nome(a) in ("git", "gh") for a in argv[1:]):
        achados.add("git ou gh fora da primeira posição")
    if citam:
        achados.add("argumento com texto citando git ou gh")
    return achados


def expandir(analise, nivel):
    """Prefixos, envoltórios, shells aninhados e eval: tudo isso torna o comando composto."""
    fila, analise.comandos = analise.comandos, []
    analise.originais.extend(fila)
    for argv in fila:
        cobrar_passo(len(argv))
        configura_git = False
        while argv and (ATRIBUICAO.match(argv[0]) or argv[0] in RESERVADAS):
            analise.composto.add("prefixo VAR= ou palavra reservada")
            configura_git = configura_git or argv[0].startswith("GIT_")
            argv = argv[1:]
        if argv and configura_git and any(nome(a) in ("git", "gh") for a in argv):
            analise.opaco.add("variável GIT_ antes de git")
        if argv and nome(argv[0]) in ("xargs", "parallel", "find") and any(nome(a) in ("git", "gh") for a in argv[1:]):
            analise.opaco.add("git ou gh com argumentos vindos de outro programa")
        if argv and nome(argv[0]) in EXECUTORES:
            for argumento in argv[1:]:
                if re.search(r"\s", argumento):
                    try:
                        aninhar(analise, re.sub(r"^(-[A-Za-z]|--[\w-]+=)", "", argumento), nivel)
                    except Ilegivel:
                        if re.search(r"\b(git|gh)\b", argumento):
                            analise.opaco.add("argumento ilegível com git ou gh")
        if argv and nome(argv[0]) in ENVOLTORIOS:
            analise.composto.add(f"prefixo {nome(argv[0])}")
            posicao = next((p for p, x in enumerate(argv[1:], 1) if nome(x) in ALVOS), None)
            if posicao:
                argv = argv[posicao:]
        if not argv:
            continue
        if nome(argv[0]) in ("cd", "pushd"):
            analise.composto.add("cd")
        analise.comandos.append(argv)
        programa = argv[0]
        # A forma exata `shell -c x` é desembrulhada antes; aqui x é só o conteúdo de um shell aninhado.
        envelope = nivel == 0 and len(fila) == 1 and not analise.composto and nome(programa) in SHELLS \
            and argv[1:2] and re.fullmatch(r"-[leiux]*c", argv[1])
        if not envelope:
            analise.opaco |= formas_opacas(argv)
        try:
            interno = script_de_shell(argv)
        except Ilegivel as erro:
            analise.opaco.add(str(erro))
            interno = None
            for argumento in argv[1:]:
                if re.search(r"\s", argumento):
                    aninhar(analise, argumento, nivel)
        if interno:
            interno = interno[0]
        elif nome(programa) == "eval":
            interno = " ".join(argv[1:])
        if (interno is None and nome(programa) in SHELLS and "operador |" in analise.composto
                and all(a.startswith("-") for a in argv[1:])):
            analise.opaco.add("shell lendo comandos da entrada")
        if interno is not None:
            analise.composto.add("shell aninhado")
            aninhar(analise, interno, nivel)
    for corpo, dono in list(analise.heredocs):
        if any(nome(p) in SHELLS for p in dono):
            analise.heredocs.remove((corpo, dono))
            aninhar(analise, corpo, nivel)


def aninhar(analise, texto, nivel):
    if nivel >= 4:
        raise Ilegivel("shells aninhados demais")
    interna = Analise()
    ler_comandos(texto, interna)
    expandir(interna, nivel + 1)
    for campo in ("comandos", "palavras", "heredocs", "entradas", "saidas", "originais"):
        getattr(analise, campo).extend(getattr(interna, campo))
    analise.composto |= interna.composto
    analise.opaco |= interna.opaco


def partes_git(argv):
    """(opções globais, subcomando, argumentos)."""
    globais, i = [], 1
    while i < len(argv) and argv[i].startswith("-"):
        passo = 2 if argv[i] in OPCOES_GIT_COM_VALOR else 1
        globais.append(argv[i:i + passo])
        i += passo
    return globais, argv[i] if i < len(argv) else "", argv[i + 1:]


def partes_gh(argv):
    """(usa -R/--repo, posicionais iniciais, argumentos depois de `grupo ação`)."""
    repo = any(a.startswith(("-R", "--repo")) for a in argv[1:])
    posicionais, i = [], 1
    while i < len(argv) and len(posicionais) < 2:
        if argv[i] in ("-R", "--repo"):
            i += 1
        elif not argv[i].startswith("-"):
            posicionais.append(argv[i])
        i += 1
    return repo, posicionais, argv[i:]


def escrita_api(argumentos):
    """`gh api` com método diferente de GET ou com corpo/campos."""
    for posicao, a in enumerate(argumentos):
        metodo = None
        if a.startswith("--"):
            opcao, igual, valor = a.partition("=")
            if opcao in ESCRITA_API_LONGAS:
                return True
            if opcao == "--method":
                metodo = valor if igual else (argumentos[posicao + 1:] + [""])[0]
        elif a.startswith("-"):
            if "f" in a or "F" in a:
                return True
            if "X" in a:
                metodo = a.partition("X")[2].lstrip("=") or (argumentos[posicao + 1:] + [""])[0]
        if metodo is not None and metodo.upper() != "GET":
            return True
    return False


def troca_de_base(argv):
    return "pr" in argv and "edit" in argv and any(
        a == "--base" or a.startswith("--base=") or re.match(r"-(?!-)[A-Za-z]*B", a) for a in argv[1:])


def iterar_chaves(texto):
    """Expande chaves em fila incremental, sem recursão nem truncamento permissivo."""
    pendentes, vistos, finais = [texto], set(), set()
    while pendentes:
        estado = pendentes.pop()
        cobrar_passo()
        if estado in vistos:
            continue
        vistos.add(estado)
        achado = re.search(r"\{([^{}]*,[^{}]*)\}", estado)
        if not achado:
            if estado in finais:
                continue
            finais.add(estado)
            cobrar_forma(estado)
            yield estado
            continue
        opcoes = achado[1].split(",")
        for opcao in reversed(opcoes):
            novo = estado[:achado.start()] + opcao + estado[achado.end():]
            cobrar_passo()  # cada estado criado, antes da deduplicação
            if novo not in vistos:
                pendentes.append(novo)


def expandir_chaves(texto, limite=None):
    saida = list(iterar_chaves(texto))
    if limite is not None and len(saida) > limite:
        raise AnaliseIncompleta("expansão de chaves excedeu o limite")
    return saida


def glob_alcanca_puck(analise, cwd):
    """Resultado da expansão em .puck, ou padrão com segmento oculto que possa casar .puck."""
    for palavra in analise.palavras:
        if not (getattr(palavra, "glob", False) or getattr(palavra, "chaves", False)):
            continue
        for padrao in iterar_chaves(palavra):
            segmentos = padrao.casefold().split("/")
            if any(s.startswith(".") and s not in (".", "..") and fnmatch.fnmatchcase(".puck", s)
                   for s in segmentos):
                return True
            if CITA_PUCK.search(padrao):
                return True
            if re.search(r"[*?[]", padrao):
                alvo = os.path.join(cwd, os.path.expanduser(padrao))
                for achado in glob_iglob(alvo):
                    if "/.puck/" in realpath(achado).casefold() + "/":
                        return True
    return False


def expandir_casa(texto):
    casa = os.path.expanduser("~")
    return os.path.expanduser(texto.replace("${HOME}", casa).replace("$HOME", casa))


def caminho_protegido(texto, cwd, ancestrais=False):
    """O texto aponta para ~/.claude/settings*.json, ~/.codex ou ~/.agents (literal, symlink ou glob)?
    Com `ancestrais`, vale também a pasta que os contém (apagar ou mover)."""
    casa = os.path.expanduser("~")
    casas = {os.path.normpath(casa), realpath(casa)}
    try:
        literal_bruto = os.path.join(cwd, expandir_casa(texto))
        literal = os.path.normpath(literal_bruto)
        alvos = {literal, realpath(literal_bruto)}
        if re.search(r"[*?[]", literal_bruto):
            alvos |= {realpath(a) for a in glob_iglob(literal_bruto)}
        pastas = [realpath(os.path.join(c, p)) for c in casas for p in (".codex", ".agents")]
        pastas += [os.path.join(c, p) for c in casas for p in (".codex", ".agents")]
        ajustes = {realpath(a) for c in casas
                   for a in glob_iglob(os.path.join(glob.escape(c), ".claude", "settings*.json"))}
    except (OSError, ValueError):
        return False
    for alvo in alvos:
        if ancestrais and any(alvo == c or alvo == os.path.join(c, ".claude") for c in casas):
            return True
        if alvo in ajustes or any(alvo == p or alvo.startswith(p + os.sep) for p in pastas):
            return True
        partes = alvo.split(os.sep)
        for c in casas:
            base = c.split(os.sep)
            resto = partes[len(base):]
            if not resto or not all(fnmatch.fnmatchcase(b, p) for b, p in zip(base, partes)):
                continue
            if any(resto[0].startswith(".") and fnmatch.fnmatchcase(n, resto[0]) for n in (".codex", ".agents")):
                return True
            if (len(resto) > 1 and resto[0].startswith(".") and fnmatch.fnmatchcase(".claude", resto[0])
                    and (re.fullmatch(r"settings.*\.json", resto[1])
                         or any(fnmatch.fnmatchcase(n, resto[1])
                                for n in ("settings.json", "settings.local.json")))):
                return True
    return False


def cita_protegido(texto):
    """Caminho protegido dentro de um texto maior (código passado a um interpretador, opção colada)."""
    casa = re.escape(os.path.expanduser("~"))
    return re.search(rf"(?:~|\$HOME|\$\{{HOME\}}|{casa})/\.(?:codex|agents|claude/settings[^/\s'\"]*\.json)(?![\w-])",
                     texto) is not None


def script_instalado(argv, cwd):
    """A palavra que executa um script de ~/.agents/scripts ou ~/.agents/skills/**, ou None."""
    programa, i = nome(argv[0]), 0
    if re.fullmatch(r"python3?(\.\d+)?", programa):
        i = 1
        while argv[i:i + 1] and argv[i] in ("-I", "-B"):
            i += 1
    elif programa in SHELLS:
        i = 1
    if not argv[i:] or argv[i].startswith("-"):
        return None
    agentes = realpath(os.path.join(os.path.expanduser("~"), ".agents"))
    alvo = realpath(os.path.join(cwd, expandir_casa(argv[i])))
    instalado = (os.path.dirname(alvo) == os.path.join(agentes, "scripts") and alvo.endswith(".py")
                 or alvo.startswith(os.path.join(agentes, "skills") + os.sep) and alvo.endswith((".py", ".sh")))
    return argv[i] if instalado else None


def pastas_de_trabalho(analise, cwd):
    """cwd, destinos acumulados de cd/pushd e pastas de -C/-d/--directory/--chdir."""
    pastas = [cwd]
    cobrar_destino(cwd)
    for argv in [*analise.originais, *analise.comandos]:
        destinos = []
        troca = next((p for p, a in enumerate(argv) if a in ("cd", "pushd")), None)
        if troca is not None:  # também depois de builtin/command
            destinos = [a for a in argv[troca + 1:] if not a.startswith("-")][-1:] or ["~"]
        for posicao, a in enumerate(argv[1:], 1):
            if a in ("-C", "--directory", "--chdir", "-d") and argv[posicao + 1:]:
                destinos.append(argv[posicao + 1])
            elif a.startswith(("--directory=", "--chdir=")):
                destinos.append(a.partition("=")[2])
        for p in tuple(pastas):
            for d in destinos:
                destino = os.path.join(p, expandir_casa(d))
                cobrar_destino(destino)
                if destino not in pastas:
                    pastas.append(destino)
    return pastas


def altera_configuracao_do_usuario(analise, cwd):
    contexto = contexto_atual()
    chave = (id(analise), cwd)
    if contexto is not None and chave in contexto.configuracoes:
        return contexto.configuracoes[chave]
    resultado = _altera_configuracao_do_usuario(analise, cwd)
    if contexto is not None:
        contexto.configuracoes[chave] = resultado
    return resultado


def _altera_configuracao_do_usuario(analise, cwd):
    """Redirecionar para lá, ou citar o caminho em comando que não seja só leitura ou execução de script."""
    pastas = pastas_de_trabalho(analise, cwd)
    if any(caminho_protegido(s, p) for s in analise.saidas for p in pastas):
        return True
    mutantes, isentas = [], []
    for argv in analise.comandos:
        script = script_instalado(argv, cwd)
        if script is not None:
            isentas.append(script)
        leitor = nome(argv[0]) in LEITORES and not (nome(argv[0]) == "find" and set(argv) & set(FIND_MUTANTE))
        if not leitor:
            mutantes.append((argv, script))
    # Só scripts instalados: os demais argumentos continuam conferidos.
    if not mutantes:
        return False
    # Destino de cd que o hook não resolve, seguido de comando que altera: falha fechado.
    destino_incerto = any(
        nome(argv[0]) in ("cd", "pushd") and any(getattr(a, "variavel", False) or getattr(a, "glob", False)
                                                 for a in argv[1:] if not re.match(r"\$\{?HOME\}?(/[^$`]*)?\Z", a))
        for argv in analise.comandos)
    if destino_incerto and any(nome(argv[0]) not in ("cd", "pushd") for argv, _ in mutantes):
        return True
    palavras = list(analise.palavras)
    for isenta in isentas:
        if isenta in palavras:
            palavras.remove(isenta)
    extrai = any(nome(argv[0]) in EXTRATORES for argv, _ in mutantes)
    copia = any(nome(argv[0]) == "cp" and any(re.match(r"-(?!-)[A-Za-z]*[rRa]|--(recursive|archive)", a) for a in argv)
                for argv, _ in mutantes)
    apaga = extrai or copia or any(nome(argv[0]) in ("rm", "mv", "chmod", "chown", "ln") for argv, _ in mutantes)
    casa = realpath(os.path.expanduser("~"))
    if extrai and any(realpath(p) == casa for p in pastas):
        return True
    for palavra in palavras:
        valor = re.sub(r"^(-[A-Za-z]|[\w-]*=|--[\w-]+=)", "", palavra)
        formas = expandir_chaves(valor) if getattr(palavra, "chaves", False) else [valor]
        if cita_protegido(palavra) or any(f and caminho_protegido(f, p, apaga) for f in formas for p in pastas):
            return True
    return any(cita_protegido(corpo) and any(nome(dono[0]) not in LEITORES for dono in [d] if dono)
               for corpo, d in analise.heredocs)


def script_de_manutencao(palavra, pastas):
    """Raízes dos repositórios cujo script de manutenção a palavra alcança, pelo caminho real."""
    valor = expandir_casa(re.sub(r"^--?[\w-]+=", "", palavra))
    formas = iterar_chaves(valor) if getattr(palavra, "chaves", False) else (valor,)
    for forma in formas:
        for pasta in pastas:
            try:
                alvos = [os.path.join(pasta, forma)]
                if getattr(palavra, "glob", False):
                    alvos = glob_iglob(alvos[0])
                for alvo in map(realpath, alvos):
                    if "/".join(alvo.split(os.sep)[-2:]).casefold() not in MANUTENCAO:
                        continue  # descarta cedo, sem subir a árvore
                    raiz = raiz_do_repo(alvo)
                    if raiz and os.path.relpath(alvo, raiz).casefold() in MANUTENCAO:
                        yield raiz
            except (OSError, ValueError):
                continue


def execucoes_de_manutencao(analise, cwd):
    """Tudo que não é leitura, git, gh, cd ou script instalado conta como execução (inclusive `bash -n`)."""
    def le(argv):
        base = nome(argv[0])
        return base in ("git", "gh", "cd", "pushd") or base in LEITORES and not (
            base == "find" and set(argv) & set(FIND_MUTANTE))

    palavras = []
    for argv in analise.comandos:
        palavras.append(argv[0])  # o próprio script como programa
        if not le(argv) and script_instalado(argv, cwd) is None:
            palavras += argv[1:]
    palavras += [alvo for alvo, dono in analise.entradas if dono and not le(dono)]
    if "shell lendo comandos da entrada" in analise.opaco:  # `cat x | bash`
        palavras += analise.palavras
    pastas = pastas_de_trabalho(analise, cwd)
    for palavra in palavras:
        yield from script_de_manutencao(palavra, pastas)


def heredoc_opaco(analise):
    """Texto citando git/gh entregue (heredoc ou <<<) a um programa que pode executá-lo."""
    return any(dono and nome(dono[0]) not in ("cat", "tee", "git", "gh") and CITA_GIT.search(corpo)
               for corpo, dono in analise.heredocs)


def candidato(analise, cwd):
    if heredoc_opaco(analise):
        analise.opaco.add("heredoc citando git ou gh para um interpretador")
    if analise.opaco or any(getattr(p, "ansi", False) and re.search(r"\\[xuU0-7]", p) for p in analise.palavras):
        return True
    for argv in analise.comandos:
        programa = nome(argv[0])
        if programa == "git":
            globais, sub, _ = partes_git(argv)
            if sub in ("push", "clean", "send-pack") or any("alias." in " ".join(g) for g in globais):
                return True
        elif programa == "gh":
            _, posicionais, _ = partes_gh(argv)
            if posicionais[:1] == ["pr"] and posicionais[1:] and posicionais[1] in ("create", "new", "merge"):
                return True
            if posicionais[:1] == ["api"] and (escrita_api(argv[1:]) or any("merge" in a.lower() for a in argv[1:])):
                return True
            if troca_de_base(argv):
                return True
        elif programa == "rm":
            return True
    return (any(nome(p) in SCRIPTS_FLUXO or CITA_PUCK.search(p) for p in analise.palavras)
            or cita_desligamento(analise.palavras) or cita_desligamento(c for c, _ in analise.heredocs)
            or glob_alcanca_puck(analise, cwd) or altera_configuracao_do_usuario(analise, cwd))


def cita_desligamento(textos):
    return any(n in t for t in textos for n in NOMES_DESLIGAMENTO)


# --- Repositório e ativação --------------------------------------------------------------------------

def raiz_do_repo(caminho):
    """Primeiro ancestral com `.git`, sem chamar o git."""
    contexto = contexto_atual()
    chave = caminho if os.path.isabs(caminho) else os.path.join(os.getcwd(), caminho)
    if contexto is not None and chave in contexto.raizes:
        return contexto.raizes[chave]
    atual = realpath(caminho)
    while True:
        cobrar_fs()  # sondagem de ancestral
        if os.path.lexists(os.path.join(atual, ".git")):
            if contexto is not None:
                contexto.raizes[chave] = atual
            return atual
        pai = os.path.dirname(atual)
        if pai == atual:
            if contexto is not None:
                contexto.raizes[chave] = None
            return None
        atual = pai


def modulo_fluxo():
    sys.path.insert(0, PASTA_SCRIPTS)
    import fluxo
    fluxo.GIT_PRAZO = 5
    return fluxo


def ativado(raiz):
    """Falha ao consultar o git não confirma a ativação."""
    contexto = contexto_atual()
    if contexto is not None and raiz in contexto.ativacoes:
        return contexto.ativacoes[raiz]
    cobrar_fs()
    if os.path.lexists(os.path.join(raiz, ".puck", "gates.json")):
        if contexto is not None:
            contexto.ativacoes[raiz] = True
        return True
    try:
        sys.path.insert(0, PASTA_SCRIPTS)
        from docflow import git_seguro
        refs = git_seguro(["for-each-ref", "--format=%(refname)", *REFS], raiz, timeout=5).stdout.split()
        consulta_completa = True
        try:
            git_seguro(["rev-parse", "--verify", "-q", "HEAD^{commit}"], raiz, timeout=5)
            refs.insert(0, "HEAD")
        except Exception as erro:
            propagar_limite(erro)
            # Pode ser HEAD inexistente ou uma consulta que falhou: não guardar o negativo.
            consulta_completa = False
        ativo = any(git_seguro(["ls-tree", "--name-only", ref, "--", ".puck/gates.json"], raiz,
                               timeout=5).stdout.strip() for ref in refs)
        if contexto is not None and (ativo or consulta_completa):
            contexto.ativacoes[raiz] = ativo
        return ativo
    except Exception as erro:
        propagar_limite(erro)
        return False


def primeira_ativada(caminhos):
    vistas = set()
    for caminho in caminhos:
        raiz = raiz_do_repo(caminho) if caminho else None
        if raiz and raiz not in vistas:
            vistas.add(raiz)
            if ativado(raiz):
                return raiz
    return None


def diretorios(analise, cwd):
    """cwd, destinos de `git -C` (acumulados) e de cd."""
    achados = []
    for argv in analise.comandos:
        if nome(argv[0]) == "git":
            destino = cwd
            for opcao in partes_git(argv)[0]:
                if opcao[0] == "-C" and len(opcao) == 2:
                    destino = os.path.join(destino, os.path.expanduser(opcao[1]))
            cobrar_destino(destino)
            achados.append(destino)
        elif nome(argv[0]) in ("cd", "pushd") and argv[1:]:
            destino = os.path.join(cwd, os.path.expanduser(argv[-1]))
            cobrar_destino(destino)
            achados.append(destino)
    unico = len(analise.comandos) == 1 and not analise.composto
    # Um único `git -C d`: vale d. Nos demais casos o cwd também conta.
    if not (unico and achados):
        cobrar_destino(cwd)
        achados.append(cwd)
    return list(dict.fromkeys(achados))


# --- Regras ------------------------------------------------------------------------------------------

def comando_do_fluxo(analise):
    """`python3 [-I] [-B] <HOME>/.agents/scripts/(fluxo|registrar-gate).py ...` como comando único."""
    if len(analise.comandos) != 1 or analise.composto:
        return False
    argv = analise.comandos[0]
    if argv[0] != "python3":
        return False
    i = 1
    while argv[i:i + 1] and argv[i] in ("-I", "-B"):
        i += 1
    pasta = os.path.join(os.path.expanduser("~"), ".agents", "scripts")
    return argv[i:i + 1] != [] and argv[i] in {os.path.join(pasta, s) for s in SCRIPTS_FLUXO}


def verificar_conducao(analise):
    """D5: subagente não conduz o fluxo."""
    palavras = analise.palavras
    for posicao, palavra in enumerate(palavras):
        proibidos = SO_SESSAO_PRINCIPAL.get(nome(palavra))
        resto = palavras[posicao + 1:]
        if proibidos and (proibidos & set(resto) or any("$" in r for r in resto)):
            raise Negar("só a sessão principal conduz o fluxo", "devolva o resultado à sessão principal")


def estado_da_branch(f, raiz):
    _, principal = f.raizes(raiz)
    branch = f.branch_atual(raiz)
    pasta = f.pasta_estado(principal)
    return branch, f.tarefa_da_branch(pasta, branch) if pasta and branch else None


def exigir_etapa(f, raiz, estado, permissao):
    """Etapa permite a ação e os gates de árvore até ela valem para a árvore atual."""
    if estado["status"] != "em_andamento":
        raise Negar(f"tarefa {estado['task_id']} em {estado['status']}", "peça a decisão ao dono (fluxo.py decidir)")
    etapa = f.etapa_de(estado, estado["etapa_atual"])
    if permissao not in etapa.get("permite", []):
        raise Negar(f"a etapa {etapa['id']} não permite {permissao}",
                    "registre os gates da etapa e rode fluxo.py avancar")
    config, politica = f.configuracao(raiz, estado)
    head, arvore = f.cabeca(raiz)
    for anterior in estado["fluxo_def"]["etapas"][:f.posicao(estado, etapa["id"]) + 1]:
        for gate, vinculo in f.gates_da_etapa(estado, config, anterior["id"]):
            if vinculo == "arvore":
                falta = f.pendencia_gate(estado, config, gate, vinculo, head, arvore)
                if falta:
                    raise Negar(f"{gate}: {falta}", f"registrar-gate.py --task {estado['task_id']} {gate}")
    return config, politica, head


def exigir_leve(f, raiz):
    """Branch sem tarefa: só diff leve desde o merge-base com a primeira origin/<base> existente."""
    refs = set(f.git(raiz, "for-each-ref", "--format=%(refname)", *REFS).split())
    ref = next((r for r in REFS if r in refs), None)
    if ref is None:
        raise Negar("sem refs/remotes/origin/{dev,main,master} para classificar o diff", "git fetch origin")
    base_sha = f.git(raiz, "rev-parse", "--verify", f"{ref}^{{commit}}").strip()
    arquivos = f.arquivos_do_diff(raiz, base_sha)
    bootstrap = not f.existe_no_commit(raiz, base_sha, ".puck/gates.json")
    config = f.config_gates(raiz, base_sha, bootstrap, f.plano_mod.papeis().CONHECIDOS)
    if not arquivos:
        return config
    bootstrap = bootstrap or not f.existe_no_commit(raiz, base_sha, config["politica_classificacao"])
    estado = {"base_sha": base_sha, "gates_origem": "bootstrap" if bootstrap else "base"}
    nivel = f.nivel_de(arquivos, "leve", f.politica_da_base(raiz, estado, config))
    if nivel != "leve":
        raise Negar(f"branch sem tarefa com diff de nível {nivel} exige o fluxo",
                    "fluxo.py iniciar --task <id> --fluxo <nome>")
    return config


def exigir_push_sem_configuracao(f, raiz):
    """Configuração efetiva do usuário (inclusive global) que desvia o destino do push."""
    import subprocess
    r = subprocess.run([f.git_executavel(), "config", "--name-only", "--get-regexp",
                        r"^remote\.(origin\.(push|mirror)|pushdefault)$"], cwd=raiz, env=f.ambiente_usuario(),
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5)
    if r.returncode != 1:
        raise Negar("configuração do git desvia o push: " + (" ".join(r.stdout.split()) or "ilegível"),
                    "o dono remove remote.origin.push, remote.origin.mirror e remote.pushDefault")


def valor_config_git(f, raiz, chave):
    """Valor efetivo de uma chave do git (inclusive global), ou None se ausente."""
    import subprocess
    r = subprocess.run([f.git_executavel(), "config", "--get", chave], cwd=raiz, env=f.ambiente_usuario(),
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5)
    if r.returncode == 1:
        return None
    if r.returncode != 0:
        raise Negar(f"configuração do git ilegível: {chave}", "git push [-u] origin <branch atual>")
    return r.stdout.strip()


def exigir_upstream_proprio(f, raiz, branch):
    """`git push` sem argumentos só quando o destino é, sem dúvida, origin/<branch atual>."""
    forma = "git push [-u] origin <branch atual>"
    if (valor_config_git(f, raiz, f"branch.{branch}.remote") != "origin"
            or valor_config_git(f, raiz, f"branch.{branch}.merge") != f"refs/heads/{branch}"):
        raise Negar("push sem argumentos exige upstream origin/<branch atual>", forma)
    if valor_config_git(f, raiz, f"branch.{branch}.pushRemote") not in (None, "origin"):
        raise Negar("branch.<branch>.pushRemote desvia o push sem argumentos", forma)
    if valor_config_git(f, raiz, "push.default") not in (None, "simple", "current", "upstream"):
        raise Negar("push.default pode enviar outras branches no push sem argumentos", forma)


def verificar_push(argumentos, raiz):
    f = modulo_fluxo()
    forma = "git push [-u] origin <branch atual|HEAD>"
    resto = argumentos[1:] if argumentos[:1] == ["-u"] else argumentos
    sem_argumentos = not resto
    if not sem_argumentos and (len(resto) != 2 or resto[0] != "origin" or resto[1].startswith(("-", "+"))
                               or ":" in resto[1]):
        raise Negar("forma de push não aceita", forma)
    exigir_push_sem_configuracao(f, raiz)
    branch, estado = estado_da_branch(f, raiz)
    if branch is None:
        raise Negar("HEAD destacado", "git switch <branch>")
    if sem_argumentos:
        if branch in BASES:
            raise Negar(f"em {branch} só é aceito o push de uma tag existente", "git push origin <tag>")
        exigir_upstream_proprio(f, raiz, branch)
    ref = branch if sem_argumentos else resto[1]
    if branch in BASES:
        nomes = f.git(raiz, "for-each-ref", "--format=%(refname)", f"refs/tags/{ref}", f"refs/heads/{ref}",
                      f"refs/remotes/origin/{ref}").split()
        if argumentos != resto or nomes != [f"refs/tags/{ref}"]:
            raise Negar(f"em {branch} só é aceito o push de uma tag existente", "git push origin <tag>")
        return
    if ref not in (branch, "HEAD"):
        raise Negar("só a branch atual pode ser enviada", forma)
    if estado:
        exigir_etapa(f, raiz, estado, "push")
    else:
        exigir_leve(f, raiz)


def ler_flags(argumentos, com_valor, sem_valor):
    """Só flags longas da lista; qualquer outra coisa é negada."""
    flags, i = {}, 0
    while i < len(argumentos):
        opcao, igual, valor = argumentos[i].partition("=")
        if opcao in sem_valor and not igual:
            valor = True
        elif opcao in com_valor:
            if not igual:
                i += 1
                if i >= len(argumentos):
                    raise Negar(f"{opcao} sem valor", "repita o comando com o valor")
                valor = argumentos[i]
        else:
            raise Negar(f"argumento não permitido: {argumentos[i]}",
                        "use só " + " ".join(sorted(com_valor | sem_valor)))
        if opcao in flags:
            raise Negar(f"{opcao} repetida", "informe cada flag uma vez")
        flags[opcao] = valor
        i += 1
    return flags


def verificar_pr_create(argumentos, raiz):
    f = modulo_fluxo()
    flags = ler_flags(argumentos, {"--base", "--title", "--body-file", "--head"}, {"--draft"})
    branch, estado = estado_da_branch(f, raiz)
    if branch is None or branch in BASES:
        raise Negar("PR a partir de dev, main, master ou HEAD destacado fica com o dono",
                    "peça ao dono para abrir o PR")
    if "--head" in flags and flags["--head"] != branch:
        raise Negar("--head só pode ser a branch atual", f"gh pr create --head {branch} ou sem --head")
    # Sem tarefa, só dev: um PR para main da mesma branch confundiria o merge sem tarefa (Neo, N1 do #178).
    esperadas = (estado["base"],) if estado else ("dev",)
    if flags.get("--base") not in esperadas:
        raise Negar("--base obrigatória", "gh pr create --base " + "|".join(esperadas))
    if estado:
        exigir_etapa(f, raiz, estado, "pr-create")
    else:
        exigir_leve(f, raiz)


def conferir_pr(f, raiz, estado, head):
    """Consulta o PR no momento do merge: a base pode ter mudado depois da ci-rapida."""
    codigo, saida, _ = f.consultar_gh(raiz, "pr", "view", "--json", "number,headRefOid,baseRefName,state",
                                      prazo=4)  # abaixo do timeout do hook, que deixaria passar
    pr = f.ler_json(saida, "gh pr view") if codigo == 0 else None
    esperado = {"number": estado["pr"], "headRefOid": head, "baseRefName": estado["base"], "state": "OPEN"}
    if pr != esperado:
        raise Negar(f"o PR atual não confere (esperado #{estado['pr']} aberto em {estado['base']}, head "
                    f"{head[:12]})", "confira o PR e refaça a ci-rapida")


CONCLUSOES_VERDES = {"SUCCESS", "SKIPPED", "NEUTRAL"}


def pendencia_checks(checks, exigidos):
    """None quando todos os checks do PR terminaram verdes e os exigidos estão presentes."""
    if not isinstance(checks, list) or not checks:
        return "nenhum check no PR"
    nomes = set()
    for check in checks:
        tipo = check.get("__typename") if isinstance(check, dict) else None
        if tipo == "CheckRun":
            nome_check = check.get("name")
            if check.get("status") != "COMPLETED":
                return f"check {nome_check} em andamento"
            if check.get("conclusion") not in CONCLUSOES_VERDES:
                return f"check {nome_check} não aprovado"
        elif tipo == "StatusContext":
            nome_check = check.get("context")
            if check.get("state") != "SUCCESS":
                return f"status {nome_check} não aprovado"
        else:
            return "check de tipo desconhecido"
        nomes.add(nome_check)
    ausentes = sorted(set(exigidos) - nomes)
    return "check exigido ausente: " + ", ".join(ausentes) if ausentes else None


def exigir_dev_do_servidor(f, raiz):
    """A origin/dev local decide diff, política e checks: precisa ser a dev do servidor (Neo, B1 do #178)."""
    import subprocess
    try:
        r = subprocess.run([f.git_executavel(), "ls-remote", "--", "origin", "refs/heads/dev"], cwd=raiz,
                           env=f.ambiente_usuario(), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           timeout=5)
    except (OSError, subprocess.SubprocessError) as erro:
        raise Negar(f"consulta à dev do servidor falhou ({type(erro).__name__})", "repita o merge") from erro
    partes = r.stdout.split()
    if r.returncode != 0 or len(partes) != 2 or partes[1] != "refs/heads/dev":
        raise Negar("não foi possível ler a dev do servidor", "repita o merge; persistindo, o dono mescla")
    try:
        local = f.git(raiz, "rev-parse", "--verify", "refs/remotes/origin/dev^{commit}").strip()
    except Exception as erro:
        raise Negar("sem refs/remotes/origin/dev local", "git fetch origin") from erro
    if local != partes[0]:
        raise Negar("origin/dev local difere da dev do servidor", "git fetch origin e repita o merge")


def verificar_merge_sem_tarefa(f, raiz, flags):
    """Autorização do dono (10/12/2026): PR leve, sem tarefa, entra em dev com a CI do PR verde."""
    head = f.git(raiz, "rev-parse", "HEAD").strip()
    if flags.get("--match-head-commit") != head:
        raise Negar("--match-head-commit obrigatória e igual ao HEAD",
                    f"gh pr merge --squash --match-head-commit {head}")
    exigir_dev_do_servidor(f, raiz)
    config = exigir_leve(f, raiz)
    codigo, saida, _ = f.consultar_gh(raiz, "pr", "view", "--json",
                                      "number,headRefOid,baseRefName,state,statusCheckRollup", prazo=4)
    pr = f.ler_json(saida, "gh pr view") if codigo == 0 else None
    if not (isinstance(pr, dict) and type(pr.get("number")) is int and pr.get("state") == "OPEN"
            and pr.get("baseRefName") == "dev" and pr.get("headRefOid") == head):
        raise Negar("o PR da branch precisa estar aberto, com base dev e head igual ao HEAD",
                    "confira o PR e repita; base main/master fica com o dono")
    falta = pendencia_checks(pr.get("statusCheckRollup"), (config or {}).get("checks", []))
    if falta:
        raise Negar(f"CI do PR: {falta}", "aguarde a CI verde e repita o merge")


def verificar_pr_merge(argumentos, raiz):
    f = modulo_fluxo()
    flags = ler_flags(argumentos, {"--body-file", "--match-head-commit"},
                      {"--squash", "--merge", "--rebase", "--delete-branch"})
    branch, estado = estado_da_branch(f, raiz)
    if branch is None or branch in BASES:
        raise Negar("PR de promoção e merge fora da branch da tarefa ficam com o dono",
                    "o dono faz o merge pela interface do GitHub")
    if estado is None:
        verificar_merge_sem_tarefa(f, raiz, flags)
        return
    if estado["base"] != "dev":
        raise Negar(f"merge em {estado['base']} fica com o dono", "o dono faz o merge pela interface do GitHub")
    config, politica, head = exigir_etapa(f, raiz, estado, "pr-merge")
    if estado["etapa_atual"] != "integrar":
        raise Negar("merge só na etapa integrar", "fluxo.py avancar")
    if flags.get("--match-head-commit") != head:
        raise Negar("--match-head-commit obrigatória e igual ao HEAD",
                    f"gh pr merge --squash --match-head-commit {head}")
    falta = f.pendencia_gate(estado, config, "ci-rapida", "head", head, "")
    if falta:
        raise Negar(f"ci-rapida: {falta}", f"registrar-gate.py --task {estado['task_id']} ci-rapida")
    registrada = [g for g in estado["gates"] if g["gate"] == "ci-rapida"][-1]["pr_base"]
    if registrada != estado["base"]:
        raise Negar(f"ci-rapida registrada com base {registrada}", "ajuste a base do PR e refaça a ci-rapida")
    conferir_pr(f, raiz, estado, head)
    estado["nivel"] = f.nivel_de(f.arquivos_do_diff(raiz, estado["base_sha"]), estado["nivel"], politica)
    falta = f.pendencia_parecer(estado, config, head)
    if falta:
        raise Negar(falta, f"registrar-gate.py --task {estado['task_id']} parecer-sem-bloqueante --relatorio ...")


def verificar_comando(analise, raiz, subagente):
    """Regras 4 a 9, com a ativação já confirmada."""
    unico = "rode um único comando, sem encadeamento"
    if analise.opaco:
        raise Negar("forma não interpretável: " + ", ".join(sorted(analise.opaco)),
                    "chame git/gh diretamente, sem envoltórios")
    if any(p.glob or p.chaves or p.ansi for p in analise.palavras if isinstance(p, Palavra)):
        raise Negar("glob, chaves ou $' fora de aspas em comando verificado", "escreva os nomes literais")
    if analise.composto:
        raise Negar("comando composto: " + ", ".join(sorted(analise.composto)), unico)
    for argv in analise.comandos:
        if nome(argv[0]) == "git":
            globais, sub, _ = partes_git(argv)
            if sub in ("push", "clean", "send-pack") or any("alias." in " ".join(g) for g in globais):
                if any(g[0] != "-C" for g in globais):
                    raise Negar("opção global do git além de -C", "use git [-C <dir>] push origin <branch>")
        elif nome(argv[0]) == "gh" and partes_gh(argv)[0] and ("pr" in argv or "api" in argv):
            raise Negar("gh -R/--repo não é aceito", "rode no diretório do repositório, sem -R")
    if cita_desligamento(analise.palavras) or cita_desligamento(c for c, _ in analise.heredocs):
        raise Negar("o agente não desliga as guardas nem cita o desligamento em comando",
                    "em mensagem de commit, use git commit -F <arquivo>")
    if subagente:
        verificar_conducao(analise)
    if comando_do_fluxo(analise):
        return
    if any(CITA_PUCK.search(p) for p in analise.palavras):
        raise Negar(".puck só é acessado por fluxo.py e registrar-gate.py instalados",
                    "python3 ~/.agents/scripts/fluxo.py resumo (com o caminho completo)")
    for argv in analise.comandos:
        if nome(argv[0]) == "git":
            _, sub, argumentos = partes_git(argv)
            if sub == "send-pack":
                raise Negar("git send-pack não é aceito", "git push origin <branch>")
            if sub == "clean" and any(re.match(r"-(?!-)[A-Za-z]*[xX]", a) for a in argumentos):
                raise Negar("git clean com -x/-X apagaria o estado do fluxo", "git clean sem x")
            if sub == "push":
                verificar_push(argumentos, raiz)
        elif nome(argv[0]) == "gh":
            _, posicionais, argumentos = partes_gh(argv)
            if posicionais[:1] == ["api"] and any("merge" in a.lower() for a in argv[1:]):
                raise Negar("merge pela API não é aceito", "gh pr merge na etapa integrar")
            acao = {("pr", "create"): verificar_pr_create, ("pr", "new"): verificar_pr_create,
                    ("pr", "merge"): verificar_pr_merge}.get(tuple(posicionais))
            if acao:
                if argv[1:3] != posicionais:
                    raise Negar("flags antes de `pr <ação>` não são aceitas", "gh pr <ação> [flags]")
                acao(argumentos, raiz)
            if posicionais[:1] == ["api"] and escrita_api(argv[1:]):
                raise Negar("escrita pela API não é aceita (gh api)", "use um comando gh específico ou peça ao dono")
            if troca_de_base(argv):
                raise Negar("o agente não troca a base de um PR", "peça ao dono")


def textos_novos(entrada):
    textos = [entrada.get(c) for c in ("content", "new_string", "new_source")]
    if isinstance(entrada.get("edits"), list):
        textos += [e.get("new_string") for e in entrada["edits"] if isinstance(e, dict)]
    return [t for t in textos if isinstance(t, str)]


def config_de_cliente(caminho):
    """.claude/settings*.json, .codex/** e .envrc, em qualquer pasta e caixa."""
    partes = caminho.casefold().split(os.sep)
    ultimo = partes[-1]
    return (ultimo == ".envrc" or ".codex" in partes[:-1]
            or (".claude" in partes[:-1] and ultimo.startswith("settings") and ultimo.endswith(".json")))


def arquivo_cita(caminho):
    try:
        if not os.path.isfile(caminho):
            return False
        with open(caminho, "rb") as arquivo:
            return cita_desligamento([arquivo.read(1024 * 1024).decode("utf-8", errors="replace")])
    except OSError:
        return True  # não dá para conferir: trata como citado


def verificar_escrita(ferramenta, entrada, cwd):
    caminhos = [entrada[c] for c in ("file_path", "notebook_path", "path") if isinstance(entrada.get(c), str)]
    if isinstance(entrada.get("edits"), list):
        caminhos += [e["file_path"] for e in entrada["edits"]
                     if isinstance(e, dict) and isinstance(e.get("file_path"), str)]
    reais = [realpath(os.path.join(cwd, os.path.expanduser(c))) for c in caminhos]
    antigos = [entrada.get("old_string")] + [e.get("old_string") for e in entrada.get("edits") or []
                                            if isinstance(e, dict)]
    desliga = cita_desligamento(textos_novos(entrada))
    for caminho, real in zip(caminhos, reais):
        if caminho_protegido(caminho, cwd) and primeira_ativada([cwd, os.environ.get("CLAUDE_PROJECT_DIR")]):
            raise Negar("o agente não escreve em ~/.claude/settings*.json, ~/.codex nem ~/.agents",
                        "mudança nessa configuração é do dono")
        literal = os.path.normpath(os.path.join(cwd, os.path.expanduser(caminho)))
        estado = any(p in real.casefold() + "/" for p in ("/.puck/estado/", "/.puck/traces/"))
        config = config_de_cliente(literal) or config_de_cliente(real)
        mexe = config and (desliga or cita_desligamento(t for t in antigos if isinstance(t, str))
                           or ferramenta != "write" and arquivo_cita(real))
        if not (estado or desliga or mexe):
            continue
        sessao = [cwd, os.environ.get("CLAUDE_PROJECT_DIR")]
        raiz = primeira_ativada(sessao + ([os.path.dirname(real)] if estado or config else []))
        if raiz is None:
            continue
        if mexe:
            raise Negar("configuração de cliente citando o desligamento das guardas", "essa configuração é do dono")
        if estado:
            raise Negar(".puck/estado e .puck/traces só são escritos por fluxo.py e registrar-gate.py",
                        "fluxo.py resumo")
        if desliga and os.path.commonpath([raiz, real]) != raiz:
            raise Negar("escrita fora do repositório citando o desligamento das guardas",
                        "essa configuração é do dono")


def leitor_rapido(dados):
    """Triagem sintática limitada, sem parsing geral nem consultas ao filesystem."""
    ferramenta = str(dados.get("tool_name", "")).lower() if isinstance(dados, dict) else ""
    if ferramenta not in FERRAMENTAS_SHELL:
        return False
    entrada = dados.get("tool_input") if isinstance(dados, dict) else None
    comando = entrada.get("command") if isinstance(entrada, dict) else None
    if not isinstance(comando, (str, list)):
        return False
    if isinstance(comando, str):
        if len(comando) > PASSOS:
            return False
        if not re.fullmatch(r"[A-Za-z0-9_./:@%+=,-]+(?:[ \t]+[A-Za-z0-9_./:@%+=,-]+)*", comando.strip()):
            return False
        argv = comando.split()
    else:
        if not comando or len(comando) > PASSOS or sum(len(p) for p in comando if isinstance(p, str)) > PASSOS:
            return False
        if not all(isinstance(p, str) and re.fullmatch(r"[A-Za-z0-9_./:@%+=,-]+", p) for p in comando):
            return False
        argv = comando
    if not argv or argv[0] not in LEITORES:
        return False
    if nome(argv[0]) == "find" and set(argv) & set(FIND_MUTANTE):
        return False
    texto = " ".join(argv)
    if CITA_PUCK.search(texto) or cita_desligamento(argv) or CITA_GIT.search(texto):
        return False
    if any(any(script in p for script in SCRIPTS_FLUXO) for p in argv):
        return False
    return True


def decidir(dados):
    ferramenta = str(dados.get("tool_name", "")).lower()
    entrada = dados.get("tool_input")
    if not isinstance(entrada, dict) or (ferramenta not in FERRAMENTAS_SHELL
                                       and ferramenta not in FERRAMENTAS_ESCRITA):
        return
    if ferramenta in FERRAMENTAS_SHELL and not isinstance(entrada.get("command"), (str, list)):
        return
    if leitor_rapido(dados):
        return
    if contexto_atual() is not None:
        return _decidir(dados)
    try:
        with fronteira_decisao():
            return _decidir(dados)
    except AnaliseIncompleta as erro:
        raise Negar(f"análise incompleta ({erro})", "repita em comando simples") from erro


def _decidir(dados):
    ferramenta = str(dados.get("tool_name", "")).lower()
    entrada = dados.get("tool_input")
    cwd = dados.get("cwd") if isinstance(dados.get("cwd"), str) else os.getcwd()
    if not isinstance(entrada, dict):
        return
    sessao = cwd
    if isinstance(entrada.get("workdir"), str) and entrada["workdir"]:  # Codex
        cwd = os.path.join(cwd, os.path.expanduser(entrada["workdir"]))
    if ferramenta in FERRAMENTAS_ESCRITA:
        try:
            verificar_escrita(ferramenta, entrada, cwd)
        except Negar:
            raise
        except Exception as erro:
            propagar_limite(erro)
            if primeira_ativada([cwd]):
                raise Negar(f"falha ao avaliar a escrita ({type(erro).__name__})") from erro
        return
    comando = entrada.get("command")
    if ferramenta not in FERRAMENTAS_SHELL or not isinstance(comando, (str, list)):
        return
    try:
        analise = analisar(comando)
    except Ilegivel as erro:
        texto = comando if isinstance(comando, str) else " ".join(map(str, comando))
        suspeito = re.search(r"\bpush\b|\bgh\b[\s\S]*\b(pr|api)\b|\.puck(?![\w-])|" + "|".join(NOMES_DESLIGAMENTO), texto)
        if suspeito and primeira_ativada([cwd, sessao]):
            raise Negar(f"comando ilegível ({erro})", "reescreva em um único comando simples") from erro
        return
    # Vale pelo repositório do script, mesmo com o cwd fora dele.
    raizes_vistas = set()
    for raiz in execucoes_de_manutencao(analise, cwd):
        if raiz in raizes_vistas:
            continue
        raizes_vistas.add(raiz)
        if ativado(raiz):
            raise Negar("o agente não executa manutencao/instalar.sh, exportar.sh nem sincronizar-diario.sh",
                        "leitura e edição são livres; a execução é do dono")
    if not candidato(analise, cwd):
        return  # caminho rápido: nenhum git é chamado
    # A configuração do usuário conta o projeto da sessão, mesmo que o comando aponte para fora (git -C).
    if altera_configuracao_do_usuario(analise, cwd) and primeira_ativada(
            [cwd, sessao, os.environ.get("CLAUDE_PROJECT_DIR"), *diretorios(analise, cwd)]):
        raise Negar("o agente não altera ~/.claude/settings*.json, ~/.codex nem ~/.agents",
                    "só leitura e execução dos scripts; mudança nessa configuração é do dono")
    raiz = primeira_ativada(diretorios(analise, cwd) + ([sessao] if sessao != cwd else []))
    if raiz is None:
        return
    try:
        verificar_comando(analise, raiz, dados.get("agent_type") is not None)
    except Negar:
        raise
    except Exception as erro:  # ativação confirmada: falha interna nega
        raise Negar(f"falha ao avaliar o comando: {erro}"[:400]) from erro


def payload_ilegivel(bruto):
    if not re.search(r"\bgit\b[^\"]{0,200}\bpush\b|\bgh\s+pr\b", bruto):
        return
    if contexto_atual() is not None:
        return _payload_ilegivel(bruto)
    try:
        with fronteira_decisao():
            return _payload_ilegivel(bruto)
    except AnaliseIncompleta as erro:
        raise Negar(f"análise incompleta ({erro})", "repita em comando simples") from erro


def _payload_ilegivel(bruto):
    if not re.search(r"\bgit\b[^\"]{0,200}\bpush\b|\bgh\s+pr\b", bruto):
        return
    achado = re.search(r'"cwd"\s*:\s*("(?:[^"\\]|\\.)*")', bruto)
    if achado and primeira_ativada([json.loads(achado[1])]):
        raise Negar("payload ilegível com push ou gh pr", "repita o comando")


def main():
    if os.environ.get("PUCK_GUARDAS_FLUXO") == "0":
        return 0
    try:
        bruto = sys.stdin.read()
        try:
            dados = json.loads(bruto)
            if not isinstance(dados, dict):
                raise ValueError("payload não é objeto")
        except RecursionError as erro:
            raise Negar("análise incompleta (limite de recursão no payload)",
                        "repita em comando simples") from erro
        except ValueError:
            payload_ilegivel(bruto)
            return 0
        decidir(dados)
    except Negar as erro:
        print(f"BLOQUEADO (guarda-gate): {erro}. Próximo passo: {erro.passo}", file=sys.stderr)
        return 2
    except Exception as erro:  # sem ativação confirmada, o hook não nega por exceção
        print(f"guarda-gate: erro ignorado: {type(erro).__name__}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
