#!/usr/bin/env python3
"""Lista branches órfãs do GitHub (INC-02, higiene de branches). Só lista: não apaga nada.

Órfã = já mesclada em `main`, `master` ou `dev` (a branch está atrás ou igual a uma delas, ou o PR dela
no mesmo repositório, com o mesmo SHA e base protegida, foi mesclado, o que cobre squash), sem PR aberto,
sem proteção de branch, sem apontar para o commit de uma tag e com o último commit mais antigo que --dias.
São sempre preservadas `main`, `master`, `dev`, branches protegidas e branches com PR aberto. Data
desconhecida não conta como antiga.

Uso: python3 manutencao/listar-branches-orfas.py --repo dono/repo [--dias 30] [--json]
Requer `gh` autenticado com leitura do repositório. A remoção, se o dono quiser, é um passo à parte,
manual, com autorização explícita a cada vez.
Códigos: 0 lista gerada; 1 falha ao consultar o GitHub; 2 erro de uso.
"""

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import urllib.parse

PROTEGIDAS = ("main", "master", "dev")
REPO = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}\Z")
SHA = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


class FalhaGitHub(Exception):
    def __init__(self, mensagem, not_found=False):
        super().__init__(mensagem)
        self.not_found = not_found


def agora():
    return datetime.datetime.now(datetime.timezone.utc)


def validar_repo(repo):
    if not isinstance(repo, str) or not REPO.match(repo):
        return False
    dono, nome = repo.split("/", 1)
    return dono not in (".", "..") and nome not in (".", "..")


def validar_sha(sha):
    return isinstance(sha, str) and SHA.fullmatch(sha) is not None


def validar_nome_branch(nome):
    if not isinstance(nome, str) or not nome or "\0" in nome:
        return False
    partes = nome.split("/")
    if any(p in (".", "..") for p in partes):
        return False
    return not any(unicodedata.category(c) in ("Cc", "Cf") for c in nome)


def sanitizar_texto(texto):
    limpo = ANSI.sub("", str(texto))
    return "".join(c for c in limpo if unicodedata.category(c) not in ("Cc", "Cf"))


def gh(args):
    """Chamada de leitura ao `gh api`; devolve as linhas JSON da saída."""
    if not args or not isinstance(args[0], str):
        raise FalhaGitHub("endpoint ausente")
    endpoint, resto = args[0], list(args[1:])
    executavel = shutil.which("gh") or "gh"
    ambiente = {k: v for k, v in os.environ.items() if k not in ("GH_HOST", "GH_REPO")}
    resultado = subprocess.run(
        [executavel, "api", *resto, "--", endpoint],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, env=ambiente,
    )
    if resultado.returncode != 0:
        err = resultado.stderr.strip()[:300]
        not_found = "404" in err or "Not Found" in err
        raise FalhaGitHub(err, not_found=not_found)
    return [json.loads(linha) for linha in resultado.stdout.splitlines() if linha.strip()]


def mesclada(repo, nome, bases_existentes):
    if not validar_nome_branch(nome):
        return False
    nome_q = urllib.parse.quote(nome, safe="/")
    for base in bases_existentes:
        base_q = urllib.parse.quote(base, safe="/")
        try:
            itens = gh([f"repos/{repo}/compare/{base_q}...{nome_q}", "--jq", "{status: .status}"])
        except FalhaGitHub as erro:
            if erro.not_found:
                continue
            raise
        if itens and itens[0].get("status") in ("behind", "identical"):
            return True
    return False


def coletar(repo):
    branches = gh([f"repos/{repo}/branches?per_page=100", "--paginate", "--jq",
                   ".[] | {nome: .name, sha: .commit.sha, protegida: (.protected // false)}"])
    abertos = {p["ref"] for p in gh([f"repos/{repo}/pulls?state=open&per_page=100", "--paginate", "--jq",
                                     ".[] | {ref: .head.ref}"])}
    tags = {t["sha"] for t in gh([f"repos/{repo}/tags?per_page=100", "--paginate", "--jq",
                                  ".[] | {sha: .commit.sha}"])}
    repo_cf = repo.casefold()
    pr_mesclado = {
        (p["ref"], p["sha"])
        for p in gh([f"repos/{repo}/pulls?state=closed&per_page=100", "--paginate", "--jq",
                     ".[] | {ref: .head.ref, sha: .head.sha, repo: (.head.repo.full_name // \"\"), "
                     "base: .base.ref, mesclado: (.merged_at != null)}"])
        if p.get("mesclado") and str(p.get("repo", "")).casefold() == repo_cf and p.get("base") in PROTEGIDAS
    }
    nomes_existentes = {b["nome"] for b in branches}
    bases_existentes = [base for base in PROTEGIDAS if base in nomes_existentes]
    mescladas = set()
    for b in branches:
        if (b["nome"] in PROTEGIDAS or b.get("protegida") or b["nome"] in abertos
                or b["sha"] in tags or not validar_sha(b.get("sha"))):
            continue
        if (b["nome"], b["sha"]) in pr_mesclado or mesclada(repo, b["nome"], bases_existentes):
            mescladas.add(b["nome"])
            itens = gh([f"repos/{repo}/commits/{b['sha']}", "--jq", "{data: .commit.committer.date}"])
            b["data"] = itens[0].get("data") if itens else None
    for b in branches:
        b.setdefault("data", None)
    return branches, abertos, mescladas, tags


def idade_dias(data, hoje):
    if not data or not isinstance(data, str):
        return None
    try:
        dt = datetime.datetime.fromisoformat(data.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return None
    return (hoje - dt).days


def classificar(branches, abertos, mescladas, tags, hoje, dias):
    orfas, preservadas = [], []
    for b in sorted(branches, key=lambda item: item["nome"]):
        idade = idade_dias(b.get("data"), hoje)
        if b["nome"] in PROTEGIDAS or b.get("protegida"):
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
    if not validar_repo(args.repo) or args.dias < 0:
        parser.error("--repo deve ser dono/repositório válido e --dias, não negativo")
    try:
        branches, abertos, mescladas, tags = coletar(args.repo)
    except (FalhaGitHub, OSError, subprocess.TimeoutExpired, ValueError, KeyError, IndexError, TypeError) as erro:
        sys.stderr.write(f"falha ao consultar o GitHub: {sanitizar_texto(erro)}\n")
        return 1
    resultado = classificar(branches, abertos, mescladas, tags, agora(), args.dias)
    if args.json:
        sys.stdout.write(json.dumps(resultado, ensure_ascii=False, indent=2) + "\n")
        return 0
    sys.stdout.write(f"{len(resultado['orfas'])} órfã(s) de {resultado['total']} branches "
                     f"(mescladas em main, master ou dev, sem PR aberto, sem tag, {args.dias}+ dias). "
                     "Nada foi apagado.\n")
    for b in resultado["orfas"]:
        sys.stdout.write(f"  {sanitizar_texto(b['nome'])}  ({b['idade_dias']} dias)\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
