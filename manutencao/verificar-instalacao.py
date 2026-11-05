#!/usr/bin/env python3
"""Compara agents/ do repositório com ~/.agents (instalação) e aponta divergências.

Aplica a mesma troca __HOME__ -> $HOME do instalar.sh. Ignora .git, __pycache__ e .puck-repo.
Skills instaladas pelo ai-memory (EXTERNAS) não são do repositório. Só leitura; sai com 1 se houver divergência.
"""
import argparse, sys
from pathlib import Path

EXTERNAS = {"skills/ai-memory-learning-maintenance", "skills/ai-memory-messaging", "skills/ai-memory-routing-install"}
IGNORAR = {".git", "__pycache__", ".puck-repo"}


def arquivos(raiz: Path) -> dict[str, Path]:
    out = {}
    for p in raiz.rglob("*"):
        rel = p.relative_to(raiz)
        if p.is_file() and not (set(rel.parts) & IGNORAR):
            out[rel.as_posix()] = p
    return out


def externo(rel: str) -> bool:
    return any(rel == e or rel.startswith(e + "/") for e in EXTERNAS)


def comparar(repo: Path, inst: Path, home: str) -> list[str]:
    a, b = arquivos(repo), arquivos(inst)
    probs = []
    for rel in sorted(a):
        if rel not in b:
            probs.append(f"não instalado: {rel}")
            continue
        x, y = a[rel].read_bytes(), b[rel].read_bytes()
        if x != y and x.replace(b"__HOME__", home.encode()) != y:
            probs.append(f"diverge: {rel}")
    probs += [f"só na instalação: {rel}" for rel in sorted(set(b) - set(a)) if not externo(rel)]
    return probs


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1] / "agents")
    ap.add_argument("--instalacao", type=Path, default=Path.home() / ".agents")
    ap.add_argument("--home", default=str(Path.home()))
    a = ap.parse_args()
    probs = comparar(a.repo, a.instalacao, a.home)
    print("\n".join(probs) if probs else "Instalação em dia com o repositório.")
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
