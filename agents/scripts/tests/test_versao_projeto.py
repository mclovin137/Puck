import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "agents/scripts/aplicar-template-projeto.py"
TEMPLATES = ROOT / "agents/templates"


def instalar(destino, *extra):
    return subprocess.run(["python3", "-I", str(SCRIPT), str(destino), "--templates", str(TEMPLATES), *extra],
                          capture_output=True, text=True)


class VersaoFixadaTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dest = Path(self._tmp.name)
        self.versao = self.dest / ".puck" / "versao"

    def test_primeira_instalacao_grava_versao_e_perfil_vazio(self):
        r = instalar(self.dest, "--versao", "v1.9.0")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.versao.read_text(), "v1.9.0\n")
        self.assertTrue((self.dest / ".puck" / "perfil.json").is_file())

    def test_mesma_versao_e_idempotente(self):
        instalar(self.dest, "--versao", "v1.9.0")
        r = instalar(self.dest, "--versao", "v1.9.0")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Criados: 0", r.stdout)

    def test_versao_diferente_recusa_sem_escrever(self):
        instalar(self.dest, "--versao", "v1.9.0")
        (self.dest / "docs" / "lib.md").unlink()
        r = instalar(self.dest, "--versao", "v1.10.0")
        self.assertEqual(r.returncode, 1)
        self.assertIn("--atualizar", r.stderr)
        self.assertEqual(self.versao.read_text(), "v1.9.0\n")
        self.assertFalse((self.dest / "docs" / "lib.md").exists())

    def test_atualizar_troca_a_versao_e_completa_o_que_falta(self):
        instalar(self.dest, "--versao", "v1.9.0")
        (self.dest / "docs" / "lib.md").unlink()
        r = instalar(self.dest, "--versao", "v1.10.0", "--atualizar")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.versao.read_text(), "v1.10.0\n")
        self.assertTrue((self.dest / "docs" / "lib.md").is_file())

    def test_dry_run_nao_grava_versao(self):
        r = instalar(self.dest, "--versao", "v1.9.0", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.versao.exists())

    def test_dry_run_tambem_recusa_versao_diferente(self):
        instalar(self.dest, "--versao", "v1.9.0")
        r = instalar(self.dest, "--versao", "v1.10.0", "--dry-run")
        self.assertEqual(r.returncode, 1)

    def test_recusa_formato_de_versao_invalido(self):
        for ruim in ("1.9.0", "v1.9", "v1.9.0\nx", "../v1.9.0", "v1.9.0-rc1 ", ""):
            r = instalar(self.dest, "--versao", ruim)
            self.assertEqual(r.returncode, 1, repr(ruim))
            self.assertFalse(self.versao.exists())

    def test_versao_gravada_malformada_ou_link_simbolico_recusa(self):
        (self.dest / ".puck").mkdir()
        self.versao.write_text("lixo\n")
        self.assertEqual(instalar(self.dest, "--versao", "v1.9.0").returncode, 1)
        self.assertEqual(instalar(self.dest, "--versao", "v1.9.0", "--atualizar").returncode, 0)
        real = self.dest / "real"
        real.write_text("v1.9.0\n")
        self.versao.unlink()
        self.versao.symlink_to(real)
        r = instalar(self.dest, "--versao", "v1.9.0", "--atualizar")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(real.read_text(), "v1.9.0\n")

    def test_sem_versao_informada_usa_a_tag_do_template_ou_recusa(self):
        r = instalar(self.dest)
        if r.returncode == 0:
            self.assertRegex(self.versao.read_text(), r"^v\d+\.\d+\.\d+\n$")
        else:
            self.assertEqual(r.returncode, 1)
            self.assertIn("--versao", r.stderr)
            self.assertFalse(self.versao.exists())


if __name__ == "__main__":
    unittest.main()
