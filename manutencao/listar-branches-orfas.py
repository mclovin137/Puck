#!/usr/bin/env python3
"""Lista branches órfãs do GitHub (INC-02, higiene de branches). Só lista: não apaga nada.

Órfã = já mesclada em `dev` ou `main` (a branch está atrás ou igual a uma delas, ou o PR dela foi
mesclado, o que cobre squash), sem PR aberto, sem
apontar para o commit de uma tag e com o último commit mais antigo que --dias. São sempre preservadas
`main`, `dev` e branches com PR aberto. Data desconhecida não conta como antiga.

Uso: python3 manutencao/listar-branches-orfas.py --repo dono/repo [--dias 30] [--json]
Requer `gh` autenticado com leitura do repositório. A remoção, se o dono quiser, é um passo à parte,
manual, com autorização explícita a cada vez.
Códigos: 0 lista gerada; 1 falha ao consultar o GitHub; 2 erro de uso.
"""

import argparse
import datetime
import json
import re
import subprocess
import sys

PROTEGIDAS = ("main", "dev")
REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")


class FalhaGitHub(Exception):
    pass


def agora():
    return datetime.datetime.now(datetime.timezone.utc)


def gh(args):
    """Chamada de leitura ao `gh api`; devolve as linhas JSON da saída."""
    resultado = subprocess.run(["gh", "api", *args], capture_output=True, text=True, timeout=120)
    if resultado.returncode != 0:
        raise FalhaGitHub(resultado.stderr.strip()[:300])
    return [json.loads(linha) for linha in resultado.stdout.splitlines() if linha.strip()]


def mesclada(repo, nome):
    for base in PROTEGIDAS:
        status = gh([f"repos/{repo}/compare/{base}...{nome}", "--jq", "{status: .status}"])[0]["status"]
        if status in ("behind", "identical"):
            return True
    return False


def coletar(repo):
    branches = gh([f"repos/{repo}/branches", "--paginate", "--jq", ".[] | {nome: .name, sha: .commit.sha}"])
    abertos = {p["ref"] for p in gh([f"repos/{repo}/pulls?state=open", "--paginate", "--jq",
                                     ".[] | {ref: .head.ref}"])}
    tags = {t["sha"] for t in gh([f"repos/{repo}/tags", "--paginate", "--jq", ".[] | {sha: .commit.sha}"])}
    pr_mesclado = {p["ref"] for p in gh([f"repos/{repo}/pulls?state=closed", "--paginate", "--jq",
                                         ".[] | {ref: .head.ref, mesclado: (.merged_at != null)}"])
                   if p["mesclado"]}
    mescladas = set()
    for b in branches:
        if b["nome"] in PROTEGIDAS or b["nome"] in abertos:
            continue
        if b["nome"] in pr_mesclado or mesclada(repo, b["nome"]):
            mescladas.add(b["nome"])
            data = gh([f"repos/{repo}/commits/{b['sha']}", "--jq", "{data: .commit.committer.date}"])[0]["data"]
            b["data"] = data
    for b in branches:
        b.setdefault("data", None)
    return branches, abertos, mescladas, tags


def idade_dias(data, hoje):
    if not data:
        return None
    return (hoje - datetime.datetime.fromisoformat(data.replace("Z", "+00:00"))).days


def classificar(branches, abertos, mescladas, tags, hoje, dias):
    orfas, preservadas = [], []
    for b in sorted(branches, key=lambda item: item["nome"]):
        idade = idade_dias(b.get("data"), hoje)
        if b["nome"] in PROTEGIDAS:
            motivo = "protegida"
        elif b["nome"] in abertos:
            motivo = "pr_aberto"
        elif b["sha"] in tags:
            motivo = "aponta_para_tag"
        elif b["nome"] not in mescladas:
            motivo = "nao_mesclada"
        elif idade is None:
            motivo = "data_desconhecida"
        elif idade < dias:
            motivo = "recente"
        else:
            orfas.append({"nome": b["nome"], "idade_dias": idade})
            continue
        preservadas.append({"nome": b["nome"], "motivo": motivo, "idade_dias": idade})
    return {"total": len(branches), "dias_minimos": dias, "orfas": orfas, "preservadas": preservadas}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                     allow_abbrev=False)
    parser.add_argument("--repo", required=True, help="dono/repositório")
    parser.add_argument("--dias", type=int, default=30, help="idade mínima do último commit (padrão 30)")
    parser.add_argument("--json", action="store_true", help="saída em JSON")
    args = parser.parse_args(argv)
    if not REPO.match(args.repo) or args.dias < 0:
        parser.error("--repo deve ser dono/repositório e --dias, não negativo")
    try:
        branches, abertos, mescladas, tags = coletar(args.repo)
    except (FalhaGitHub, OSError, subprocess.TimeoutExpired, ValueError, KeyError, IndexError) as erro:
        sys.stderr.write(f"falha ao consultar o GitHub: {erro}\n")
        return 1
    resultado = classificar(branches, abertos, mescladas, tags, agora(), args.dias)
    if args.json:
        sys.stdout.write(json.dumps(resultado, ensure_ascii=False, indent=2) + "\n")
        return 0
    sys.stdout.write(f"{len(resultado['orfas'])} órfã(s) de {resultado['total']} branches "
                     f"(mescladas em dev ou main, sem PR aberto, sem tag, {args.dias}+ dias). Nada foi apagado.\n")
    for b in resultado["orfas"]:
        sys.stdout.write(f"  {b['nome']}  ({b['idade_dias']} dias)\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
