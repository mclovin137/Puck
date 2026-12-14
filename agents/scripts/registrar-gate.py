#!/usr/bin/env python3
"""Rodar um gate do fluxo e registrar o resultado. Não existe opção que informe o resultado.

Saída: 0 ok; 1 reprovado (soma uma tentativa na etapa dona do gate); 3 pendente;
2 erro ou pedido inválido, sem registro e sem tentativa.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import especificacao  # noqa: E402
import fluxo  # noqa: E402
from fluxo import ErroFluxo, exigir  # noqa: E402

SEM_COMANDO = (126, 127)  # convenção de shell para "não executável" e "não encontrado"
TRECHO_FINAL = 64 * 1024
REGULARES = ("100644", "100755")
REMOVIDO = "000000"
LIMITE_DOCUMENTOS = 50
INDICES = ("docs/prd/README.md", "docs/cards/README.md")
INSTRUCOES_DE_AGENTE = ("agents.md", "claude.md", "gemini.md", "skill.md")
RESTRICOES = "docs/arquitetura/restricoes.json"
CI_RAPIDA = ".github/workflows/ci-rapida.yml"


def abrir_log(pasta, task, gate):
    logs = pasta / "logs"
    if not os.path.lexists(logs):
        logs.mkdir(mode=0o700, exist_ok=True)
    exigir(logs.is_dir() and not logs.is_symlink(), "recusado: logs não é diretório real")
    os.chmod(logs, 0o700)
    caminho = logs / f"{task}-{gate}-{time.time_ns()}.log"
    fd = os.open(caminho, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    return caminho, os.fdopen(fd, "w+b")


def rodar(raiz, argv, prazo, log):
    """Sem shell, na raiz da worktree. Devolve o código ou None em timeout."""
    try:
        processo = subprocess.Popen(argv, cwd=raiz, env=fluxo.ambiente_usuario(), stdin=subprocess.DEVNULL,
                                    stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    except (OSError, ValueError) as erro:
        raise ErroFluxo(f"não foi possível executar {argv[0]!r}: {erro}") from erro
    try:
        return processo.wait(timeout=prazo)
    except subprocess.TimeoutExpired:
        return None
    finally:
        try:
            os.killpg(processo.pid, signal.SIGKILL)  # sem processo sobrando depois do gate
        except (ProcessLookupError, PermissionError):
            pass
        processo.wait()


def resumir_log(log):
    log.seek(0)
    soma = hashlib.sha256()
    cauda = b""
    for parte in iter(lambda: log.read(65536), b""):
        soma.update(parte)
        cauda = (cauda + parte)[-TRECHO_FINAL:]
    linhas = cauda.decode("utf-8", errors="replace").splitlines()[-20:]
    limpas = ["".join(c if c.isprintable() or c == "\t" else "?" for c in x) for x in linhas]
    return soma.hexdigest(), "\n".join(limpas)


def comando(ctx, argv, prazo, espera="zero"):
    caminho, log = abrir_log(ctx["pasta"], ctx["estado"]["task_id"], ctx["gate"])
    with log:
        codigo = rodar(ctx["raiz"], argv, prazo, log)
        soma, final = resumir_log(log)
    if final:
        print(final)
    ctx["registro"].update(argv=argv, espera=espera, codigo_saida=codigo, saida_sha256=soma, log=str(caminho))
    if codigo is None:
        print(f"timeout após {prazo} s: reprovado")
        return False
    exigir(codigo >= 0 and codigo not in SEM_COMANDO,
           f"comando não chegou a um resultado (código {codigo}); nada registrado. Log: {caminho}")
    return codigo == 0 if espera == "zero" else codigo != 0


def suite_na_base(ctx, testes):
    """Roda a suíte numa worktree temporária da base congelada; devolve (código, sha256 da saída)."""
    with tempfile.TemporaryDirectory(prefix="puck-base-") as pasta:
        destino = Path(pasta) / "base"
        caminho, log = abrir_log(ctx["pasta"], ctx["estado"]["task_id"], f"{ctx['gate']}-base")
        with log:
            fluxo.git(ctx["raiz"], "worktree", "add", "--detach", str(destino), ctx["estado"]["base_sha"])
            try:
                codigo = rodar(destino, testes["argv"], testes["timeout_s"], log)
                soma, final = resumir_log(log)
            finally:
                fluxo.git(ctx["raiz"], "worktree", "remove", "--force", str(destino))
    if final:
        print(final)
    exigir(codigo is None or (codigo >= 0 and codigo not in SEM_COMANDO),
           f"suíte na base não chegou a um resultado (código {codigo}); nada registrado. Log: {caminho}")
    return codigo, soma


def gate_vermelho(ctx, testes):
    """testes-falham-antes: o teste novo falha no HEAD; opcionalmente a base passa e o código é de asserção."""
    base = None
    if testes.get("base_verde"):
        codigo_base, soma_base = suite_na_base(ctx, testes)
        if codigo_base != 0:
            ctx["registro"].update(argv=testes["argv"], espera="nao-zero", codigo_saida=codigo_base,
                                   saida_sha256=soma_base)
            print("a suíte já falha na base congelada" + (" (timeout)" if codigo_base is None else
                                                          f" (código {codigo_base})") +
                  ": o vermelho não prova o teste novo")
            return False
        base = soma_base
    ok = comando(ctx, testes["argv"], testes["timeout_s"], "nao-zero")
    registro = ctx["registro"]
    if base is not None:
        registro["saida_sha256"] = hashlib.sha256(f"{base}\n{registro['saida_sha256']}".encode("ascii")).hexdigest()
    codigos = testes.get("codigos_falha")
    if ok and codigos and registro["codigo_saida"] not in codigos:
        print(f"código {registro['codigo_saida']} fora de codigos_falha {codigos}: "
              "falha de coleta ou de ambiente, não de asserção")
        return False
    return ok


def gate_plano(ctx):
    task = ctx["estado"]["task_id"]
    antes = fluxo.sha_bytes(fluxo.ler_plano(ctx["raiz"], task))
    argv = [sys.executable, "-I", "-B", str(AQUI / "validar-plano.py"), f".contexto/{task}-plano.json",
            "--task", task]
    ok = comando(ctx, argv, 60)
    exigir(ctx["registro"]["codigo_saida"] in (0, 1), "validar-plano terminou com erro; nada registrado")
    exigir(fluxo.sha_bytes(fluxo.ler_plano(ctx["raiz"], task)) == antes, "plano mudou durante o gate")
    if ok:
        ctx["mudancas"]["plano_sha256"] = antes
    return ok


def gate_escopo(ctx):
    estado, raiz = ctx["estado"], ctx["raiz"]
    bruto = fluxo.ler_plano(raiz, estado["task_id"])
    ctx["registro"].update(espera="interno")
    if estado["plano_sha256"] is None or fluxo.sha_bytes(bruto) != estado["plano_sha256"]:
        print("plano diferente do aprovado em plano-valido")
        return False
    try:
        entradas = fluxo.plano_mod.interpretar(bruto, estado["task_id"])["arquivos"]
    except fluxo.plano_mod.PlanoInvalido as erro:
        raise ErroFluxo(f"plano inválido: {erro}") from erro
    fora = [a for a in fluxo.arquivos_do_diff(raiz, estado["base_sha"])
            if not any(fluxo.plano_mod.cobre(e, a) for e in entradas)]
    if fora:
        print(f"fora do plano ({len(fora)}):\n  " + "\n  ".join(repr(a)[1:-1] for a in fora[:20]))
    return not fora


def situacao_check(item):
    """pass, pending ou fail de um item do statusCheckRollup; só SUCCESS é pass."""
    tipo = item.get("__typename") if isinstance(item, dict) else None
    if tipo == "CheckRun" and isinstance(item.get("status"), str):
        if item["status"] != "COMPLETED":
            return "pending"
        return "pass" if item.get("conclusion") == "SUCCESS" else "fail"
    if tipo == "StatusContext" and isinstance(item.get("state"), str):
        if item["state"] in ("PENDING", "EXPECTED"):
            return "pending"
        return "pass" if item["state"] == "SUCCESS" else "fail"
    raise ErroFluxo("gh pr view: check em formato desconhecido")


def atrasado(raiz, head_pr, head):
    """O head do PR é ancestral do HEAD local: o push ainda não chegou ao PR."""
    if not isinstance(head_pr, str) or not fluxo.SHA_GIT.match(head_pr):
        return False
    try:
        fluxo.git(raiz, "merge-base", "--is-ancestor", head_pr, head)
    except ErroFluxo:
        return False
    return True


def gate_ci(ctx):
    raiz, head, base = ctx["raiz"], ctx["registro"]["head"], ctx["estado"]["base"]
    # Uma única consulta: head, base, estado e checks saem da mesma resposta (funciona no gh 2.46).
    argv = ["gh", "pr", "view", "--json", "number,headRefOid,baseRefName,state,statusCheckRollup"]
    codigo, saida, erro = fluxo.consultar_gh(raiz, *argv[1:])
    exigir(codigo == 0, f"gh pr view falhou: {erro[:300]}")
    pr = fluxo.ler_json(saida, "gh pr view")
    exigir(isinstance(pr, dict) and type(pr.get("number")) is int and isinstance(pr.get("baseRefName"), str)
           and isinstance(pr.get("statusCheckRollup"), list), "gh pr view: resposta inesperada")
    ctx["registro"].update(argv=argv, espera="interno", codigo_saida=codigo, pr_base=pr["baseRefName"],
                           saida_sha256=hashlib.sha256(saida).hexdigest())
    if pr["baseRefName"] != base or pr.get("state") != "OPEN":
        print(f"PR {pr['number']}: precisa estar OPEN com base {base}")
        return False
    if pr.get("headRefOid") != head:
        espera = atrasado(raiz, pr.get("headRefOid"), head)
        print(f"PR {pr['number']}: head diferente de {head[:12]}" + (" (atrasado)" if espera else ""))
        return None if espera else False
    checks = pr["statusCheckRollup"]
    situacoes = [situacao_check(c) for c in checks]
    ctx["mudancas"]["pr"] = pr["number"]
    exigidos = set(ctx["config"]["checks"])
    presentes = {c.get("name") for c in checks if c["__typename"] == "CheckRun"}
    print(f"PR {pr['number']}: {len(situacoes)} check(s) " + ", ".join(sorted(set(situacoes))))
    if "pending" in situacoes:
        return None
    if "fail" in situacoes:
        return False
    if exigidos - presentes:
        print("check exigido ausente: " + ", ".join(sorted(exigidos - presentes)))
        return None
    return True


def linha_unica(linhas, chave):
    achadas = [x for x in linhas if re.match(rf"\s*{chave}\s*:", x, re.IGNORECASE)]
    exigir(len(achadas) == 1, f"o relatório precisa de exatamente uma linha {chave}:")
    return achadas[0].rstrip()


def gate_parecer(ctx):
    estado, raiz, principal = ctx["estado"], ctx["raiz"], ctx["principal"]
    pedido = ctx["relatorio"]
    exigir(pedido, "parecer-sem-bloqueante exige --relatorio")
    caminho = Path(pedido) if os.path.isabs(pedido) else raiz / pedido
    exigir(".." not in caminho.parts, "relatório: caminho com ..")
    try:
        relativo = caminho.relative_to(principal)
        exigir(relativo.parts[:1] == (".contexto",), "relatório fora de <raiz principal>/.contexto/")
        bruto = fluxo.plano_mod.ler_bytes_projeto(principal, relativo)
        linhas = bruto.decode("utf-8").splitlines()
    except (OSError, ValueError) as erro:
        raise ErroFluxo(f"relatório inválido (arquivo regular, sem symlink, até 64 KB, sob "
                        f"{principal}/.contexto/): {erro}") from erro
    ficha = re.fullmatch(r"Ficha: tarefa=(\S+) agente=([a-z0-9-]+)(?:\s.*)?", linha_unica(linhas, "Ficha"))
    exigir(ficha and ficha[1] == estado["task_id"], "Ficha ausente, mal formada ou de outra tarefa")
    agente = ficha[2]
    etapa = fluxo.etapa_de(estado, ctx["registro"]["etapa"])
    autor = next(e["papel"] for e in estado["fluxo_def"]["etapas"] if e.get("autor"))
    exigir(agente in fluxo.papeis_da_etapa(etapa) and agente != autor,
           f"{agente} não é revisor desta etapa")
    exigir(linha_unica(linhas, "Commit") == f"Commit: {ctx['registro']['head']}",
           "Commit do relatório difere do HEAD (use o sha completo)")
    if ctx["config"].get("autoria_parecer", False):
        exigir(type(ctx["config"].get("autoria_parecer")) is bool,
               "gates.json: autoria_parecer deve ser booleano")
        assinaturas = [(i, linha) for i, linha in enumerate(linhas)
                       if re.match(r"\s*Autoria-SHA256\s*:", linha, re.IGNORECASE)]
        exigir(len(assinaturas) == 1 and assinaturas[0][0] == len(linhas) - 1
               and re.fullmatch(r"Autoria-SHA256: [0-9a-f]{64}", assinaturas[0][1]) is not None,
               "relatório sem hash de autoria válido")
        texto = bruto.decode("utf-8")
        match = re.search(r"\nAutoria-SHA256: ([0-9a-f]{64})\n?\Z", texto)
        exigir(match is not None, "relatório sem hash de autoria válido")
        digest = hashlib.sha256(texto[:match.start()].encode("utf-8")).hexdigest()
        exigir(digest == match.group(1), "hash de autoria do relatório não confere")
        recibo = {"task_id": estado["task_id"], "agent_type": agente,
                  "head": ctx["registro"]["head"], "sha256": digest}
        chave = hashlib.sha256(json.dumps(recibo, sort_keys=True).encode("utf-8")).hexdigest()
        pasta_recibos = principal / ".puck" / "estado" / "autoria-parecer" / "recibos"
        caminho_recibo = pasta_recibos / f"{chave}.json"
        componentes = [principal / ".puck", principal / ".puck" / "estado",
                       principal / ".puck" / "estado" / "autoria-parecer", pasta_recibos]
        for componente in componentes:
            exigir(not componente.is_symlink() and componente.is_dir(),
                   f"recibo de autoria ausente ou diretório inseguro ({componente.name})")
        exigir(all((componente.stat().st_mode & 0o777) == 0o700 for componente in componentes[2:]),
               "recibo de autoria em diretório com permissão insegura")
        exigir(not caminho_recibo.is_symlink() and caminho_recibo.is_file()
               and (caminho_recibo.stat().st_mode & 0o777) == 0o600
               and caminho_recibo.stat().st_nlink == 1 and caminho_recibo.stat().st_size <= 1024,
               "recibo de autoria ausente ou arquivo inseguro")
        try:
            registro_autoria = json.loads(caminho_recibo.read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeError) as erro:
            raise ErroFluxo("recibo de autoria inválido") from erro
        exigir(registro_autoria == recibo, "recibo de autoria incompatível com tarefa, papel ou commit")
    bloqueantes = re.fullmatch(r"Bloqueantes: ([0-9]{1,4})", linha_unica(linhas, "Bloqueantes"))
    exigir(bloqueantes, "linha Bloqueantes: <número> mal formada")
    arquivos = fluxo.arquivos_do_diff(raiz, estado["base_sha"])
    ctx["mudancas"]["nivel"] = fluxo.nivel_de(arquivos, estado["nivel"], ctx["politica"])
    ctx["registro"].update(espera="interno", revisor=agente, relatorio_sha256=hashlib.sha256(bruto).hexdigest())
    return int(bloqueantes[1]) == 0


# --- Gates documentais --------------------------------------------------------------------------------

def listar_problemas(titulo, itens):
    print(f"{titulo} ({len(itens)}):\n  " + "\n  ".join(repr(i)[1:-1] for i in itens[:20]))


def documento_permitido(caminho, modo):
    """Modo prd, planejamento ou arquitetura: o que cada fluxo documental pode alterar."""
    partes = caminho.split("/")
    nome = partes[-1].casefold()
    # Documento que uma ferramenta pode carregar como instrução não passa pelo fluxo documental.
    if (fluxo.plano_mod.sensivel(caminho) or any(p.startswith(".") for p in partes)
            or nome in INSTRUCOES_DE_AGENTE or nome.endswith((".override.md", ".local.md"))):
        return False
    if modo == "estabilizacao":
        return len(partes) == 3 and partes[:2] == ["docs", "estabilizacao"] and caminho.endswith(".json")
    if modo == "arquitetura":
        adr = len(partes) == 3 and partes[:2] == ["docs", "adr"] and caminho.endswith(".md")
        desenho = len(partes) >= 3 and partes[:2] == ["docs", "arquitetura"] and caminho.endswith(".md")
        return adr or desenho or caminho == RESTRICOES
    if caminho.startswith("docs/prd/") and caminho.endswith(".md"):
        return True
    card = len(partes) == 3 and partes[:2] == ["docs", "cards"] and caminho.endswith(".md")
    return modo == "planejamento" and (card or caminho == "docs/roadmap.md")


def escopo_documental(ctx, modo):
    """(merge-base, [(caminho, modo antigo, modo novo)]) ou None quando o diff não é só documento."""
    raiz = ctx["raiz"]
    ctx["registro"].update(espera="interno")
    origem = fluxo.git(raiz, "merge-base", ctx["estado"]["base_sha"], "HEAD").strip()
    partes = fluxo.git(raiz, "diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--ignore-submodules=none",
                       "--raw", "-z", f"{origem}..HEAD", "--").split("\0")
    mudancas = []
    for meta, caminho in zip(partes[::2], partes[1::2]):
        campos = meta.split()
        exigir(meta.startswith(":") and len(campos) == 5 and caminho, "git diff --raw: saída inesperada")
        mudancas.append((caminho, campos[0][1:], campos[1]))
    if len(mudancas) > LIMITE_DOCUMENTOS:
        print(f"diff com {len(mudancas)} arquivos; o máximo é {LIMITE_DOCUMENTOS}")
        return None
    fora = [c for c, _, novo in mudancas
            if novo not in (*REGULARES, REMOVIDO) or not documento_permitido(c, modo)]
    if fora:
        listar_problemas("fora do escopo documental", fora)
        return None
    return origem, mudancas


def alterados(mudancas, pasta):
    """Mudanças sob a pasta, sem os índices isentos de validação."""
    return [m for m in mudancas if m[0].startswith(pasta) and m[0] not in INDICES]


def validar_alvos(ctx, script, alvos):
    """Roda o validador instalado em todos os alvos; um registro resume todas as execuções."""
    registro = ctx["registro"]
    hashes, ultimo, reprovado = [], None, None
    for alvo in alvos:
        argv = [sys.executable, "-I", "-B", str(AQUI / script), "--raiz", str(ctx["raiz"]), *alvo]
        ok = comando(ctx, argv, 60)
        exigir(registro["codigo_saida"] in (0, 1), f"{script} terminou sem resultado; nada registrado")
        hashes.append(registro["saida_sha256"])
        ultimo = {c: registro[c] for c in ("argv", "codigo_saida", "log")}
        if not ok:
            reprovado = ultimo
    registro.update(reprovado or ultimo, espera="interno",
                    saida_sha256=hashlib.sha256("\n".join(hashes).encode("ascii")).hexdigest())
    return reprovado is None


def gate_prd(ctx):
    escopo = escopo_documental(ctx, "prd")
    if escopo is None:
        return False
    prds = alterados(escopo[1], "docs/prd/")
    removidos = [c for c, _, novo in prds if novo == REMOVIDO]
    if removidos:
        listar_problemas("PRD removido (remoção só no fluxo planejamento)", removidos)
        return False
    if not prds:
        print("nenhum PRD alterado em docs/prd/")
        return False
    return validar_alvos(ctx, "validar-prd.py", [[c] for c, _, _ in prds])


def gate_cards(ctx):
    escopo = escopo_documental(ctx, "planejamento")
    if escopo is None:
        return False
    cards = [c for c, _, novo in alterados(escopo[1], "docs/cards/") if novo != REMOVIDO]
    if not cards:
        print("nenhum card alterado em docs/cards/")
        return False
    return validar_alvos(ctx, "validar-card.py", [[c] for c in cards])


def prd_do_card(raiz, commit, caminho):
    """Valor da linha PRD: do card naquele commit; None se ausente, recusado ou não UTF-8."""
    try:
        conteudo = fluxo.git(raiz, "cat-file", "blob", f"{commit}:{caminho}")
    except ErroFluxo as erro:
        if isinstance(erro.__cause__, UnicodeError):
            return None
        raise
    return especificacao.prd_declarado(caminho, conteudo.removeprefix("﻿"))


def prds_a_conferir(ctx, origem, mudancas):
    """(PRDs do commit a conferir, problemas que reprovam antes de executar)."""
    raiz, head = ctx["raiz"], ctx["registro"]["head"]
    modos = {}
    for item in fluxo.git(raiz, "ls-tree", "-r", "-z", head, "--", "docs").split("\0"):
        if item:
            meta, _, caminho = item.partition("\t")
            modos[caminho] = meta.split(" ", 1)[0]
    if not any(c.startswith("docs/cards/") for c in modos):
        return [], ["docs/cards/ ausente no commit"]
    try:
        nomes = especificacao.listar(raiz, "docs/cards")
    except especificacao.ErroEntrada as erro:
        raise ErroFluxo(f"docs/cards: {erro}") from erro
    # O validador lê o disco: card fora do commit (ignorado) não pode cobrir requisito.
    problemas = [f"docs/cards/{n}: card fora do commit" for n in nomes
                 if n.startswith("T-") and n.endswith(".md") and modos.get(f"docs/cards/{n}") not in REGULARES]
    conjunto = {c for c, _, _ in alterados(mudancas, "docs/prd/")}
    for caminho, antes, depois in alterados(mudancas, "docs/cards/"):
        if depois != REMOVIDO:
            prd = prd_do_card(raiz, head, caminho)
            if prd and prd.startswith("docs/prd/") and prd.endswith(".md"):
                conjunto.add(prd)
            else:
                problemas.append(f"{caminho}: exige uma linha 'PRD:' com arquivo .md sob docs/prd/")
        if antes in REGULARES:
            prd = prd_do_card(raiz, origem, caminho)
            if prd and prd.startswith("docs/prd/"):
                conjunto.add(prd)
    ausentes = conjunto - set(modos)
    if ausentes:
        for caminho, _, _ in alterados([(c, None, None) for c in modos], "docs/cards/"):
            if caminho.count("/") == 2 and caminho.endswith(".md"):
                prd = prd_do_card(raiz, head, caminho)
                if prd in ausentes:
                    problemas.append(f"{caminho}: aponta para PRD ausente no commit: {prd}")
    presentes = sorted(conjunto - ausentes)
    problemas += [f"{p}: PRD não é arquivo regular" for p in presentes if modos[p] not in REGULARES]
    if not problemas and not presentes:
        problemas = ["nenhum PRD a conferir"]
    return presentes, problemas


def gate_rastreabilidade(ctx):
    escopo = escopo_documental(ctx, "planejamento")
    if escopo is None:
        return False
    prds, problemas = prds_a_conferir(ctx, *escopo)
    if problemas:
        listar_problemas("rastreabilidade não conferida", problemas)
        return False
    return validar_alvos(ctx, "verificar-rastreabilidade.py",
                         [["--prd", p, "--cards", "docs/cards"] for p in prds])


# --- Fluxo arquitetura --------------------------------------------------------------------------------

def gate_fronteiras(ctx):
    """Verificador instalado (nunca a cópia do PR): 0 no repositório e 1 com --semear; 2 é erro."""
    if escopo_documental(ctx, "arquitetura") is None:
        return False
    raiz, head, registro = ctx["raiz"], ctx["registro"]["head"], ctx["registro"]
    if not fluxo.existe_no_commit(raiz, head, RESTRICOES):
        print(f"{RESTRICOES} ausente no commit")
        return False
    if not fluxo.existe_no_commit(raiz, head, CI_RAPIDA):
        print(f"{CI_RAPIDA} ausente no commit; aplique o template de CI")
        return False
    if "verificar-arquitetura.py" not in fluxo.git(raiz, "cat-file", "blob", f"{head}:{CI_RAPIDA}"):
        print(f"{CI_RAPIDA} sem o passo verificar-arquitetura.py; aplique o template de CI")
        return False
    base = [sys.executable, "-I", "-B", str(AQUI / "verificar-arquitetura.py"), "--raiz", str(raiz)]
    hashes, ultimo, reprovado = [], None, None
    for extra, esperado in (([], 0), (["--semear"], 1)):
        comando(ctx, base + extra, 120)
        # comando() aceita qualquer código; aqui só 0 e 1 são resultado, 2 é erro sem registro.
        exigir(registro["codigo_saida"] in (0, 1), "verificar-arquitetura terminou com erro; nada registrado")
        hashes.append(registro["saida_sha256"])
        ultimo = {c: registro[c] for c in ("argv", "codigo_saida", "log")}
        if registro["codigo_saida"] != esperado and reprovado is None:
            reprovado = ultimo
    registro.update(reprovado or ultimo, espera="interno",
                    saida_sha256=hashlib.sha256("\n".join(hashes).encode("ascii")).hexdigest())
    return reprovado is None


def status_do_adr(texto):
    """Valor de `status:` no frontmatter do topo; None sem frontmatter ou sem a chave."""
    linhas = texto.removeprefix("﻿").splitlines()
    if not linhas or linhas[0].strip() != "---":
        return None
    for linha in linhas[1:]:
        if linha.strip() == "---":
            return None
        achado = re.fullmatch(r"status\s*:\s*['\"]?([\w-]+)['\"]?\s*", linha)
        if achado:
            return achado[1].casefold()
    return None


def gate_adr(ctx):
    """ADR alterado com status aceita e confirmação digitada pelo dono no terminal; sem TTY é erro (2)."""
    escopo = escopo_documental(ctx, "arquitetura")
    if escopo is None:
        return False
    raiz, head = ctx["raiz"], ctx["registro"]["head"]
    adrs = [c for c, _, novo in escopo[1]
            if c.startswith("docs/adr/") and c != "docs/adr/README.md" and novo != REMOVIDO]
    if not adrs:
        print("nenhum ADR alterado em docs/adr/")
        return False
    conteudos = {c: fluxo.git(raiz, "cat-file", "blob", f"{head}:{c}") for c in sorted(adrs)}
    situacao = {c: status_do_adr(t) for c, t in conteudos.items()}
    sem_decisao = [f"{c}: status {s or 'ausente'}" for c, s in situacao.items() if s in (None, "proposta")]
    if sem_decisao:
        listar_problemas("ADR sem decisão do dono", sem_decisao)
        return False
    if "aceita" not in situacao.values():
        print("nenhum ADR alterado com status: aceita")
        return False
    linhas = [f"{c} {hashlib.sha256(t.encode('utf-8')).hexdigest()} {situacao[c]}" for c, t in conteudos.items()]
    print(f"ADRs a aceitar ({len(linhas)}; caminho, sha256, status):\n  "
          + "\n  ".join(repr(x)[1:-1] for x in linhas))
    fluxo.confirmar_no_terminal(ctx["estado"]["task_id"])  # sem TTY ou resposta errada: Recusa, saída 2
    ctx["registro"].update(relatorio_sha256=hashlib.sha256("\n".join(linhas).encode("utf-8")).hexdigest())
    return True


def gate_estabilizacao(ctx, etapa="aceitar"):
    """v1.15.0 fatia 4 (rascunho): relatório de estabilização da versão, conferido pelo validador instalado.
    Etapas separadas: cada gate exige as seções do relatório até a própria etapa."""
    escopo = escopo_documental(ctx, "estabilizacao")
    if escopo is None:
        return False
    relatorios = [c for c, _, novo in escopo[1] if c.startswith("docs/estabilizacao/") and novo != REMOVIDO]
    if not relatorios:
        print("nenhum relatório alterado em docs/estabilizacao/")
        return False
    return validar_alvos(ctx, "validar-estabilizacao.py", [[c, "--etapa", etapa] for c in sorted(relatorios)])


INTERNOS = {"plano-valido": gate_plano, "escopo-do-plano": gate_escopo, "ci-rapida": gate_ci,
            "parecer-sem-bloqueante": gate_parecer, "prd-valido": gate_prd, "cards-validos": gate_cards,
            "rastreabilidade": gate_rastreabilidade, "fronteiras": gate_fronteiras, "adr-aceito": gate_adr,
            "estabilizacao-preparada": lambda ctx: gate_estabilizacao(ctx, "preparar"),
            "estabilizacao-e2e": lambda ctx: gate_estabilizacao(ctx, "e2e"),
            "estabilizacao-pentest": lambda ctx: gate_estabilizacao(ctx, "pentest"),
            "estabilizacao-aceita": gate_estabilizacao}


def registrar(args):
    raiz, principal = fluxo.raizes()
    with fluxo.trava(principal) as pasta:
        estado = fluxo.carregar(pasta, args.task)
    gate = args.gate
    exigir(estado["status"] == "em_andamento", f"tarefa em {estado['status']}: gate recusado")
    exigir(fluxo.branch_atual(raiz) == estado["branch"], f"a tarefa é da branch {estado['branch']}")
    config, politica = fluxo.configuracao(raiz, estado)
    dona = next((e["id"] for e in estado["fluxo_def"]["etapas"]
                 if gate in dict(fluxo.gates_da_etapa(estado, config, e["id"]))), None)
    exigir(dona, f"gate desconhecido neste fluxo: {gate}")
    exigir(fluxo.posicao(estado, dona) <= fluxo.posicao(estado, estado["etapa_atual"]),
           f"gate da etapa futura {dona}")
    exigir(gate != "plano-valido" or estado["etapa_atual"] == dona, "plano-valido só durante refinar")
    exigir(not args.relatorio or gate == "parecer-sem-bloqueante", "--relatorio só vale para o parecer")

    fluxo.exigir_arvore_limpa(raiz, "antes do gate")
    head, arvore = fluxo.cabeca(raiz)
    registro = dict.fromkeys(fluxo.CAMPOS_GATE)
    registro.update(gate=gate, etapa=dona, head=head, arvore=arvore, inicio=fluxo.agora())
    ctx = {"raiz": raiz, "principal": principal, "pasta": pasta, "estado": estado, "gate": gate,
           "registro": registro, "mudancas": {}, "politica": politica, "config": config,
           "relatorio": args.relatorio}
    if gate in INTERNOS:
        ok = INTERNOS[gate](ctx)
    else:
        extra = next((x for x in config["extras"].get(dona, []) if x["id"] == gate), None)
        alvo = extra or config["testes"]
        if gate == "testes-falham-antes" and extra is None:
            ok = gate_vermelho(ctx, config["testes"])
        else:
            espera = "nao-zero" if gate == "testes-falham-antes" else "zero"
            ok = comando(ctx, alvo["argv"], alvo["timeout_s"], espera)
    fluxo.exigir_arvore_limpa(raiz, "depois do gate")
    exigir(fluxo.cabeca(raiz) == (head, arvore), "HEAD mudou durante o gate; nada registrado")
    registro.update(ok=ok is True, pendente=ok is None, fim=fluxo.agora())

    # A trava não fica presa durante o comando; o estado é relido e precisa estar na mesma situação.
    with fluxo.trava(principal) as pasta:
        atual = fluxo.carregar(pasta, args.task)
        exigir(all(atual[c] == estado[c] for c in ("status", "etapa_atual", "plano_sha256", "branch")),
               "o estado mudou durante o gate; nada registrado")
        atual.update(ctx["mudancas"])
        atual["gates"].append(registro)
        codigo = 3 if ok is None else 0 if ok else 1
        if codigo == 1:
            atual["tentativas"][dona] = atual["tentativas"].get(dona, 0) + 1
            if atual["tentativas"][dona] >= fluxo.limite(atual, dona):
                atual["status"] = "needs_decision"
        elif codigo == 0 and gate == "parecer-sem-bloqueante":
            falta = fluxo.pendencia_parecer(atual, config, head)
            if falta:
                print(falta)
                codigo = 3
        fluxo.gravar(pasta, atual)
        fluxo.emitir(principal, atual, "gate", etapa=dona, gate=gate, head=head,
                     gate_resultado=fluxo.resultado_do_gate(registro), papel=registro["revisor"])
    print(f"{gate}: " + {0: "ok", 1: "reprovado", 3: "pendente"}[codigo])
    if atual["status"] == "needs_decision":
        print(f"needs_decision: o dono decide com `fluxo.py decidir --task {args.task}`")
    return codigo


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--task", required=True)
    parser.add_argument("gate")
    parser.add_argument("--relatorio", help="Parecer do revisor, sob <raiz principal>/.contexto/.")
    args = parser.parse_args(argv)
    try:
        return registrar(args)
    except Exception as erro:  # inclui recusa: sem registro e sem tentativa
        print(f"erro: {erro}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
