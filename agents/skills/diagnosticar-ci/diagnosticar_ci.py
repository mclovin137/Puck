#!/usr/bin/env python3
"""Resume falhas de GitHub Actions de um PR ou run usando o gh CLI."""
import argparse
import json
import re
import subprocess
import sys
import tempfile

# Só marcadores de falha de teste/build; logs de aplicação (WARN/Exception) são ruído.
PADROES = [
    r"^\s*\d+\) \[", r"^\s+Error: ", r"Timeout \d+ms exceeded",
    r"Tests run:.*(Failures|Errors): [1-9]", r"^\[ERROR\] (Tests|Failures|Errors|Failed|.*FAIL)", r"BUILD FAILURE",
    r"^FAILED ", r"^ FAIL ", r"^--- FAIL", r"AssertionError", r"##\[error\]", r"^\s+\d+ failed", r"✘ ",
]


def gh(*args: str) -> str:
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def runs_do_pr(pr: str, repo: list[str]) -> tuple[str, list[dict]]:
    dados = json.loads(gh("pr", "view", pr, "--json", "headRefOid,headRefName", *repo))
    runs = json.loads(gh("run", "list", "--branch", dados["headRefName"], "--limit", "30", "--json",
                         "databaseId,headSha,conclusion,name,createdAt,status", *repo))
    return dados["headRefOid"], runs


def resumir(log: str, contexto: int, ignorar: re.Pattern | None) -> list[str]:
    linhas = [re.sub(r"^\S+\t[^\t]*\t\S+Z ", "", l) for l in log.splitlines()]
    linhas = [re.sub(r"^\d{4}-\d\d-\d\dT[\d:.]+Z ", "", l) for l in linhas]
    alvo = re.compile("|".join(PADROES))
    marcadas = [i for i, l in enumerate(linhas) if alvo.search(l) and not (ignorar and ignorar.search(l))]
    saida, ultimo = [], -1
    for i in marcadas[-40:]:
        inicio = max(i - 2, ultimo + 1)
        fim = min(i + contexto, len(linhas))
        if inicio > ultimo + 1 and saida:
            saida.append("   ⋯")
        saida.extend(f"{n + 1:>6}: {linhas[n][:240]}" for n in range(inicio, fim) if n > ultimo)
        ultimo = fim - 1
    return saida[-400:]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("alvo")
    ap.add_argument("--repo")
    ap.add_argument("--contexto", type=int, default=25)
    ap.add_argument("--ignorar")
    a = ap.parse_args()
    repo = ["-R", a.repo] if a.repo else []
    ignorar = re.compile(a.ignorar) if a.ignorar else None
    if len(a.alvo) > 7:
        alvos = [{"databaseId": int(a.alvo)}]
    else:
        sha, runs = runs_do_pr(a.alvo, repo)
        do_head = [r for r in runs if r["headSha"] == sha]
        print(f"PR #{a.alvo} head {sha[:7]}: " + ", ".join(f"{r['name']}={r['conclusion'] or r['status']}" for r in do_head))
        alvos = [r for r in do_head if r["conclusion"] == "failure"]
        for r in alvos:
            verde = next((v for v in runs if v["name"] == r["name"] and v["conclusion"] == "success"), None)
            if verde:
                print(f"  última verde de '{r['name']}': run {verde['databaseId']} em {verde['headSha'][:7]} "
                      f"(compare: git diff {verde['headSha'][:7]} {sha[:7]} --stat)")
        if not alvos:
            print("Nenhuma run reprovada no head atual.")
            return
    for r in alvos:
        rid = str(r["databaseId"])
        jobs = json.loads(gh("run", "view", rid, "--json", "jobs,headSha,name", *repo))
        for job in jobs["jobs"]:
            if job["conclusion"] != "failure":
                continue
            passos = [s["name"] for s in job["steps"] if s["conclusion"] == "failure"]
            print(f"\n== run {rid} ({jobs['name']}, {jobs['headSha'][:7]}) job '{job['name']}' passos: {passos}")
            log = gh("api", f"repos/{a.repo or '{owner}/{repo}'}/actions/jobs/{job['databaseId']}/logs")
            with tempfile.NamedTemporaryFile("w", prefix=f"ci-{job['databaseId']}-", suffix=".log", delete=False) as f:
                f.write(log)
            print(f"   log completo: {f.name} ({log.count(chr(10))} linhas)")
            print("\n".join(resumir(log, a.contexto, ignorar)))


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as erro:
        sys.exit(f"gh falhou: {erro.stderr.strip()[:300]}")
