"""T10 (v1.3.0): git com ambiente limpo, opt-in antes de chamar git e exportar.sh sem apagar effortLevel."""
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "agents/scripts"
sys.path.insert(0, str(SCRIPTS))
import docflow  # noqa: E402


def carregar_contexto_tarefa():
    spec = importlib.util.spec_from_file_location("contexto_tarefa_t10", SCRIPTS / "contexto-tarefa.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def git_init(pasta):
    subprocess.run(["git", "init", "-q", str(pasta)], check=True)


class GitEndurecido(unittest.TestCase):
    def test_ambiente_limpo_descarta_variaveis_herdadas(self):
        sujo = {"GIT_DIR": "/x", "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.fsmonitor",
                "GIT_CONFIG_VALUE_0": "/tmp/x", "GIT_EXTERNAL_DIFF": "/tmp/x", "GIT_SSH_COMMAND": "x", "HOME": "/home/x"}
        with mock.patch.dict(os.environ, sujo):
            env = docflow.git_env()
        for chave in ("GIT_DIR", "GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0", "GIT_EXTERNAL_DIFF", "GIT_SSH_COMMAND"):
            self.assertNotIn(chave, env)
        self.assertEqual(env["GIT_CONFIG_NOSYSTEM"], "1")
        self.assertEqual(env["GIT_CONFIG_GLOBAL"], os.devnull)
        self.assertEqual(env["HOME"], "/nonexistent")

    def test_fsmonitor_e_hooks_do_repositorio_nao_executam(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "r"
            repo.mkdir()
            git_init(repo)
            marca = Path(tmp) / "executou"
            gancho = Path(tmp) / "monitor.sh"
            gancho.write_text(f"#!/bin/sh\ntouch {marca}\n")
            gancho.chmod(0o755)
            subprocess.run(["git", "-C", str(repo), "config", "core.fsmonitor", str(gancho)], check=True)
            (repo / "a.txt").write_text("a")
            docflow.git_seguro(["status", "--porcelain"], repo)
            self.assertFalse(marca.exists(), "fsmonitor do repositório não pode rodar")
            # controle: sem a neutralização o mesmo repositório executaria o monitor
            subprocess.run(["git", "-C", str(repo), "status", "--porcelain"], capture_output=True)
            self.assertTrue(marca.exists(), "controle: o git comum executa o fsmonitor configurado")

    def test_sem_optin_project_root_nao_chama_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp).resolve() / "r"
            repo.mkdir()
            git_init(repo)
            with mock.patch.object(docflow.subprocess, "run", side_effect=AssertionError("git chamado sem opt-in")):
                self.assertIsNone(docflow.project_root(str(repo)))

    def test_optin_symlink_ou_diretorio_nao_conta(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp).resolve() / "r"
            repo.mkdir()
            git_init(repo)
            (repo / "alvo.json").write_text("{}")
            (repo / ".puck-documentacao.json").symlink_to(repo / "alvo.json")
            self.assertIsNone(docflow.candidato_com_optin(repo))

    def test_com_optin_chama_git_seguro_uma_vez(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp).resolve() / "r"
            (repo / "sub").mkdir(parents=True)
            git_init(repo)
            (repo / ".puck-documentacao.json").write_text("{}")
            chamadas = []
            real = docflow.subprocess.run

            def espiao(comando, **kw):
                chamadas.append((comando, kw))
                return real(comando, **kw)
            with mock.patch.object(docflow.subprocess, "run", side_effect=espiao):
                raiz = docflow.project_root(str(repo / "sub"))
            self.assertEqual(raiz, repo)
            self.assertEqual(len(chamadas), 1)
            comando, kw = chamadas[0]
            self.assertIn("core.hooksPath=/dev/null", comando)
            self.assertIn("core.fsmonitor=false", comando)
            self.assertEqual(kw["env"]["GIT_CONFIG_NOSYSTEM"], "1")
            self.assertEqual(kw["timeout"], docflow.GIT_TIMEOUT)

    def test_contexto_tarefa_ignora_git_dir_herdado_e_usa_git_seguro(self):
        ct = carregar_contexto_tarefa()
        with tempfile.TemporaryDirectory() as tmp:
            a = Path(tmp).resolve() / "a"
            b = Path(tmp).resolve() / "b"
            a.mkdir()
            b.mkdir()
            git_init(a)
            git_init(b)
            antigo = os.getcwd()
            try:
                os.chdir(a)
                with mock.patch.dict(os.environ, {"GIT_DIR": str(b / ".git")}):
                    self.assertEqual(ct.raiz_repo(None), a)
            finally:
                os.chdir(antigo)

    def test_raiz_do_git_diferente_do_candidato_devolve_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            a, b = base / "a", base / "b"
            a.mkdir()
            b.mkdir()
            git_init(a)
            git_init(b)
            (a / ".puck-documentacao.json").write_text("{}")
            (b / ".puck-documentacao.json").write_text("{}")
            subprocess.run(["git", "-C", str(a), "config", "core.worktree", str(b)], check=True)
            self.assertIsNone(docflow.project_root(str(a)))

    def test_git_invalido_nao_sobe_para_repositorio_pai(self):
        with tempfile.TemporaryDirectory() as tmp:
            pai = Path(tmp).resolve() / "pai"
            filho = pai / "filho"
            filho.mkdir(parents=True)
            git_init(pai)
            (pai / ".puck-documentacao.json").write_text("{}")
            (filho / ".git").write_text("gitdir: /nao/existe\n")
            (filho / ".puck-documentacao.json").write_text("{}")
            self.assertIsNone(docflow.project_root(str(filho)))

    def test_executavel_git_absoluto_sem_path_relativo(self):
        with mock.patch.dict(os.environ, {"PATH": f".:{os.pathsep}relativo{os.pathsep}/usr/bin{os.pathsep}/bin"}):
            docflow.git_executavel.cache_clear()
            try:
                caminho = docflow.git_executavel()
            finally:
                docflow.git_executavel.cache_clear()
        self.assertTrue(os.path.isabs(caminho))

    def test_scripts_nao_chamam_git_com_subprocess_cru(self):
        for nome in ("docflow.py", "contexto-tarefa.py"):
            texto = (SCRIPTS / nome).read_text()
            with self.subTest(script=nome):
                self.assertNotIn('subprocess.run(["git"', texto)
                self.assertNotIn('subprocess.run(\n            ["git"', texto)

    def test_exportar_nao_apaga_effort_level(self):
        texto = (ROOT / "manutencao/exportar.sh").read_text()
        linha = next(x for x in texto.splitlines() if x.startswith("jq 'del("))
        self.assertNotIn("effortLevel", linha)
        self.assertIn("skipDangerousModePermissionPrompt", linha)


if __name__ == "__main__":
    unittest.main()
