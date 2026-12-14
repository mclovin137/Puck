"""INC-08 (rascunho): workflow opcional que confere `Card: T-NNN` no corpo do PR."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest

RAIZ = Path(__file__).resolve().parents[3]
APLICADOR = RAIZ / "agents/scripts/aplicar-template-projeto.py"


class CardNoCi(unittest.TestCase):
    def instalar(self, *extra):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        destino = Path(tmp.name) / "projeto"
        destino.mkdir()
        subprocess.run([sys.executable, "-I", str(APLICADOR), str(destino), "--templates", str(RAIZ / "agents/templates"),
                        "--versao", "v0.0.1", *extra], check=True, capture_output=True, timeout=60)
        return destino

    def test_so_instala_com_a_opcao(self):
        self.assertFalse((self.instalar() / ".github/workflows/card.yml").exists())
        destino = self.instalar("--com-card")
        for rel in (".github/workflows/card.yml", "scripts/ci/rastrear-card.py", "scripts/ci/registrar-trace.py"):
            self.assertTrue((destino / rel).is_file(), rel)

    def test_passo_do_workflow_confere_o_corpo(self):
        destino = self.instalar("--com-card")
        workflow = (destino / ".github/workflows/card.yml").read_text(encoding="utf-8")
        self.assertIn("contents: read", workflow)
        self.assertIn("persist-credentials: false", workflow)
        self.assertNotIn("${{ github.event.pull_request.body }}\n          run", workflow)
        passo = textwrap.dedent(workflow.split("        run: |\n", 1)[1])
        with tempfile.TemporaryDirectory() as runner:
            def rodar(corpo):
                env = {**os.environ, "RUNNER_TEMP": runner, "CORPO": corpo}
                return subprocess.run(["bash", "-eo", "pipefail", "-c", passo], cwd=destino, env=env,
                                      capture_output=True, text=True, timeout=20)
            self.assertEqual(rodar("Resumo\n\nCard: T-012\n").returncode, 0)
            self.assertEqual(rodar("Sem card: ajuste só de documentação\n").returncode, 0)
            self.assertEqual(rodar("sem declaração\n").returncode, 1)
            self.assertEqual(rodar("Card: T-1\n$(touch injetado)\n").returncode, 1)
            self.assertFalse((destino / "injetado").exists())


if __name__ == "__main__":
    unittest.main()
