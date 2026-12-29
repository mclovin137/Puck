"""v1.14.0 (decisão do dono de 14/12/2026): evals com Gemini só no plano gratuito, com isolamento."""

import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_executar_evals as base  # noqa: E402

VERIFICADOR = Path(__file__).resolve().parents[1] / "verificar-evidencia-evals.py"

GEMINI = r"""
import json, os, sys
from pathlib import Path
BASE = Path(__file__).resolve().parent
entrada = json.load(sys.stdin)
cfg_path = Path(os.environ["HOME"]) / ".gemini" / "settings.json"
cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.is_file() else None
vazados = [k for k in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GITHUB_TOKEN", "AI_MEMORY_AUTH_TOKEN", "IRIS_MCP_TOKEN",
                       "EVAL_TEST_CHAMADAS", "EVAL_TEST_MODO")
           if k in os.environ]
chamadas = Path((BASE / "chamadas.path").read_text(encoding="utf-8").strip())
modo = (BASE / "modo.txt").read_text(encoding="utf-8").strip()
with chamadas.open("a", encoding="utf-8") as arquivo:
    arquivo.write(json.dumps({"args": sys.argv[1:], "entrada": entrada, "vazados": vazados, "cfg": cfg}) + "\n")
if modo == "erro":
    print(json.dumps({"response": "", "error": {"type": "quota", "message": "limite"}}))
    sys.exit(0)
if "resposta" in entrada:
    resultado = json.dumps({"esperados": [True], "proibidos": [], "criticas": [False]})
else:
    resultado = "resposta-canario"
print(json.dumps({"response": resultado, "stats": {"models": {
    "gemini-2.5-pro": {"tokens": {"prompt": 8, "candidates": 4, "cached": 2, "total": 12}},
    "gemini-2.5-flash": {"tokens": {"prompt": 3, "candidates": 1, "cached": 0, "total": 4}},
}}}))
"""


class EvalsGemini(unittest.TestCase):
    git = base.ExecutorEvalsTest.git
    executar = base.ExecutorEvalsTest.executar
    ler_chamadas = base.ExecutorEvalsTest.ler_chamadas

    def setUp(self):
        base.ExecutorEvalsTest.setUp(self)
        alvo = self.raiz / "index.js"
        alvo.write_text(f"#!{sys.executable}\n{GEMINI}", encoding="utf-8")
        alvo.chmod(0o700)
        # Simula instalação npm: gemini -> index.js (Path.resolve().name == "index.js")
        (self.raiz / "gemini").symlink_to(alvo)
        os.environ["PUCK_EVALS_INTERVALO_S"] = "0"
        self.addCleanup(os.environ.pop, "PUCK_EVALS_INTERVALO_S", None)

    def executar_gemini(self, *args, modo="ok", env_extra=None):
        self.dataset.write_text(json.dumps(self.documento), encoding="utf-8")
        (self.raiz / "chamadas.path").write_text(str(self.chamadas), encoding="utf-8")
        (self.raiz / "modo.txt").write_text(modo, encoding="utf-8")
        ambiente = os.environ | {
            "PATH": f"{self.raiz}{os.pathsep}{os.environ['PATH']}",
            "EVAL_TEST_CHAMADAS": str(self.chamadas),
            "EVAL_TEST_MODO": modo,
            "GEMINI_API_KEY": "chave-paga-nao-vazar",
            "GOOGLE_API_KEY": "google-nao-vazar",
            "GITHUB_TOKEN": "ghp_nao_vazar",
            "AI_MEMORY_AUTH_TOKEN": "mem-nao-vazar",
            "IRIS_MCP_TOKEN": "iris-nao-vazar",
        }
        if env_extra:
            ambiente.update(env_extra)
        comando = [sys.executable, "-IB", str(base.SCRIPT), str(self.dataset),
                   "--cliente", "gemini", "--modelo", "gemini-2.5-pro", "--modelo-avaliador", "gemini-2.5-pro",
                   "--max-chamadas", "4", "--executar", *args]
        return subprocess.run(comando, cwd=self.repo, env=ambiente, capture_output=True, text=True, timeout=20)

    def test_executa_via_symlink_com_isolamento_multiplos_modelos_e_passa_verificador(self):
        r = self.executar_gemini()
        self.assertEqual(r.returncode, 0, r.stderr)
        evidencia = json.loads(r.stdout)
        self.assertEqual(evidencia["cliente"], "gemini")
        self.assertEqual(evidencia["esforco"], "nao-aplicavel")
        self.assertEqual(evidencia["modelo"], "gemini-2.5-pro")
        resultado = evidencia["resultados"][0]
        self.assertEqual(resultado["avaliador"]["modelos_observados"], ["gemini-2.5-flash", "gemini-2.5-pro"])
        self.assertEqual(resultado["avaliador"]["uso"], {"input_tokens": 11, "output_tokens": 5, "cache_read_input_tokens": 2})
        chamada = self.ler_chamadas()[0]
        self.assertEqual(chamada["vazados"], [])
        self.assertEqual(chamada["cfg"]["mcpServers"], {})
        self.assertEqual(chamada["cfg"]["coreTools"], [])
        self.assertEqual(chamada["cfg"]["excludeTools"], ["*"])
        self.assertIn("--approval-mode", chamada["args"])
        self.assertEqual(chamada["args"][chamada["args"].index("--approval-mode") + 1], "plan")
        self.assertNotIn("canario", json.dumps(evidencia).replace("DOC-01", ""))

        # Evidência passa pelo verificar-evidencia-evals.py real
        arq_ev = self.raiz / "evidencia.json"
        arq_ev.write_text(r.stdout, encoding="utf-8")
        ver = subprocess.run([sys.executable, "-IB", str(VERIFICADOR), str(self.dataset), str(arq_ev),
                              "--commit", evidencia["commit"]], capture_output=True, text=True, timeout=20)
        self.assertEqual(ver.returncode, 0, ver.stderr)

        # Verificador recusa cliente desconhecido e gemini com esforco=low
        for invalido in (dict(evidencia, cliente="codex"), dict(evidencia, esforco="low")):
            arq_bad = self.raiz / "bad.json"
            arq_bad.write_text(json.dumps(invalido), encoding="utf-8")
            ver_bad = subprocess.run([sys.executable, "-IB", str(VERIFICADOR), str(self.dataset), str(arq_bad),
                                      "--commit", evidencia["commit"]], capture_output=True, text=True, timeout=20)
            self.assertEqual(ver_bad.returncode, 2)

    def test_plano_gratuito_esforco_e_intervalo_invalido_recusam(self):
        for extra in (("--rodadas", "3", "--max-chamadas", "6"), ("--max-chamadas", "41"), ("--esforco", "low")):
            with self.subTest(extra=extra):
                r = self.executar_gemini(*extra)
                self.assertEqual(r.returncode, 2)
        for ruim in ("abc", "-1", "nan", "inf", "999"):
            with self.subTest(intervalo=ruim):
                r = self.executar_gemini(env_extra={"PUCK_EVALS_INTERVALO_S": ruim})
                self.assertEqual(r.returncode, 2)
        self.assertFalse(self.chamadas.exists())

    def test_erro_do_cliente_nao_aprova(self):
        r = self.executar_gemini(modo="erro")
        self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
