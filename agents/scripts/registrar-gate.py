#!/usr/bin/env python3
"""Rodar um gate do fluxo e registrar o resultado. Não existe opção que informe o resultado.

Saída: 0 ok; 1 reprovado (soma uma tentativa na etapa dona do gate); 3 pendente;
2 erro ou pedido inválido, sem registro e sem tentativa.
"""

import argparse
import hashlib
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import fluxo  # noqa: E402
from fluxo import ErroFluxo, exigir  # noqa: E402

SEM_COMANDO = (126, 127)  # convenção de shell para "não executável" e "não encontrado"
TRECHO_FINAL = 64 * 1024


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
    bloqueantes = re.fullmatch(r"Bloqueantes: ([0-9]{1,4})", linha_unica(linhas, "Bloqueantes"))
    exigir(bloqueantes, "linha Bloqueantes: <número> mal formada")
    arquivos = fluxo.arquivos_do_diff(raiz, estado["base_sha"])
    ctx["mudancas"]["nivel"] = fluxo.nivel_de(arquivos, estado["nivel"], ctx["politica"])
    ctx["registro"].update(espera="interno", revisor=agente, relatorio_sha256=hashlib.sha256(bruto).hexdigest())
    return int(bloqueantes[1]) == 0


INTERNOS = {"plano-valido": gate_plano, "escopo-do-plano": gate_escopo, "ci-rapida": gate_ci,
            "parecer-sem-bloqueante": gate_parecer}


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
        ok = comando(ctx, alvo["argv"], alvo["timeout_s"],
                     "nao-zero" if gate == "testes-falham-antes" else "zero")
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
