"""Proposta de 14/12/2026 (rascunho): sugestão de papel, skill e fluxo pelo estado do card."""

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "sugerir-gatilho.py"
spec = importlib.util.spec_from_file_location("sugerir_gatilho", SCRIPT)
gatilho = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gatilho)


def rodar(estado):
    return subprocess.run([sys.executable, "-I", str(SCRIPT), "--estado", estado], capture_output=True, text=True, timeout=20)


class SugerirGatilho(unittest.TestCase):
    def test_tabela_cobre_todos_os_estados_do_quadro(self):
        self.assertEqual(set(gatilho.carregar()), set(gatilho.estados_do_quadro()))

    def test_sugestoes_principais(self):
        self.assertEqual(json.loads(rodar("Refinando").stdout)["acao"],
                         {"papel": "sherlock", "skill": "refinar-tarefa", "fluxo": "descoberta"})
        self.assertEqual(json.loads(rodar("Pronto para iniciar").stdout)["acao"]["fluxo"], "desenvolvimento")
        self.assertIsNone(json.loads(rodar("Entregue").stdout)["acao"])

    def test_estado_desconhecido_e_erro(self):
        self.assertEqual(rodar("Em revisão").returncode, 2)

    def test_tabela_com_skill_papel_ou_estado_inexistente_e_recusada(self):
        original = json.loads(gatilho.TABELA.read_text(encoding="utf-8"))
        casos = [("Refinando", {"papel": "sherlock", "skill": "nao-existe", "fluxo": None}),
                 ("Refinando", {"papel": "outro", "skill": None, "fluxo": None}),
                 ("Refinando", {"papel": "sherlock", "skill": None, "fluxo": "nao-existe"}),
                 ("Inventado", None)]
        for estado, acao in casos:
            with self.subTest(estado=estado, acao=acao), tempfile.NamedTemporaryFile("w", suffix=".json") as tmp:
                dados = json.loads(json.dumps(original))
                dados["estados"][estado] = acao
                json.dump(dados, tmp)
                tmp.flush()
                with self.assertRaises(ValueError):
                    gatilho.carregar(tmp.name)


    def test_conduzir_fluxo_sugere_no_inicio_da_sessao(self):
        skill = (SCRIPT.parents[1] / "skills/conduzir-fluxo/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("sugerir-gatilho.py", skill)
        self.assertIn("Início da sessão", skill)


if __name__ == "__main__":
    unittest.main()
