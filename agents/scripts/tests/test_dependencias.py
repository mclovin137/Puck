import importlib.util
import os
import re
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "agents/templates/ci/dependencias"
spec = importlib.util.spec_from_file_location("atualizar", BASE / "scripts/atualizar-dependencias.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class EstruturaTests(unittest.TestCase):
    def test_dependabot_modelo(self):
        for arq in (BASE / "dependabot.yml", ROOT / ".github/dependabot.yml"):
            t = arq.read_text()
            self.assertRegex(t, r"(?m)^\s+interval: daily")
            self.assertIn("github-actions", t)
            self.assertIn("chore(deps)", t)
        self.assertRegex((BASE / "dependabot.yml").read_text(), r"(?m)^\s+target-branch: dev$")

    def test_workflow_seguro(self):
        t = (BASE / "auditoria-dependencias.yml").read_text()
        self.assertRegex(t, r"(?m)^permissions:\s*\n\s+contents:\s*read\s*$")
        usos = re.findall(r"uses:\s*(\S+)", t)
        self.assertTrue(usos)
        for u in usos:
            self.assertRegex(u, r"@[0-9a-f]{40}$")
        self.assertEqual(t.count("persist-credentials: false"), t.count("actions/checkout@"))
        self.assertIn("workflow_dispatch", t)
        self.assertRegex(t, r'cron: "0 \d+ \* \* \*"')
        # escrita só no job corrigir
        self.assertEqual(len(re.findall(r"contents: write", t)), 1)
        self.assertLess(t.index("corrigir:"), t.index("contents: write"))

    def test_pip_audit_instalado_com_interpretador_isolado(self):
        t = (BASE / "auditoria-dependencias.yml").read_text()
        passo = t.split("- name: pip-audit", 1)[1].split("\n      - ", 1)[0]
        self.assertIn('python3 -I -m venv "$RUNNER_TEMP/pip-audit"', passo)
        self.assertIn('"$RUNNER_TEMP/pip-audit/bin/python" -I -m pip install', passo)
        self.assertIn('"$RUNNER_TEMP/pip-audit/bin/pip-audit" -r requirements.txt', passo)
        self.assertLess(passo.index("-m venv"), passo.index("-m pip install"))
        self.assertNotRegex(t, r"python3? -m ")
        self.assertNotRegex(passo, r"(?m)^\s+pip-audit ")

    def test_passo_pip_audit_usa_o_venv(self):
        """Executa o run: do passo com python3 falso que monta um venv falso; nada vai à rede."""
        t = (BASE / "auditoria-dependencias.yml").read_text()
        bloco = t.split("- name: pip-audit", 1)[1].split("\n      - ", 1)[0]
        script = "\n".join(l[10:] for l in bloco.split("run: |\n", 1)[1].splitlines())
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "proj"
            proj.mkdir()
            (proj / "requirements.txt").write_text("x==1\n")
            (Path(tmp) / "aud").mkdir()
            falsos = Path(tmp) / "bin-falso"
            falsos.mkdir()
            venv_falso = (
                '#!/bin/sh\necho "PYTHON3-FALSO $*"\n'
                '[ "$1 $2 $3" = "-I -m venv" ] || exit 1\n'
                'mkdir -p "$4/bin"\n'
                "printf '#!/bin/sh\\necho \"VENV-PYTHON $*\"\\n' > \"$4/bin/python\"\n"
                "printf '#!/bin/sh\\necho \"VENV-PIP-AUDIT $*\"\\n' > \"$4/bin/pip-audit\"\n"
                'chmod +x "$4/bin/python" "$4/bin/pip-audit"\n'
            )
            (falsos / "python3").write_text(venv_falso)
            (falsos / "pip-audit").write_text('#!/bin/sh\necho "PIP-AUDIT-DO-PATH"\nexit 9\n')
            for f in falsos.iterdir():
                f.chmod(0o755)
            env = dict(os.environ, RUNNER_TEMP=tmp, PATH=f"{falsos}{os.pathsep}{os.environ.get('PATH', '')}")
            r = subprocess.run(["bash", "-e", "-c", script], cwd=proj, env=env,
                               capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f"PYTHON3-FALSO -I -m venv {tmp}/pip-audit", r.stdout)
        self.assertIn(
            "VENV-PYTHON -I -m pip install --quiet --disable-pip-version-check "
            "--require-hashes --only-binary :all: -r scripts/ci/requirements-pip-audit.txt",
            r.stdout,
        )
        self.assertIn(f"VENV-PIP-AUDIT -r requirements.txt -f json -o {tmp}/aud/pip.json", r.stdout)
        self.assertNotIn("PIP-AUDIT-DO-PATH", r.stdout)

    def test_job_auditoria_sem_segredo_e_so_leitura(self):
        t = (BASE / "auditoria-dependencias.yml").read_text()
        auditoria = t.split("\n  auditoria:\n", 1)[1].split("\n  corrigir:\n", 1)[0]
        self.assertNotIn("secrets.", auditoria)
        self.assertRegex(auditoria, r"(?m)^    permissions:\s*\n      contents: read\s*$")
        self.assertNotRegex(auditoria, r":\s*write\b")


class BaseTests(unittest.TestCase):
    def test_escolha_da_base(self):
        self.assertEqual(mod.escolher_bases("critica"), ["dev", "main"])
        for s in ("moderada", "alta", "baixa"):
            self.assertEqual(mod.escolher_bases(s), ["dev"])
        self.assertEqual(mod.escolher_bases("critica", "d", "master"), ["d", "master"])

    def test_severidades(self):
        self.assertEqual(mod.severidade_npm({"metadata": {"vulnerabilities": {"high": 1, "critical": 0}}}), "alta")
        self.assertEqual(mod.severidade_npm({"metadata": {"vulnerabilities": {"critical": 2}}}), "critica")
        self.assertEqual(mod.severidade_pip([{"name": "x", "vulns": [{}]}]), "alta")
        self.assertEqual(mod.severidade_pip({"dependencies": [{"name": "x", "vulns": []}]}), "nenhuma")
        osv = {"results": [{"packages": [{"groups": [{"max_severity": "9.8"}]}]}]}
        self.assertEqual(mod.severidade_osv(osv), "critica")


def fake(dirp, nome, corpo):
    p = Path(dirp) / nome
    p.write_text("#!/bin/sh\n" + corpo)
    p.chmod(p.stat().st_mode | stat.S_IEXEC)


class AtualizarTests(unittest.TestCase):
    def preparar(self, com_gh=True, token=True):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(tmp)]))
        origin, work, binp = tmp / "o.git", tmp / "w", tmp / "bin"
        binp.mkdir()
        git = lambda *a, cwd=work: subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True)
        subprocess.run(["git", "init", "--bare", "-b", "dev", str(origin)], check=True, capture_output=True)
        subprocess.run(["git", "clone", str(origin), str(work)], check=True, capture_output=True)
        (work / "package-lock.json").write_text("{}\n")
        (work / "docs").mkdir()
        (work / "docs/lib.md").write_text("# lib\n")
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@t", HOME=str(tmp), PATH=f"{binp}:{os.environ['PATH']}")
        antigo = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(antigo)))
        os.environ.update(env)
        git("add", "-A")
        git("commit", "-m", "i")
        git("push", "origin", "dev")
        git("push", "origin", "dev:main")
        log = tmp / "gh.log"
        if com_gh:
            fake(binp, "gh", f'echo "$@" >> {log}\n[ "$1 $2" = "pr list" ] && echo "[]"\nexit 0\n')
        fake(binp, "npm", 'echo "{\\"fix\\": 1}" > package-lock.json\n')
        if token:
            os.environ["GH_TOKEN"] = "x"
        else:
            os.environ.pop("GH_TOKEN", None)
            os.environ.pop("GITHUB_TOKEN", None)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(work)
        return log

    def prs(self, log):
        return [l for l in log.read_text().splitlines() if l.startswith("pr create")]

    def test_critico_abre_dev_e_main(self):
        log = self.preparar()
        self.assertEqual(mod.main(["atualizar", "--severidade", "critica", "--data", "2026-01-01"]), 0)
        prs = self.prs(log)
        self.assertEqual(len(prs), 2)
        self.assertIn("--base dev", prs[0])
        self.assertIn("--base main", prs[1])
        self.assertIn("seguranca-critica", prs[1])
        self.assertIn("Última atualização", Path("docs/lib.md").read_text())

    def test_normal_so_dev(self):
        log = self.preparar()
        self.assertEqual(mod.main(["atualizar", "--severidade", "alta", "--data", "2026-01-01"]), 0)
        prs = self.prs(log)
        self.assertEqual(len(prs), 1)
        self.assertIn("--base dev", prs[0])

    def test_falha_fechada_sem_token_ou_gh(self):
        self.preparar(token=False)
        self.assertEqual(mod.main(["atualizar", "--severidade", "alta"]), 2)
        self.preparar(com_gh=False)
        os.environ["PATH"] = str(Path(os.environ["PATH"].split(":")[0])) + ":/usr/bin:/bin"
        if not any((Path(p) / "gh").exists() for p in os.environ["PATH"].split(":")):
            self.assertEqual(mod.main(["atualizar", "--severidade", "alta"]), 2)


if __name__ == "__main__":
    unittest.main()
