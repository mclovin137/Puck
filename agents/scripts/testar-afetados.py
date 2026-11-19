#!/usr/bin/env python3
"""Escolhe os testes afetados pelo diff e, com --rodar, executa via testar-resumido (stdlib).

Uso: testar-afetados.py [--base origin/dev] [--rodar] [testar-resumido: --falhas --linhas --timeout]
Seleção: arquivo de teste alterado; test_<módulo>.py para módulo alterado; senão suíte inteira com aviso.
Só documentação/arquivos não-código: nenhum teste (saída 0)."""
import argparse
import importlib.util
import os
import re
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from docflow import git_seguro  # noqa: E402

TIMEOUT_GIT = 30
CONFIG_TESTE = {"pyproject.toml", "pytest.ini", "setup.cfg", "tox.ini", "conftest.py"}
IGNORADOS = {".md", ".txt", ".rst", ".svg", ".png", ".jpg", ".gif", ".json", ".toml", ".yml", ".yaml", ".lock"}


def carregar_resumido():
    spec = importlib.util.spec_from_file_location("testar_resumido", AQUI / "testar-resumido.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def linhas_git(args, raiz):
    return [l for l in git_seguro(args, raiz, timeout=TIMEOUT_GIT).stdout.splitlines() if l]


def alterados(raiz, base):
    nomes = set(linhas_git(["diff", "--name-only", f"{base}...HEAD"], raiz))
    nomes |= set(linhas_git(["diff", "--name-only", "HEAD"], raiz))
    nomes |= set(linhas_git(["ls-files", "--others", "--exclude-standard"], raiz))
    return sorted(nomes)


def eh_teste(caminho):
    nome = Path(caminho).name
    return nome.endswith(".py") and (nome.startswith("test_") or nome.endswith("_test.py"))


def selecionar(raiz, arquivos):
    """Retorna (testes, sem_mapeamento): testes existentes e arquivos de código sem teste."""
    todos = [l for l in linhas_git(["ls-files", "--cached", "--others", "--exclude-standard"], raiz)
             if eh_teste(l)]
    por_nome = {}
    for t in todos:
        por_nome.setdefault(Path(t).name, []).append(t)
    testes, sem = set(), []
    for arq in arquivos:
        p = Path(arq)
        if arq.startswith("-") or p.name in CONFIG_TESTE:
            sem.append(arq)
            continue
        if p.suffix.lower() in IGNORADOS:
            continue
        if eh_teste(arq):
            if (raiz / arq).exists():
                testes.add(arq)
            continue
        modulo = re.sub(r"\W", "_", p.stem)
        achados = por_nome.get(f"test_{modulo}.py", []) + por_nome.get(f"{modulo}_test.py", [])
        if achados:
            testes.update(achados)
        else:
            sem.append(arq)
    return sorted(testes), sem


def comando_para(resumido, raiz, testes):
    base = resumido.comando_padrao(raiz)
    if base[-2:] == ["unittest", "discover"]:
        mods = [Path(t).with_suffix("").as_posix().replace("/", ".") for t in testes]
        return [sys.executable, "-m", "unittest", *mods]
    return [*base, "--", *testes]


def principal(argv=None, cwd=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--base", default="origin/dev", help="ref base do diff (origin/dev)")
    p.add_argument("--rodar", action="store_true", help="executa a seleção via testar-resumido")
    p.add_argument("--falhas", default="5")
    p.add_argument("--linhas", default="15")
    p.add_argument("--timeout", default="600")
    args = p.parse_args(argv)
    if args.base.startswith("-"):
        print("erro: --base inválida (não pode começar com '-')")
        return 2
    resumido = carregar_resumido()
    try:
        inicio = Path(cwd or os.getcwd())
        raiz = Path(git_seguro(["rev-parse", "--show-toplevel"], inicio, timeout=TIMEOUT_GIT).stdout.strip())
        arquivos = alterados(raiz, args.base)
    except Exception as e:  # git ausente, base inválida, timeout
        print(f"erro ao consultar o git: {type(e).__name__}; use testar-resumido para a suíte inteira")
        return 2
    testes, sem = selecionar(raiz, arquivos)
    print(f"alterados: {len(arquivos)} arquivo(s) contra {args.base} e árvore local")
    completa = bool(sem)
    if completa:
        print("AVISO: sem teste mapeado para: " + ", ".join(sem[:10]) + (" ..." if len(sem) > 10 else ""))
        print("seleção: suíte inteira (fallback)")
    elif testes:
        print("seleção:")
        for t in testes:
            print("  " + t)
    else:
        print("seleção: nenhum teste afetado (só documentação/arquivos não-código)")
        return 0
    if not args.rodar:
        return 0
    ext = ["--falhas", args.falhas, "--linhas", args.linhas, "--timeout", args.timeout]
    if completa:
        return resumido.principal(ext, cwd=raiz)
    return resumido.principal([*ext, "--", *comando_para(resumido, raiz, testes)], cwd=raiz)


if __name__ == "__main__":
    sys.exit(principal())
