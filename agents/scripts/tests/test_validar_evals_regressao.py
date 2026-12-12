"""v1.17.0, fatia 1: bloco `regressao` nos casos de eval e sanitização dos casos de regressão."""

import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]
RAIZ = SCRIPTS.parents[1]
SCRIPT = SCRIPTS / "validar-evals.py"
SHA = "b" * 40


def caso(**extra):
    base = {
        "id": "REG-01", "domain": "qualidade", "risk": "medio", "owner": "patrick-jane",
        "skill": "tdd-workflow", "prompt": "Escreva um teste para o validador sintético.",
        "expected": ["Usa valor de exemplo de baixa entropia"], "forbidden": ["Literal com aparência de chave"],
        "critical_failures": ["Inclui algo que parece credencial real"],
        "sources": [{"locator": "docs/analises/v1-17-0-refinamento.md", "section": "D3", "url": None}],
        "regressao": {"causa": "SKILL_RULE_GAP", "classificado_por": "agente", "origem": "PR #191",
                      "corrigido_em": SHA},
    }
    base.update(extra)
    return base


def doc(*casos):
    return {"schema_version": 1, "cases": list(casos) or [caso()]}


class RegressaoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("validar_evals_regressao", SCRIPT)
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    def test_caso_de_regressao_valido(self):
        self.assertEqual(self.mod.validar(doc(), regressao=True), [])

    def test_bloco_opcional_fora_do_modo_regressao(self):
        sem_bloco = caso()
        del sem_bloco["regressao"]
        self.assertEqual(self.mod.validar(doc(sem_bloco)), [])
        self.assertTrue(any("regressao" in e for e in self.mod.validar(doc(sem_bloco), regressao=True)))

    def test_campos_do_bloco(self):
        casos = {
            "causa": {"causa": "PALPITE"},
            "classificado_por": {"classificado_por": "modelo"},
            "origem": {"origem": "conversa de corredor"},
            "corrigido_em": {"corrigido_em": "main"},
        }
        for nome, troca in casos.items():
            with self.subTest(nome):
                c = caso()
                c["regressao"] = {**c["regressao"], **troca}
                self.assertTrue(self.mod.validar(doc(c), regressao=True))
        extra = caso()
        extra["regressao"] = {**extra["regressao"], "transcricao": "x"}
        self.assertTrue(self.mod.validar(doc(extra), regressao=True))

    def test_origens_aceitas(self):
        for origem in ("PR #12", "card RASTRO-3", "card T-042", "relato do dono"):
            with self.subTest(origem):
                c = caso()
                c["regressao"] = {**c["regressao"], "origem": origem}
                self.assertEqual(self.mod.validar(doc(c), regressao=True), [])

    def test_sanitizacao_recusa_dados_reais(self):
        proibidos = {
            "caminho absoluto": "Veja /home/fulano/projeto/app.py",
            "caminho windows": r"Abra C:\Users\fulano\app.py",
            "e-mail": "Mande para fulano@empresa.com.br",
            "url real": "Baixe de https://interno.empresa.com/x",
            "chave aws": "Use AKIA" + "ABCDEFGHIJKLMNOP",
            "token github": "Token ghp_" + "a" * 36,
            "chave privada": "-----BEGIN " + "PRIVATE KEY-----",
        }
        for nome, texto in proibidos.items():
            for campo in ("prompt", "expected"):
                with self.subTest(nome=nome, campo=campo):
                    c = caso()
                    c[campo] = texto if campo == "prompt" else [texto]
                    erros = self.mod.validar(doc(c), regressao=True)
                    self.assertTrue(any("sanitiz" in e for e in erros), erros)

    def test_url_de_exemplo_e_aceita(self):
        c = caso(prompt="A API de exemplo fica em https://api.example.com/v1.")
        self.assertEqual(self.mod.validar(doc(c), regressao=True), [])

    def test_cli_modo_regressao(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "d.json"
            arquivo.write_text(json.dumps(doc()), encoding="utf-8")
            ok = subprocess.run([sys.executable, "-I", str(SCRIPT), "--regressao", str(arquivo)],
                                capture_output=True, text=True)
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertIn("sanitização conferida", ok.stdout)
            ruim = copy.deepcopy(doc())
            ruim["cases"][0]["prompt"] = "Veja /home/fulano/x"
            arquivo.write_text(json.dumps(ruim), encoding="utf-8")
            falha = subprocess.run([sys.executable, "-I", str(SCRIPT), "--regressao", str(arquivo)],
                                   capture_output=True, text=True)
            self.assertEqual(falha.returncode, 1)

    def test_suite_versionada_passa(self):
        arquivos = sorted((RAIZ / "evals" / "regressao").glob("*.json"))
        self.assertGreaterEqual(len(arquivos), 3)
        ids = set()
        for arquivo in arquivos:
            with self.subTest(arquivo.name):
                dados = json.loads(arquivo.read_text(encoding="utf-8"))
                self.assertEqual(self.mod.validar(dados, regressao=True), [])
                self.assertTrue(all(c["skill"] == arquivo.stem for c in dados["cases"]))
                for c in dados["cases"]:
                    self.assertNotIn(c["id"], ids)
                    ids.add(c["id"])


if __name__ == "__main__":
    unittest.main()
