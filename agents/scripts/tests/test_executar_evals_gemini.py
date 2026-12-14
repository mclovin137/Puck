"""v1.14.0 (rascunho; decisão do dono de 14/12/2026): evals com Gemini só no plano gratuito."""

import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_executar_evals as base  # noqa: E402

GEMINI = r"""
import json, os, sys
from pathlib import Path
entrada = json.load(sys.stdin)
with Path(os.environ["EVAL_TEST_CHAMADAS"]).open("a", encoding="utf-8") as arquivo:
    arquivo.write(json.dumps({"args": sys.argv[1:], "entrada": entrada}) + "\n")
if os.environ["EVAL_TEST_MODO"] == "erro":
    print(json.dumps({"response": "", "error": {"type": "quota", "message": "limite"}}))
    sys.exit(0)
if "resposta" in entrada:
    resultado = json.dumps({"esperados": [True], "proibidos": [], "criticas": [False]})
else:
    resultado = "resposta-canario"
print(json.dumps({"response": resultado, "stats": {"models": {"gemini-observado-1": {
    "tokens": {"prompt": 8, "candidates": 4, "cached": 2, "total": 12}}}}}))
"""


class EvalsGemini(unittest.TestCase):
    git = base.ExecutorEvalsTest.git
    executar = base.ExecutorEvalsTest.executar
    ler_chamadas = base.ExecutorEvalsTest.ler_chamadas

    def setUp(self):
        base.ExecutorEvalsTest.setUp(self)
        cliente = self.raiz / "gemini"
        cliente.write_text(f"#!{sys.executable}\n{GEMINI}", encoding="utf-8")
        cliente.chmod(0o700)
        os.environ["PUCK_EVALS_INTERVALO_S"] = "0"
        self.addCleanup(os.environ.pop, "PUCK_EVALS_INTERVALO_S", None)

    def test_executa_com_gemini_e_registra_o_cliente(self):
        r = self.executar("--cliente", "gemini")
        self.assertEqual(r.returncode, 0, r.stderr)
        evidencia = json.loads(r.stdout)
        self.assertEqual(evidencia["cliente"], "gemini")
        resultado = evidencia["resultados"][0]
        self.assertEqual(resultado["avaliador"]["modelos_observados"], ["gemini-observado-1"])
        chamada = self.ler_chamadas()[0]["args"]
        self.assertIn("--approval-mode", chamada)
        self.assertEqual(chamada[chamada.index("--approval-mode") + 1], "plan")
        self.assertNotIn("canario", json.dumps(evidencia).replace("DOC-01", ""))

    def test_plano_gratuito_limita_rodadas_e_chamadas(self):
        for extra in (("--rodadas", "3", "--max-chamadas", "6"), ("--max-chamadas", "41")):
            with self.subTest(extra=extra):
                comando = list(extra)
                r = self.executar("--cliente", "gemini", *comando)
                self.assertEqual(r.returncode, 2)
                self.assertIn("plano gratuito", r.stderr)
        self.assertFalse(self.chamadas.exists())

    def test_erro_do_cliente_nao_aprova(self):
        r = self.executar("--cliente", "gemini", modo="erro")
        self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
