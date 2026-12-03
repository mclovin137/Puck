"""Testes offline do controle detectivo (commit fora de merge de PR), portado do Puck IA@101ca1d (ADR 014)."""
import importlib.util
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DETECTIVO = ROOT / "agents/templates/ci/detectivo"
SCRIPT = DETECTIVO / "verificar-merges-pr.py"
WORKFLOW = DETECTIVO / "historico-merges.yml"

# Git isolado da configuração do usuário (hooks, assinatura, init.defaultBranch).
_ENV = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}

_vm = None


def carregar():
    global _vm
    if _vm is None:
        spec = importlib.util.spec_from_file_location("verificar_merges_pr", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _vm = mod
    return _vm


def git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *args],
        check=True, capture_output=True, text=True, env={**os.environ, **_ENV},
    ).stdout.strip()


class MergesPrTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(SCRIPT.is_file(), f"script ausente: {SCRIPT}")
        self.vm = carregar()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.repo = self.dir / "r"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "dev")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "raiz")
        self.base = git(self.repo, "rev-parse", "HEAD")
        self.prs = []

    def pr(self, numero, ramo="feat"):
        """Simula PR: ramo com commit, merge --no-ff em dev; registra merge_commit_sha."""
        git(self.repo, "switch", "-q", "-c", f"{ramo}{numero}", "dev")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", f"trabalho {numero}")
        git(self.repo, "switch", "-q", "dev")
        git(self.repo, "merge", "-q", "--no-ff", "-m", f"Merge pull request #{numero}", f"{ramo}{numero}")
        sha = git(self.repo, "rev-parse", "HEAD")
        self.prs.append({"number": numero, "merge_commit_sha": sha, "base": "dev"})
        return sha

    def rodar(self, desde=None, exigir=(), prs=None, config=None):
        cfg = self.dir / "cfg.json"
        cfg.write_text(json.dumps({"desde": desde if desde is not None else {"dev": self.base}}))
        arq = self.dir / "prs.jsonl"
        arq.write_text("\n".join(json.dumps(p) for p in (self.prs if prs is None else prs)))
        argv = ["--config", str(cfg if config is None else config), "--prs", str(arq), "--repo", str(self.repo),
                "--remoto", ""]
        for r in exigir:
            argv += ["--exigir", r]
        return self.vm.main(argv)

    def test_historico_so_com_merges_de_pr_passa(self):
        self.pr(1)
        self.pr(2)
        self.assertEqual(self.rodar(), 0)

    def test_commit_direto_em_dev_reprova(self):
        self.pr(1)
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "push direto")
        self.assertEqual(self.rodar(), 1)

    def test_mensagem_de_merge_falsificada_reprova(self):
        self.pr(1)
        git(self.repo, "switch", "-q", "-c", "x", "dev")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "x")
        git(self.repo, "switch", "-q", "dev")
        git(self.repo, "merge", "-q", "--no-ff", "-m", "Merge pull request #99 from falso", "x")
        self.assertEqual(self.rodar(), 1)

    def test_merge_de_pr_com_outra_base_reprova(self):
        sha = self.pr(1)
        self.prs[0]["base"] = "main"
        self.assertEqual(self.rodar(), 1, sha)

    def test_squash_com_sha_registrado_passa(self):
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "squash (#3)")
        self.prs.append({"number": 3, "merge_commit_sha": git(self.repo, "rev-parse", "HEAD"), "base": "dev"})
        self.assertEqual(self.rodar(), 0)

    def test_lista_de_prs_vazia_reprova_fechado(self):
        self.pr(1)
        self.assertEqual(self.rodar(prs=[]), 1)

    def test_historico_reescrito_reprova(self):
        self.pr(1)
        git(self.repo, "switch", "-q", "--orphan", "outro")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "nova raiz")
        git(self.repo, "branch", "-q", "-f", "dev", "outro")
        self.assertEqual(self.rodar(), 1)

    def test_base_inexistente_reprova(self):
        self.assertEqual(self.rodar(desde={"dev": "a" * 40}), 1)

    def test_ramo_configurado_ausente_reprova(self):
        self.assertEqual(self.rodar(desde={"dev": self.base, "main": self.base}), 1)

    def test_ramo_apagado_reprova(self):
        self.pr(1)
        git(self.repo, "switch", "-q", "--detach")
        git(self.repo, "branch", "-q", "-D", "dev")
        self.assertEqual(self.rodar(exigir=["dev"]), 1)

    def test_ramo_rebobinado_a_forca_reprova(self):
        primeiro = self.pr(1)
        self.pr(2)
        git(self.repo, "reset", "-q", "--hard", primeiro)
        self.assertEqual(self.rodar(), 1)

    def test_ramo_exigido_existente_sem_base_reprova(self):
        git(self.repo, "branch", "main")
        self.assertEqual(self.rodar(exigir=["main"]), 1)

    def test_ramo_exigido_ausente_passa(self):
        self.assertEqual(self.rodar(exigir=["main"]), 0)

    def test_config_inexistente_retorna_2(self):
        self.assertEqual(self.rodar(config=self.dir / "merges-base.json"), 2)

    def test_entradas_invalidas_retornam_2(self):
        for prs in ([{"number": 1, "merge_commit_sha": "abc", "base": "dev"}],
                    [{"number": "1", "merge_commit_sha": "a" * 40, "base": "dev"}],
                    [{"number": 1, "merge_commit_sha": "a" * 40, "base": "dev; rm"}]):
            with self.subTest(prs=prs):
                self.assertEqual(self.rodar(prs=prs), 2)
        self.assertEqual(self.rodar(desde={"dev": "curto"}), 2)
        self.assertEqual(self.rodar(desde={"../x": self.base}), 2)
        self.assertEqual(self.rodar(desde={}), 2)


class WorkflowDetectivoTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(WORKFLOW.is_file(), f"workflow ausente: {WORKFLOW}")
        self.texto = WORKFLOW.read_text(encoding="utf-8")

    def test_chama_script_instalado_com_config_e_ramos_exigidos(self):
        for trecho in ("python3 scripts/ci/verificar-merges-pr.py", "--config .github/merges-base.json",
                       "--exigir dev --exigir main", "ref: dev", "cron:", "concurrency:"):
            self.assertIn(trecho, self.texto, trecho)
        exigidos = [parte.split()[0] for parte in self.texto.split("--exigir ")[1:]]
        self.assertEqual(sorted(exigidos), ["dev", "main"])

    def test_endurecimento(self):
        self.assertIn("persist-credentials: false", self.texto)
        self.assertNotRegex(self.texto, r":\s*write\b")
        bloco = re.search(r"(?m)^permissions:\n((?:  .+\n)+)", self.texto)
        self.assertIsNotNone(bloco)
        permissoes = dict(l.strip().split(": ", 1) for l in bloco.group(1).splitlines())
        self.assertTrue(permissoes)
        self.assertEqual(set(permissoes.values()), {"read"})
        usos = re.findall(r"uses:\s*(\S+)", self.texto)
        self.assertTrue(usos)
        for uso in usos:
            self.assertRegex(uso, r"@[0-9a-f]{40}$", uso)


if __name__ == "__main__":
    unittest.main()
