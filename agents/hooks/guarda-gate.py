#!/usr/bin/env python3
"""PreToolUse (Claude Code e Codex): push, abertura e merge de PR dependem dos gates do fluxo.

Só age em repositório ativado (.puck/gates.json na árvore, em HEAD ou em origin/{dev,main,master}).
Exit 2 nega; exit 0 não decide. PUCK_GUARDAS_FLUXO=0 no ambiente do cliente desliga (só o dono).
Camada contra erro e desobediência, não contra adulteração deliberada: variáveis, aliases do git ou do
gh, scripts intermediários e linguagens que chamam o git não são interpretados.
"""

import json
import os
import re
import sys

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
OPCOES_GIT_COM_VALOR = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env",
                        "--super-prefix", "--exec-path"}
FERRAMENTAS_ESCRITA = {"write", "edit", "multiedit", "notebookedit"}


class Negar(Exception):
    def __init__(self, motivo, passo="fluxo.py etapa-atual"):
        super().__init__(motivo)
        self.passo = passo


class Ilegivel(ValueError):
    pass


# --- Tokens do shell ---------------------------------------------------------------------------------

class Analise:
    """Comandos simples encontrados, incluindo os de substituições e de shells aninhados."""

    def __init__(self):
        self.comandos = []   # listas de palavras
        self.palavras = []   # toda palavra, inclusive alvo de redirecionamento
        self.heredocs = []   # corpos de heredoc (dados, salvo quando alimentam um shell)
        self.composto = set()


def ler_comandos(texto, analise, i=0, fecha=None):
    """Lexer mínimo: aspas, escapes, comentários, operadores, $(...), crases e heredocs."""
    comando, palavra, pendentes = [], None, []
    citada = False  # a palavra atual teve aspas ou escape (decide se o heredoc expande)
    redireciona = None
    profundidade = 0

    def fim_palavra():
        nonlocal palavra, redireciona, citada
        if palavra is None:
            return
        analise.palavras.append(palavra)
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
        c = texto[i]
        if fecha == ")" and c == ")" and profundidade == 0 or fecha == "`" and c == "`":
            fim_comando()
            return i + 1
        if c in "'\"\\":
            citada = True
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
        elif c in "<>":
            if palavra is not None and palavra.isdigit():
                palavra = None  # descritor, como em 2>
            fim_palavra()
            analise.composto.add("redirecionamento")
            if texto.startswith("<<<", i):
                redireciona, i = ">", i + 3
            elif texto.startswith("<<", i):
                redireciona, i = "<<", i + 2
                if texto[i:i + 1] == "-":
                    i += 1
            else:
                redireciona, i = ">", i + 1
                while texto[i:i + 1] in (">", "&", "|"):
                    i += 1
        elif c in ";&|()":
            fim_comando()
            analise.composto.add(f"operador {c}")
            profundidade += (c == "(") - (c == ")")
            i += 1
        else:
            palavra = (palavra or "") + c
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
    """O texto de `bash|sh -c|-lc '<x>'`, ou None."""
    if argv and nome(argv[0]) in SHELLS:
        for posicao, opcao in enumerate(argv[1:-1], 1):
            if re.fullmatch(r"-[A-Za-z]*c", opcao):
                return argv[posicao + 1], argv[posicao + 2:]
            if not opcao.startswith("-"):
                break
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
        achado = script_de_shell(analise.comandos[0])
        if achado and not achado[1]:
            return analisar(achado[0])
    expandir(analise, 0)
    return analise


def expandir(analise, nivel):
    """Prefixos, envoltórios, shells aninhados e eval: tudo isso torna o comando composto."""
    fila, analise.comandos = analise.comandos, []
    for argv in fila:
        while argv and (ATRIBUICAO.match(argv[0]) or argv[0] in RESERVADAS):
            analise.composto.add("prefixo VAR= ou palavra reservada")
            argv = argv[1:]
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
        interno = script_de_shell(argv)
        if interno:
            interno = interno[0]
        elif nome(argv[0]) == "eval":
            interno = " ".join(argv[1:])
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
    for campo in ("comandos", "palavras", "heredocs"):
        getattr(analise, campo).extend(getattr(interna, campo))
    analise.composto |= interna.composto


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


def candidato(analise):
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
            if posicionais[:1] == ["api"] and any("merge" in a.lower() for a in argv[1:]):
                return True
        elif programa == "rm":
            return True
    return (any(nome(p) in SCRIPTS_FLUXO or CITA_PUCK.search(p) for p in analise.palavras)
            or cita_desligamento(analise.palavras) or cita_desligamento(c for c, _ in analise.heredocs))


def cita_desligamento(textos):
    return any(n in t for t in textos for n in NOMES_DESLIGAMENTO)


# --- Repositório e ativação --------------------------------------------------------------------------

def raiz_do_repo(caminho):
    """Primeiro ancestral com `.git`, sem chamar o git."""
    atual = os.path.realpath(caminho)
    while True:
        if os.path.lexists(os.path.join(atual, ".git")):
            return atual
        pai = os.path.dirname(atual)
        if pai == atual:
            return None
        atual = pai


def modulo_fluxo():
    sys.path.insert(0, PASTA_SCRIPTS)
    import fluxo
    fluxo.GIT_PRAZO = 5
    return fluxo


def ativado(raiz):
    """Falha ao consultar o git não confirma a ativação."""
    if os.path.lexists(os.path.join(raiz, ".puck", "gates.json")):
        return True
    try:
        sys.path.insert(0, PASTA_SCRIPTS)
        from docflow import git_seguro
        refs = git_seguro(["for-each-ref", "--format=%(refname)", *REFS], raiz, timeout=5).stdout.split()
        try:
            git_seguro(["rev-parse", "--verify", "-q", "HEAD^{commit}"], raiz, timeout=5)
            refs.insert(0, "HEAD")
        except Exception:
            pass  # repositório sem commit
        return any(git_seguro(["ls-tree", "--name-only", ref, "--", ".puck/gates.json"], raiz,
                              timeout=5).stdout.strip() for ref in refs)
    except Exception:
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
            achados.append(destino)
        elif nome(argv[0]) in ("cd", "pushd") and argv[1:]:
            achados.append(os.path.join(cwd, os.path.expanduser(argv[-1])))
    unico = len(analise.comandos) == 1 and not analise.composto
    # Um único `git -C d`: vale d. Nos demais casos o cwd também conta.
    return achados if unico and achados else [*achados, cwd]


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
    if not arquivos:
        return
    bootstrap = not f.existe_no_commit(raiz, base_sha, ".puck/gates.json")
    config = f.config_gates(raiz, base_sha, bootstrap, f.plano_mod.papeis().CONHECIDOS)
    bootstrap = bootstrap or not f.existe_no_commit(raiz, base_sha, config["politica_classificacao"])
    estado = {"base_sha": base_sha, "gates_origem": "bootstrap" if bootstrap else "base"}
    nivel = f.nivel_de(arquivos, "leve", f.politica_da_base(raiz, estado, config))
    if nivel != "leve":
        raise Negar(f"branch sem tarefa com diff de nível {nivel} exige o fluxo",
                    "fluxo.py iniciar --task <id> --fluxo <nome>")


def verificar_push(argumentos, raiz):
    f = modulo_fluxo()
    forma = "git push [-u] origin <branch atual|HEAD>"
    resto = argumentos[1:] if argumentos[:1] == ["-u"] else argumentos
    if len(resto) != 2 or resto[0] != "origin" or resto[1].startswith(("-", "+")) or ":" in resto[1]:
        raise Negar("forma de push não aceita", forma)
    ref = resto[1]
    branch, estado = estado_da_branch(f, raiz)
    if branch is None:
        raise Negar("HEAD destacado", "git switch <branch>")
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
    flags = ler_flags(argumentos, {"--base", "--title", "--body-file"}, {"--draft"})
    branch, estado = estado_da_branch(f, raiz)
    if branch is None or branch in BASES:
        raise Negar("PR a partir de dev, main, master ou HEAD destacado fica com o dono",
                    "peça ao dono para abrir o PR")
    esperadas = (estado["base"],) if estado else BASES
    if flags.get("--base") not in esperadas:
        raise Negar("--base obrigatória", "gh pr create --base " + "|".join(esperadas))
    if estado:
        exigir_etapa(f, raiz, estado, "pr-create")
    else:
        exigir_leve(f, raiz)


def verificar_pr_merge(argumentos, raiz):
    f = modulo_fluxo()
    flags = ler_flags(argumentos, {"--body-file", "--match-head-commit"},
                      {"--squash", "--merge", "--rebase", "--delete-branch"})
    branch, estado = estado_da_branch(f, raiz)
    if branch is None or branch in BASES:
        raise Negar("PR de promoção e merge fora da branch da tarefa ficam com o dono",
                    "o dono faz o merge pela interface do GitHub")
    if estado is None:
        raise Negar("merge sem tarefa na branch", "o dono faz o merge pela interface do GitHub")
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
    estado["nivel"] = f.nivel_de(f.arquivos_do_diff(raiz, estado["base_sha"]), estado["nivel"], politica)
    falta = f.pendencia_parecer(estado, config, head)
    if falta:
        raise Negar(falta, f"registrar-gate.py --task {estado['task_id']} parecer-sem-bloqueante --relatorio ...")


def verificar_comando(analise, raiz, subagente):
    """Regras 4 a 9, com a ativação já confirmada."""
    unico = "rode um único comando, sem encadeamento"
    if analise.composto:
        raise Negar("comando composto: " + ", ".join(sorted(analise.composto)), unico)
    for argv in analise.comandos:
        if nome(argv[0]) == "git":
            globais, sub, _ = partes_git(argv)
            if sub in ("push", "clean", "send-pack") or any("alias." in " ".join(g) for g in globais):
                if any(g[0] != "-C" for g in globais):
                    raise Negar("opção global do git além de -C", "use git [-C <dir>] push origin <branch>")
        elif nome(argv[0]) == "gh" and partes_gh(argv)[0] and partes_gh(argv)[1][:1] in (["pr"], ["api"]):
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


def textos_novos(entrada):
    textos = [entrada.get(c) for c in ("content", "new_string", "new_source")]
    if isinstance(entrada.get("edits"), list):
        textos += [e.get("new_string") for e in entrada["edits"] if isinstance(e, dict)]
    return [t for t in textos if isinstance(t, str)]


def verificar_escrita(entrada, cwd):
    caminhos = [entrada[c] for c in ("file_path", "notebook_path", "path") if isinstance(entrada.get(c), str)]
    if isinstance(entrada.get("edits"), list):
        caminhos += [e["file_path"] for e in entrada["edits"]
                     if isinstance(e, dict) and isinstance(e.get("file_path"), str)]
    reais = [os.path.realpath(os.path.join(cwd, os.path.expanduser(c))) for c in caminhos]
    desliga = cita_desligamento(textos_novos(entrada))
    for real in reais:
        estado = "/.puck/estado/" in real.casefold() + "/"
        if not (estado or desliga):
            continue
        sessao = [cwd, os.environ.get("CLAUDE_PROJECT_DIR")]
        raiz = primeira_ativada(sessao + ([os.path.dirname(real)] if estado else []))
        if raiz is None:
            continue
        if estado:
            raise Negar(".puck/estado só é escrito por fluxo.py e registrar-gate.py", "fluxo.py resumo")
        if os.path.commonpath([raiz, real]) != raiz:
            raise Negar("escrita fora do repositório citando o desligamento das guardas",
                        "essa configuração é do dono")


def decidir(dados):
    ferramenta = str(dados.get("tool_name", "")).lower()
    entrada = dados.get("tool_input")
    cwd = dados.get("cwd") if isinstance(dados.get("cwd"), str) else os.getcwd()
    if not isinstance(entrada, dict):
        return
    if ferramenta in FERRAMENTAS_ESCRITA:
        try:
            verificar_escrita(entrada, cwd)
        except Negar:
            raise
        except Exception as erro:
            if primeira_ativada([cwd]):
                raise Negar(f"falha ao avaliar a escrita ({type(erro).__name__})") from erro
        return
    comando = entrada.get("command")
    if ferramenta not in ("bash", "shell") or not isinstance(comando, (str, list)):
        return
    try:
        analise = analisar(comando)
    except Ilegivel as erro:
        texto = comando if isinstance(comando, str) else " ".join(map(str, comando))
        suspeito = re.search(r"\bpush\b|\bgh\b[\s\S]*\bpr\b|\.puck(?![\w-])|" + "|".join(NOMES_DESLIGAMENTO), texto)
        if suspeito and primeira_ativada([cwd]):
            raise Negar(f"comando ilegível ({erro})", "reescreva em um único comando simples") from erro
        return
    if not candidato(analise):
        return  # caminho rápido: nenhum git é chamado
    raiz = primeira_ativada(diretorios(analise, cwd))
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
        except (ValueError, RecursionError):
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
