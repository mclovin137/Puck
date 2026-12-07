#!/usr/bin/env python3
"""Exercita o executor e o gate RF14 em um consumidor local descartável."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from textwrap import dedent


SCRIPTS = Path(__file__).resolve().parents[4] / "scripts"
DATASET = Path("evals/dataset.json")
EVIDENCIA = Path("evals/evidencia.json")
SKILL = Path("agents/skills/exemplo/SKILL.md")
CASO = {
    "id": "DOC-01",
    "owner": "tyrion",
    "skill": "exemplo",
    "prompt": "Qual é a cor indicada pela skill?",
    "expected": ["azul"],
    "forbidden": [],
    "critical_failures": [],
    "domain": "documentacao",
    "risk": "critico",
    "sources": [{"locator": SKILL.as_posix()}],
}
CLIENTE = """#!/usr/bin/env python3
import json
import os
import sys

entrada = json.load(sys.stdin)
modo = os.environ["PUCK_RF14_MODO"]
if "rubrica" in entrada:
    if modo == "incompleta":
        sys.exit(7)
    esperado, = entrada["rubrica"]["esperados"]
    resultado = json.dumps({"esperados": [entrada["resposta"] == esperado],
                            "proibidos": [], "criticas": []})
else:
    resultado = "vermelho" if modo == "falha_critica" else entrada["skill"].splitlines()[-1]
print(json.dumps({"type": "result", "subtype": "success", "is_error": False,
                  "result": resultado}))
"""


def rodar(repo, ambiente, *comando, esperado=0, diagnostico=None):
    processo = subprocess.run(
        comando, cwd=repo, env=ambiente, capture_output=True, encoding="utf-8", timeout=20,
    )
    saida = (processo.stdout + processo.stderr).strip()
    if processo.returncode != esperado or (diagnostico and diagnostico not in saida):
        raise RuntimeError(
            f"{Path(comando[0]).name}: saída {processo.returncode}, "
            f"esperada {esperado} ({diagnostico or 'sem diagnóstico exigido'}): {saida}"
        )
    return saida


def ensaiar(raiz):
    repo = raiz / "consumidor"
    repo.mkdir()
    cliente = raiz / "claude"
    cliente.write_text(CLIENTE, encoding="utf-8")
    cliente.chmod(0o700)
    ambiente = {
        "PATH": f"{raiz}{os.pathsep}{os.defpath}",
        "LC_ALL": "C.UTF-8",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
    }

    def git(*argumentos):
        return rodar(repo, ambiente, "git", *argumentos)

    def commit(mensagem):
        git("add", "--all")
        git("-c", "user.name=Ensaio RF14", "-c", "user.email=rf14@example.test",
            "commit", "-qm", mensagem)
        return git("rev-parse", "HEAD")

    def produzir(modo, codigo):
        return rodar(
            repo, ambiente | {"PUCK_RF14_MODO": modo},
            sys.executable, "-IB", str(SCRIPTS / "executar-evals.py"), str(DATASET),
            "--modelo", "sintetico-resposta", "--modelo-avaliador", "sintetico-avaliador",
            "--esforco", "low", "--max-chamadas", "4", "--executar", esperado=codigo,
        )

    git("init", "-q", "--template=", "--initial-branch=main")
    rodar(repo, ambiente, sys.executable, "-IB", str(SCRIPTS / "aplicar-template-projeto.py"),
          str(repo), "--versao", "v0.0.1", "--com-evals")
    workflow = (repo / ".github/workflows/evals.yml").read_text(encoding="utf-8")
    _, marcador, corpo = workflow.partition("        run: |\n")
    if not marcador:
        raise RuntimeError("passo Bash ausente no workflow instalado")
    passo = dedent(corpo)

    (repo / DATASET).parent.mkdir()
    (repo / DATASET).write_text(json.dumps({"schema_version": 1, "cases": [CASO]}),
                               encoding="utf-8")
    (repo / SKILL).parent.mkdir(parents=True)
    (repo / SKILL).write_text("# Cor de referência\nazul\n", encoding="utf-8")
    commit("Versão anterior")
    anterior = produzir("aprovada", 0)
    (repo / EVIDENCIA).write_text(anterior + "\n", encoding="utf-8")
    base = commit("Evidência anterior")

    git("switch", "-qc", "dev")
    (repo / SKILL).write_text("# Cor padrão\nazul\n", encoding="utf-8")
    candidato = commit("Candidato")
    cenarios = {}
    for nome, codigo, mensagem in (
        ("aprovada", 0, "DOC-01: 2/2 → 2/2"),
        ("falha_critica", 1, "Falha crítica em DOC-01"),
        ("incompleta", 2, "evidência incompleta"),
        ("outro_commit", 2, "commit da evidência difere do candidato"),
    ):
        git("switch", "-q", "--detach", candidato)
        if nome == "outro_commit":
            evidencia = json.dumps(json.loads(produzir("aprovada", 0)) | {"commit": base})
        else:
            evidencia = produzir(nome, codigo)
        (repo / EVIDENCIA).write_text(evidencia + "\n", encoding="utf-8")
        head = commit(f"Evidência: {nome}")
        saida = rodar(
            repo, ambiente | {"BASE_SHA": base}, "bash", "-eo", "pipefail", "-c", passo,
            esperado=codigo, diagnostico=mensagem,
        )
        cenarios[nome] = {"head": head, "gate": codigo, "diagnostico": saida}
    return {"origem": "cliente-sintetico", "base": base, "candidato": candidato,
            "cenarios": cenarios}


def main():
    try:
        with tempfile.TemporaryDirectory(prefix="puck-rf14-") as pasta:
            relatorio = ensaiar(Path(pasta).resolve())
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as erro:
        print(f"Ensaio RF14 interrompido: {erro}", file=sys.stderr)
        return 1
    print(json.dumps(relatorio, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
