"""E1 (v1.5.0): testar-resumido e testar-afetados com suítes falsas, sem rede."""
import importlib.util
import io
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))


def carregar(nome):
    spec = importlib.util.spec_from_file_location(nome.replace("-", "_"), SCRIPTS / f"{nome}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


resumido = carregar("testar-resumido")
afetados = carregar("testar-afetados")

OK = "import unittest\nclass T(unittest.TestCase):\n    def test_ok(self):\n        self.assertTrue(True)\n"
RUIM = ("import unittest\nclass T(unittest.TestCase):\n"
        "    def test_ok(self):\n        pass\n"
        "    def test_falha(self):\n        self.assertEqual(1, 2)\n"
        "    def test_erro(self):\n        raise ValueError('boom')\n"
        "    @unittest.skip('x')\n    def test_pula(self):\n        pass\n")


def rodar(modulo, argv, cwd):
    buf = io.StringIO()
    with redirect_stdout(buf):
        codigo = modulo.principal(argv, cwd=cwd)
    return codigo, buf.getvalue()


class ResumidoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_suite_verde(self):
        (self.dir / "test_a.py").write_text(OK)
        codigo, out = rodar(resumido, [], self.dir)
        self.assertEqual(codigo, 0)
        self.assertIn("1 passou, 0 falhou, 0 erro, 0 ignorado", out)
        self.assertIn("log completo:", out)

    def test_suite_com_falhas_e_permissoes_do_log(self):
        (self.dir / "test_b.py").write_text(RUIM)
        codigo, out = rodar(resumido, [], self.dir)
        self.assertNotEqual(codigo, 0)
        self.assertIn("1 passou, 1 falhou, 1 erro, 1 ignorado", out)
        self.assertIn("FAIL: test_falha", out)
        self.assertIn("ERROR: test_erro", out)
        self.assertIn("AssertionError", out)
        logs = list((self.dir / ".contexto" / "testes").glob("*.log"))
        self.assertEqual(len(logs), 1)
        self.assertEqual(stat.S_IMODE(logs[0].stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(logs[0].parent.stat().st_mode), 0o700)
        self.assertEqual((logs[0].parent / ".gitignore").read_text(), "*\n")
        self.assertIn("Traceback", logs[0].read_text())
        self.assertNotIn("Ran 4 tests", out)
        self.assertIn("Ran 4 tests", logs[0].read_text())

    def test_limites_de_falhas_e_linhas(self):
        (self.dir / "test_b.py").write_text(RUIM)
        _, out = rodar(resumido, ["--falhas", "1", "--linhas", "1"], self.dir)
        self.assertIn("mais 1 falhas no log", out)
        self.assertIn("(+", out)

    def test_comando_explicito_e_codigo_de_saida(self):
        codigo, out = rodar(resumido, ["--", sys.executable, "-c", "print('oi'); raise SystemExit(3)"], self.dir)
        self.assertEqual(codigo, 3)
        self.assertIn("código de saída: 3", out)
        self.assertIn("contagens não reconhecidas", out)

    def test_timeout(self):
        codigo, out = rodar(resumido, ["--timeout", "0.5", "--", sys.executable, "-c", "import time; time.sleep(30)"],
                            self.dir)
        self.assertEqual(codigo, 124)
        self.assertIn("(timeout)", out)

    def test_executavel_inexistente(self):
        codigo, _ = rodar(resumido, ["--", "nao-existe-xyz"], self.dir)
        self.assertEqual(codigo, 127)

    def test_sem_shell(self):
        alvo = self.dir / "pwn"
        codigo, _ = rodar(resumido, ["--", sys.executable, "-c", "pass", f";touch {alvo}"], self.dir)
        self.assertFalse(alvo.exists())

    def test_detecta_pytest_por_config(self):
        (self.dir / "pytest.ini").write_text("[pytest]\n")
        self.assertEqual(resumido.comando_padrao(self.dir)[1:3], ["-m", "pytest"])

    def test_contagem_pytest(self):
        texto = "___ test_x ___\n> assert 1 == 2\nE assert 1 == 2\n== 1 failed, 2 passed, 1 skipped in 0.1s ==\n"
        self.assertEqual(resumido.contagens(texto), {"passou": 2, "falhou": 1, "erro": 0, "ignorado": 1})
        self.assertEqual(resumido.extrair_falhas(texto)[0][0], "test_x")


class SeguroTest(unittest.TestCase):
    def test_contexto_symlink_recusado_e_pai_do_log_0700(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "alvo").mkdir()
            (d / ".contexto").symlink_to(d / "alvo")
            with self.assertRaises(SystemExit):
                resumido.abrir_log(d)
            log = d / "novo" / "sub" / "x.log"
            _, f = resumido.abrir_log(d, log)
            f.close()
            self.assertEqual(stat.S_IMODE(log.parent.stat().st_mode), 0o700)


class AfetadosTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.git("init", "-q", "-b", "main")
        (self.dir / "pkg").mkdir()
        (self.dir / "pkg" / "meu-mod.py").write_text("X = 1\n")
        (self.dir / "pkg" / "outro.py").write_text("Y = 1\n")
        (self.dir / "tests").mkdir()
        (self.dir / "tests" / "test_meu_mod.py").write_text(OK)
        (self.dir / "tests" / "test_solto.py").write_text(RUIM)
        (self.dir / "README.md").write_text("x\n")
        self.git("add", ".")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base")

    def git(self, *args):
        env = {**os.environ, "HOME": self.tmp.name, "GIT_CONFIG_GLOBAL": os.devnull}
        subprocess.run(["git", *args], cwd=self.dir, check=True, env=env, capture_output=True)

    def selecionar(self):
        return afetados.selecionar(self.dir, afetados.alterados(self.dir, "HEAD"))

    def test_modulo_mapeia_teste_derivado(self):
        (self.dir / "pkg" / "meu-mod.py").write_text("X = 2\n")
        self.assertEqual(self.selecionar(), (["tests/test_meu_mod.py"], []))

    def test_teste_alterado_e_nao_commitado_novo(self):
        (self.dir / "tests" / "test_solto.py").write_text(RUIM + "\n")
        (self.dir / "tests" / "test_novo.py").write_text(OK)
        testes, sem = self.selecionar()
        self.assertEqual(testes, ["tests/test_novo.py", "tests/test_solto.py"])
        self.assertEqual(sem, [])

    def test_sem_mapeamento_cai_para_fallback(self):
        (self.dir / "pkg" / "outro.py").write_text("Y = 2\n")
        self.assertEqual(self.selecionar(), ([], ["pkg/outro.py"]))
        codigo, out = rodar(afetados, ["--base", "HEAD"], self.dir)
        self.assertEqual(codigo, 0)
        self.assertIn("AVISO", out)
        self.assertIn("suíte inteira", out)

    def test_so_documentacao_nao_roda_nada(self):
        (self.dir / "README.md").write_text("y\n")
        codigo, out = rodar(afetados, ["--base", "HEAD", "--rodar"], self.dir)
        self.assertEqual(codigo, 0)
        self.assertIn("nenhum teste afetado", out)

    def test_rodar_executa_so_a_selecao(self):
        (self.dir / "pkg" / "meu-mod.py").write_text("X = 3\n")
        codigo, out = rodar(afetados, ["--base", "HEAD", "--rodar"], self.dir)
        self.assertEqual(codigo, 0)
        self.assertIn("1 passou, 0 falhou", out)

    def test_rodar_propaga_falha(self):
        (self.dir / "tests" / "test_solto.py").write_text(RUIM + "\n")
        codigo, out = rodar(afetados, ["--base", "HEAD", "--rodar"], self.dir)
        self.assertNotEqual(codigo, 0)
        self.assertIn("1 falhou", out)

    def test_base_invalida(self):
        codigo, out = rodar(afetados, ["--base", "nao-existe"], self.dir)
        self.assertEqual(codigo, 2)

    def test_m1a_codigo_apagado_cai_para_fallback(self):
        (self.dir / "pkg" / "outro.py").unlink()
        testes, sem = self.selecionar()
        self.assertEqual(sem, ["pkg/outro.py"])

    def test_m1b_funciona_de_subdiretorio(self):
        (self.dir / "pkg" / "meu-mod.py").write_text("X = 4\n")
        codigo, out = rodar(afetados, ["--base", "HEAD"], self.dir / "pkg")
        self.assertEqual(codigo, 0)
        self.assertIn("tests/test_meu_mod.py", out)

    def test_m1c_config_de_teste_roda_suite_inteira(self):
        for nome in ("pyproject.toml", "pytest.ini", "setup.cfg", "tox.ini", "tests/conftest.py"):
            with self.subTest(nome=nome):
                (self.dir / nome).write_text("x = 1\n")
                testes, sem = self.selecionar()
                self.assertIn(nome, sem)
                (self.dir / nome).unlink()

    def test_m1d_caminhos_com_separador_e_base_com_hifen(self):
        (self.dir / "pytest.ini").write_text("[pytest]\n")
        cmd = afetados.comando_para(resumido, self.dir, ["tests/test_a.py"])
        self.assertEqual(cmd[-2:], ["--", "tests/test_a.py"])
        codigo, out = rodar(afetados, ["--base=--output=x"], self.dir)
        self.assertEqual(codigo, 2)
        self.assertIn("base", out)


if __name__ == "__main__":
    unittest.main()
