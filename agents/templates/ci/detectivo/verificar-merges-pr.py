#!/usr/bin/env python3
"""Detecta commits em ramos protegidos por disciplina que não vieram de merge de PR.

Controle DETECTIVO portado do Puck IA (ADR 014, risco aceito F1-04): o plano Free do GitHub não
oferece branch protection nem rulesets em repositório privado. Este script não impede o push;
ele reprova, depois do fato, qualquer commit da cadeia de primeiro pai de `dev`/`main`
que não seja o `merge_commit_sha` de um PR mesclado com aquela base.

Instalado por `aplicar-template-projeto.py --com-detectivo` em `scripts/ci/verificar-merges-pr.py`
e chamado por `.github/workflows/historico-merges.yml` com `--config .github/merges-base.json`.

Entrada de PRs: JSON por linha, um objeto por PR mesclado, com `number`,
`merge_commit_sha` e `base` (nome do ramo), como gera:

    gh api --paginate "repos/OWNER/REPO/pulls?state=closed&per_page=100" \
      --jq '.[] | select(.merged_at != null) | {number, merge_commit_sha, base: .base.ref}'

Também reprova PR mesclado que deixou de ser ancestral do ramo (rebobinado à força) e
ramo com base configurada que sumiu. Merge por rebase com vários commits gera falso vermelho.

Saída: 0 sem violação; 1 com violação (ou base ausente/reescrita); 2 entrada inválida.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

SHA = re.compile(r"^[0-9a-f]{40}$")
RAMO = re.compile(r"^[A-Za-z0-9._/-]{1,100}$")


class EntradaInvalida(Exception):
    """Configuração ou lista de PRs malformada."""


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=False)


def carregar_config(caminho: Path) -> dict[str, str]:
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise EntradaInvalida(f"config ilegível: {exc}") from exc
    desde = dados.get("desde") if isinstance(dados, dict) else None
    if not isinstance(desde, dict) or not desde:
        raise EntradaInvalida("config precisa de objeto 'desde' com ramo -> sha")
    for ramo, sha in desde.items():
        if not isinstance(ramo, str) or not RAMO.match(ramo) or ".." in ramo:
            raise EntradaInvalida(f"ramo inválido na config: {ramo!r}")
        if not isinstance(sha, str) or not SHA.match(sha):
            raise EntradaInvalida(f"sha base inválido para {ramo}")
    return desde


def carregar_prs(caminho: Path) -> dict[str, set[str]]:
    """Retorna base -> conjunto de merge_commit_sha."""
    por_base: dict[str, set[str]] = {}
    try:
        linhas = caminho.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise EntradaInvalida(f"lista de PRs ilegível: {exc}") from exc
    for n, linha in enumerate(linhas, 1):
        if not linha.strip():
            continue
        try:
            pr = json.loads(linha)
        except ValueError as exc:
            raise EntradaInvalida(f"linha {n}: JSON inválido") from exc
        if not isinstance(pr, dict):
            raise EntradaInvalida(f"linha {n}: esperado objeto")
        numero, sha, base = pr.get("number"), pr.get("merge_commit_sha"), pr.get("base")
        if type(numero) is not int or numero < 1:
            raise EntradaInvalida(f"linha {n}: number inválido")
        if not isinstance(sha, str) or not SHA.match(sha):
            raise EntradaInvalida(f"linha {n}: merge_commit_sha inválido")
        if not isinstance(base, str) or not RAMO.match(base):
            raise EntradaInvalida(f"linha {n}: base inválida")
        por_base.setdefault(base, set()).add(sha)
    return por_base


def verificar_ramo(repo: Path, ramo: str, ref: str, desde: str, merges: set[str]) -> dict:
    existe = _git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    if existe.returncode != 0:
        return {"ramo": ramo, "status": "ramo_ausente", "violacoes": [],
                "detalhe": "ramo com base configurada não existe (apagado?)"}
    if _git(repo, "cat-file", "-e", f"{desde}^{{commit}}").returncode != 0:
        return {"ramo": ramo, "status": "base_ausente", "violacoes": [], "detalhe": f"commit base {desde} não existe"}
    if _git(repo, "merge-base", "--is-ancestor", desde, ref).returncode != 0:
        return {"ramo": ramo, "status": "historico_reescrito", "violacoes": [],
                "detalhe": f"base {desde} não é ancestral de {ref}"}
    lista = _git(repo, "rev-list", "--first-parent", "--format=%H%x09%an%x09%s", "--no-commit-header",
                 f"{desde}..{ref}")
    if lista.returncode != 0:
        raise EntradaInvalida(f"git rev-list falhou para {ref}: {lista.stderr.strip()}")
    violacoes = []
    total = 0
    for linha in lista.stdout.splitlines():
        sha, autor, assunto = (linha.split("\t", 2) + ["", ""])[:3]
        total += 1
        if sha not in merges:
            violacoes.append({"sha": sha, "autor": autor, "assunto": assunto})
    # PR mesclado com esta base que deixou de ser ancestral = ramo rebobinado/forçado.
    for sha in sorted(merges):
        if _git(repo, "merge-base", "--is-ancestor", sha, ref).returncode != 0:
            violacoes.append({"sha": sha, "autor": "-", "assunto": "merge de PR perdido (ramo rebobinado ou forçado)"})
    return {"ramo": ramo, "status": "violacao" if violacoes else "ok", "commits": total, "violacoes": violacoes}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, required=True, help="JSON com {'desde': {ramo: sha}}")
    parser.add_argument("--prs", type=Path, required=True, help="JSON por linha dos PRs mesclados")
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--remoto", default="origin", help="prefixo das referências (vazio = ramos locais)")
    parser.add_argument("--exigir", action="append", default=[], metavar="RAMO",
                        help="ramo que, se existir, precisa ter base na config (repetível)")
    args = parser.parse_args(argv)
    try:
        desde = carregar_config(args.config)
        prs = carregar_prs(args.prs)
        resultados = []
        for ramo, base in desde.items():
            ref = f"refs/remotes/{args.remoto}/{ramo}" if args.remoto else f"refs/heads/{ramo}"
            resultados.append(verificar_ramo(args.repo, ramo, ref, base, prs.get(ramo, set())))
        for ramo in args.exigir:
            if ramo in desde:
                continue
            ref = f"refs/remotes/{args.remoto}/{ramo}" if args.remoto else f"refs/heads/{ramo}"
            if _git(args.repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").returncode == 0:
                resultados.append({"ramo": ramo, "status": "sem_base", "violacoes": [],
                                   "detalhe": "ramo existe sem commit base na config"})
            else:
                resultados.append({"ramo": ramo, "status": "ausente", "violacoes": []})
    except EntradaInvalida as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 2
    falhou = False
    for r in resultados:
        extra = f" ({r['commits']} commits)" if "commits" in r else ""
        print(f"{r['ramo']}: {r['status']}{extra}" + (f" — {r['detalhe']}" if r.get("detalhe") else ""))
        for v in r["violacoes"]:
            print(f"  FORA DE PR: {v['sha']} {v['autor']}: {v['assunto']}")
        falhou |= r["status"] in {"violacao", "base_ausente", "historico_reescrito", "sem_base", "ramo_ausente"}
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
