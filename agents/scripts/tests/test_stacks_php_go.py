"""Contrato da aplicação das stacks PHP e Go da v1.11.0."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


APLICADOR = Path(__file__).resolve().parents[1] / "aplicar-template-projeto.py"
ESQUELETOS = {
    "php": ("composer.json", "composer.lock", "src/saudacao.php", "tests/saudacao.php"),
    "go": ("go.mod", "saudacao.go", "saudacao_test.go"),
}


class StacksPhpGoTest(unittest.TestCase):
    def aplicar(self, pasta, stack):
        return subprocess.run([sys.executable, "-IB", str(APLICADOR), str(pasta), "--stack", stack,
                               "--versao", "v1.10.1"], capture_output=True, text=True, timeout=15)

    def test_stacks_copiam_esqueletos_e_scripts_executaveis(self):
        for stack, arquivos in ESQUELETOS.items():
            with self.subTest(stack=stack), tempfile.TemporaryDirectory() as pasta:
                raiz = Path(pasta)
                resultado = self.aplicar(raiz, stack)
                self.assertEqual(resultado.returncode, 0, resultado.stderr)
                for arquivo in arquivos:
                    self.assertTrue((raiz / arquivo).is_file(), arquivo)
                for nome in ("lint", "code-review", "test-review", "security-review"):
                    script = raiz / "scripts/ci" / f"{nome}.sh"
                    self.assertTrue(script.is_file() and os.access(script, os.X_OK), str(script))

    def test_preserva_arquivos_existentes(self):
        for stack, arquivos in ESQUELETOS.items():
            with self.subTest(stack=stack), tempfile.TemporaryDirectory() as pasta:
                alvo = Path(pasta) / arquivos[0]
                alvo.write_text("existente\n", encoding="utf-8")
                resultado = self.aplicar(pasta, stack)
                self.assertEqual(resultado.returncode, 0, resultado.stderr)
                self.assertEqual(alvo.read_text(encoding="utf-8"), "existente\n")
