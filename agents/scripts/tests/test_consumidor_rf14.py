"""Ensaio offline do produtor e do gate de evidências instalados no consumidor."""
import json
from pathlib import Path
import subprocess
import sys
import unittest


RAIZ = Path(__file__).resolve().parents[3]
ENSAIO = RAIZ / "agents/templates/ci/exemplos/rf14/ensaiar.py"


class ConsumidorRF14Tests(unittest.TestCase):
    def test_promocao_simulada_distingue_os_resultados_do_gate(self):
        processo = subprocess.run(
            [sys.executable, "-IB", str(ENSAIO)],
            capture_output=True, encoding="utf-8", timeout=60,
        )
        self.assertEqual(processo.returncode, 0, processo.stdout + processo.stderr)
        relatorio = json.loads(processo.stdout)
        self.assertEqual(relatorio["origem"], "cliente-sintetico")
        self.assertRegex(relatorio["candidato"], r"^[0-9a-f]{40,64}$")
        self.assertNotEqual(relatorio["base"], relatorio["candidato"])
        cenarios = relatorio["cenarios"]
        self.assertEqual(
            {nome: prova["gate"] for nome, prova in cenarios.items()},
            {"aprovada": 0, "falha_critica": 1, "incompleta": 2, "outro_commit": 2},
        )
        self.assertIn("DOC-01: 2/2 → 2/2", cenarios["aprovada"]["diagnostico"])
        self.assertIn("Falha crítica", cenarios["falha_critica"]["diagnostico"])
        self.assertIn("evidência incompleta", cenarios["incompleta"]["diagnostico"])
        self.assertIn("commit da evidência difere", cenarios["outro_commit"]["diagnostico"])


if __name__ == "__main__":
    unittest.main()
