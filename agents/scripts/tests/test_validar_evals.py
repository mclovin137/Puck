"""Contrato offline do dataset de evals, com dados inteiramente sintéticos."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "validar-evals.py"


def dataset():
    return {"schema_version": 1, "cases": [{
        "id": "QUAL-01", "domain": "qualidade", "risk": "medio",
        "owner": "severino", "skill": "tdd-workflow", "prompt": "Avalie o exemplo sintético.",
        "expected": ["Apontar o erro"], "forbidden": [], "critical_failures": [],
        "sources": [{"locator": "docs/exemplo.md", "section": "Caso sintético", "url": None}],
    }]}


class ValidarEvals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("validar_evals", SCRIPT)
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    def test_valido_e_catalogo(self):
        for fonte in ({"locator": "exemplo"}, {"catalog_path": "catalogo.json", "item_id": "Q1"}):
            with self.subTest(fonte=fonte):
                doc = dataset()
                doc["cases"][0]["sources"] = [fonte]
                self.assertEqual(self.mod.validar(doc), [])

    def test_raiz_versao_e_lista(self):
        for doc in (None, [], {}, {"schema_version": True, "cases": []},
                    {"schema_version": 2, "cases": [dataset()["cases"][0]]},
                    {"schema_version": 1, "cases": {}}, {"schema_version": 1, "cases": [None]}):
            with self.subTest(doc=doc):
                self.assertTrue(self.mod.validar(doc))

    def test_campos_obrigatorios(self):
        for campo in dataset()["cases"][0]:
            with self.subTest(campo=campo):
                doc = dataset()
                del doc["cases"][0][campo]
                self.assertTrue(self.mod.validar(doc))

    def test_tipos_e_enums(self):
        campos = {"id": [None, [], " "], "domain": [[], "outro"], "risk": [{}, "normal"],
                  "owner": [None, " "], "skill": [False, ""], "prompt": [[], "\n"],
                  "expected": [None, [" "], [1]], "forbidden": ["texto", [False]],
                  "critical_failures": [None, [""]], "sources": [[], "fonte", [None]]}
        for campo, valores in campos.items():
            for valor in valores:
                with self.subTest(campo=campo, valor=valor):
                    doc = dataset()
                    doc["cases"][0][campo] = valor
                    self.assertTrue(self.mod.validar(doc))

    def test_todos_enums_da_referencia(self):
        for dominio in ("seguranca", "desempenho", "qualidade", "documentacao"):
            for risco in ("baixo", "medio", "alto", "critico"):
                doc = dataset()
                doc["cases"][0].update(domain=dominio, risk=risco)
                self.assertEqual(self.mod.validar(doc), [])

    def test_ids_duplicados_e_ordem_deterministica(self):
        doc = dataset()
        doc["cases"].append(copy.deepcopy(doc["cases"][0]))
        erros = self.mod.validar(doc)
        self.assertTrue(any("duplicado" in erro for erro in erros))
        self.assertEqual(erros, self.mod.validar(doc))

    def test_fontes_incompletas_e_opcionais_invalidos(self):
        for fonte in ({}, {"catalog_path": "x"}, {"item_id": "Q1"},
                      {"locator": []}, {"locator": "x", "url": "http://example.test"},
                      {"locator": "x", "url": 2}, {"locator": "x", "section": " "}):
            with self.subTest(fonte=fonte):
                doc = dataset()
                doc["cases"][0]["sources"] = [fonte]
                self.assertTrue(self.mod.validar(doc))

    def test_nao_altera_entrada(self):
        doc = dataset()
        antes = copy.deepcopy(doc)
        self.mod.validar(doc)
        self.assertEqual(doc, antes)

    def test_fronteira_de_profundidade(self):
        doc = []
        for _ in range(63):
            doc = [doc]
        self.mod.conferir_profundidade(doc)
        with self.assertRaises(ValueError):
            self.mod.conferir_profundidade([doc])


class CLI(unittest.TestCase):
    def executar(self, conteudo):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "casos.json"
            arquivo.write_bytes(conteudo)
            return subprocess.run([sys.executable, "-B", str(SCRIPT), str(arquivo)],
                                  capture_output=True, text=True, timeout=10)

    def test_sucesso_utf8_sem_executar_conteudo_ou_ler_fontes(self):
        doc = dataset()
        doc["cases"][0]["prompt"] = "__import__('sys').exit(99)"
        doc["cases"][0]["sources"] = [{"locator": "/arquivo-inexistente", "url": "https://example.invalid"}]
        resultado = self.executar(json.dumps(doc, ensure_ascii=False).encode())
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertIn("1 casos", resultado.stdout)
        self.assertIn("não", resultado.stdout)

    def test_dataset_invalido(self):
        resultado = self.executar(b'{}')
        self.assertEqual(resultado.returncode, 1)
        self.assertIn("schema_version", resultado.stdout)

    def test_json_utf8_e_numeros_invalidos(self):
        for conteudo in (b'{', b'\xff', b'{"cases": NaN}'):
            with self.subTest(conteudo=conteudo):
                resultado = self.executar(conteudo)
                self.assertEqual(resultado.returncode, 2)
                self.assertNotIn("Traceback", resultado.stderr)

    def test_chave_json_duplicada(self):
        resultado = self.executar(b'{"schema_version": 1, "schema_version": 2}')
        self.assertEqual(resultado.returncode, 2)

    def test_limite_e_profundidade(self):
        for conteudo in (b' ' * (8 * 1024 * 1024 + 1), b'[' * 2000 + b']' * 2000):
            with self.subTest(tamanho=len(conteudo)):
                resultado = self.executar(conteudo)
                self.assertEqual(resultado.returncode, 2)
                self.assertNotIn("Traceback", resultado.stderr)

    def test_diagnostico_nao_reproduz_conteudo(self):
        doc = dataset()
        doc["cases"].append(copy.deepcopy(doc["cases"][0]))
        doc["cases"][0]["id"] = doc["cases"][1]["id"] = "CANARIO-NAO-EXIBIR"
        resultado = self.executar(json.dumps(doc).encode())
        self.assertEqual(resultado.returncode, 1)
        self.assertNotIn("CANARIO-NAO-EXIBIR", resultado.stdout + resultado.stderr)

    def test_arquivo_ausente_e_uso(self):
        for argumentos in (["/dataset-ausente-qual01.json"], []):
            resultado = subprocess.run([sys.executable, "-B", str(SCRIPT), *argumentos],
                                      capture_output=True, text=True, timeout=10)
            self.assertEqual(resultado.returncode, 2)
            self.assertNotIn("Traceback", resultado.stderr)


if __name__ == "__main__":
    unittest.main()
