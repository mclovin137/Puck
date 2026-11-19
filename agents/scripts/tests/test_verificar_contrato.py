import importlib.util
import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2] / "templates" / "contrato"
spec = importlib.util.spec_from_file_location("verificar_contrato", RAIZ / "verificar-contrato.py")
vc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vc)


class Falso(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _enviar(self, status, corpo, tipo="application/json; charset=utf-8", bruto=None):
        dados = bruto if bruto is not None else json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def do_GET(self):
        if self.path == "/saude":
            self._enviar(200, {"status": "ok"})
        elif self.path == "/mojibake":
            self._enviar(422, None, bruto='{"erro":{"mensagem":"descriÃ§Ã£o"}}'.encode("utf-8"))
        elif self.path == "/latin1":
            self._enviar(422, None, tipo="application/json; charset=latin-1", bruto='{"erro":"descrição"}'.encode("latin-1"))
        else:
            self._enviar(422, {"erro": {"codigo": "validacao", "mensagem": "descrição obrigatória"}})


class VerificarContratoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), Falso)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def rodar(self, caminho, espera):
        return vc.rodar({"casos": [{"nome": "c", "caminho": caminho, "espera": espera}]}, self.base)[0][1]

    def test_caso_que_passa(self):
        self.assertEqual(self.rodar("/saude", {"status": 200, "campos_obrigatorios": ["status"], "utf8": True}), [])

    def test_envelope_de_erro_utf8_passa(self):
        esp = {"status": 422, "utf8": True, "campos_obrigatorios": ["erro.codigo", "erro.mensagem"],
               "json_igual": {"erro.codigo": "validacao"}, "texto_contem": ["descrição"]}
        self.assertEqual(self.rodar("/erro", esp), [])

    def test_status_e_campo_ausente_falham(self):
        f = self.rodar("/saude", {"status": 201, "campos_obrigatorios": ["versao"]})
        self.assertTrue(any("status 200" in x for x in f) and any("versao" in x for x in f))

    def test_mojibake_e_charset_errado_falham(self):
        self.assertTrue(any("mojibake" in x for x in self.rodar("/mojibake", {"utf8": True})))
        self.assertTrue(any("charset" in x for x in self.rodar("/latin1", {"utf8": True})))

    def test_alvo_remoto_recusado_e_conexao_recusada_e_falha_do_caso(self):
        with self.assertRaises(ValueError):
            vc.rodar({"casos": []}, "http://example.com")
        r = vc.rodar({"casos": [{"nome": "x", "caminho": "/", "espera": {"status": 200}}]}, "http://127.0.0.1:1", timeout=2)
        self.assertTrue(r[0][1])

    def test_caso_cli_e_main_com_exemplo_minimo(self):
        casos = {"casos": [{"nome": "cli", "comando": [sys.executable, "-c", "import sys; sys.exit(3)"], "espera": {"codigo": 3}}]}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "c.json"
            p.write_text(json.dumps(casos), encoding="utf-8")
            self.assertEqual(vc.main([str(p)]), 0)
            casos["casos"][0]["espera"]["codigo"] = 0
            p.write_text(json.dumps(casos), encoding="utf-8")
            self.assertEqual(vc.main([str(p)]), 1)
            p.write_text("lixo", encoding="utf-8")
            self.assertEqual(vc.main([str(p)]), 2)

    def test_exemplo_versionado_e_json_valido_com_chaves_esperadas(self):
        ex = json.loads((RAIZ / "casos.exemplo.json").read_text(encoding="utf-8"))
        self.assertTrue(all("nome" in c and "espera" in c for c in ex["casos"]))


if __name__ == "__main__":
    unittest.main()
