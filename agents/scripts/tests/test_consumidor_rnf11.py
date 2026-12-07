"""Valida a entrada do ensaio RNF11 sem instalar navegador."""

from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest


ROTEIRO = Path(__file__).resolve().parents[2] / "templates/ci/exemplos/rnf11/ensaiar.cjs"
NODE = shutil.which("node")


@unittest.skipUnless(NODE or os.environ.get("CI") == "true", "ensaio requer Node")
class TestConsumidorRNF11(unittest.TestCase):
    def rodar(self, *argumentos):
        self.assertIsNotNone(NODE, "Node é obrigatório na CI")
        return subprocess.run(
            [NODE, str(ROTEIRO), *argumentos], capture_output=True, text=True, timeout=10
        )

    def test_exige_diretorio_de_capturas(self):
        resultado = self.rodar()
        self.assertEqual(resultado.returncode, 2, resultado.stderr)
        self.assertIn("DIRETORIO_NOVO", resultado.stderr)

    def test_preserva_capturas_anteriores(self):
        with tempfile.TemporaryDirectory() as pasta:
            captura = Path(pasta) / "captura.png"
            captura.write_bytes(b"captura anterior")
            resultado = self.rodar(pasta)
            self.assertEqual(resultado.returncode, 2, resultado.stderr)
            self.assertIn("pasta de capturas já existe", resultado.stderr)
            self.assertEqual(captura.read_bytes(), b"captura anterior")
