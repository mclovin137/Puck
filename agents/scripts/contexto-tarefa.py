#!/usr/bin/env python3
"""Quadro temporário de contexto da tarefa (.contexto/<id>.md, não versionado).

Subcomandos: novo <id> | ler <id> | anotar <id> <secao> <texto> | encerrar <id>
A raiz é o repositório git do diretório atual (ou --raiz).
"""

import argparse
import datetime
import os
import re
import subprocess
import sys
from pathlib import Path

SECOES = [
    "Objetivo e aceite",
    "Decisões",
    "Arquivos",
    "Estado",
    "Donos",
    "Perguntas abertas",
    "Testes e CI",
    "Links",
]
LIMITE_LINHAS = 150
SEGREDOS = [
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----|-----BEGIN"),
]
ID_VALIDO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")


def raiz_repo(raiz):
    if raiz:
        return Path(raiz).resolve()
    try:
        saida = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        return Path(saida)
    except (subprocess.CalledProcessError, FileNotFoundError):
        return Path.cwd()


def caminho(raiz, tarefa):
    if not ID_VALIDO.match(tarefa):
        sys.exit(f"id inválido: {tarefa!r} (use letras, números, . _ -)")
    return raiz / ".contexto" / f"{tarefa}.md"


def checar_segredo(texto):
    for padrao in SEGREDOS:
        if padrao.search(texto):
            sys.exit("recusado: o texto parece conter segredo; remova antes de anotar")


def garantir_gitignore(raiz):
    arq = raiz / ".gitignore"
    atual = arq.read_text(encoding="utf-8") if arq.exists() else ""
    if any(l.strip() in (".contexto/", ".contexto") for l in atual.splitlines()):
        return
    sep = "" if not atual or atual.endswith("\n") else "\n"
    arq.write_text(atual + sep + ".contexto/\n", encoding="utf-8")


def novo(args):
    raiz = raiz_repo(args.raiz)
    arq = caminho(raiz, args.id)
    if arq.exists():
        sys.exit(f"já existe: {arq}")
    arq.parent.mkdir(parents=True, exist_ok=True)
    garantir_gitignore(raiz)
    corpo = f"# Tarefa {args.id}\n\n" + "".join(f"## {s}\n\n" for s in SECOES)
    arq.write_text(corpo, encoding="utf-8")
    print(arq)


def ler(args):
    arq = caminho(raiz_repo(args.raiz), args.id)
    if not arq.exists():
        sys.exit(f"não existe: {arq}")
    print(arq.read_text(encoding="utf-8"), end="")


def achar_secao(nome):
    baixo = nome.strip().lower()
    for s in SECOES:
        if s.lower() == baixo or s.lower().startswith(baixo):
            return s
    sys.exit(f"seção desconhecida: {nome!r}. Use: {', '.join(SECOES)}")


def anotar(args):
    arq = caminho(raiz_repo(args.raiz), args.id)
    if not arq.exists():
        sys.exit(f"não existe: {arq}; rode 'novo' antes")
    checar_segredo(args.texto)
    secao = achar_secao(args.secao)
    autor = args.autor or os.environ.get("USER", "desconhecido")
    data = datetime.date.today().isoformat()
    linhas = arq.read_text(encoding="utf-8").splitlines()
    texto = " ".join(args.texto.split())
    nova = f"- [{data} {autor}] {texto}"
    idx = linhas.index(f"## {secao}")
    fim = idx + 1
    while fim < len(linhas) and not linhas[fim].startswith("## "):
        fim += 1
    # insere após a última linha não vazia da seção
    pos = fim
    while pos > idx + 1 and not linhas[pos - 1].strip():
        pos -= 1
    linhas.insert(pos, nova)
    saida = "\n".join(linhas).rstrip("\n") + "\n"
    # garante linha em branco antes do próximo cabeçalho
    saida = re.sub(r"([^\n])\n(## )", r"\1\n\n\2", saida)
    arq.write_text(saida, encoding="utf-8")
    total = saida.count("\n")
    if total > LIMITE_LINHAS:
        print(f"aviso: quadro com {total} linhas (> {LIMITE_LINHAS}); comprima", file=sys.stderr)


def encerrar(args):
    arq = caminho(raiz_repo(args.raiz), args.id)
    if not arq.exists():
        sys.exit(f"não existe: {arq}")
    print(arq.read_text(encoding="utf-8"), end="")
    arq.unlink()
    print(
        "\n(quadro apagado; registre UM handoff/nota no ai-memory só com decisões duráveis)",
        file=sys.stderr,
    )


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--raiz", help="raiz do repositório (padrão: git toplevel)")
    sub = p.add_subparsers(dest="cmd", required=True)
    for nome, fn in (("novo", novo), ("ler", ler), ("encerrar", encerrar)):
        s = sub.add_parser(nome)
        s.add_argument("id")
        s.set_defaults(fn=fn)
    s = sub.add_parser("anotar")
    s.add_argument("id")
    s.add_argument("secao")
    s.add_argument("texto")
    s.add_argument("--autor")
    s.set_defaults(fn=anotar)
    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
