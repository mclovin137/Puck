import importlib.util
import json
import sys
import tempfile
import threading
import time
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
        elif self.path == "/redir":
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{OUTRO.server_port}/alvo")
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif self.path == "/grande":
            self._enviar(200, None, bruto=b"x" * 5000)
        elif self.path == "/lento":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            for _ in range(20):
                try:
                    self.wfile.write(b" ")
                    self.wfile.flush()
                except OSError:
                    return
                time.sleep(0.1)
        elif self.path == "/ctl":
            self._enviar(200, {}, tipo="application/json; x=\x1b[31mVERMELHO")
        else:
            self._enviar(422, {"erro": {"codigo": "validacao", "mensagem": "descrição obrigatória"}})


class Outro(BaseHTTPRequestHandler):
    acessos = 0

    def log_message(self, *a):
        pass

    def do_GET(self):
        Outro.acessos += 1
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()


OUTRO = HTTPServer(("127.0.0.1", 0), Outro)
threading.Thread(target=OUTRO.serve_forever, daemon=True).start()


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

    def caso(self, caminho="/saude", **extra):
        return {"casos": [{"nome": "c", "caminho": caminho, "espera": {"status": 200}, **extra}]}

    def test_base_vazia_e_caminho_absoluto_recusados(self):
        for base in ("", None):
            with self.assertRaises(ValueError):
                vc.rodar(self.caso(), base)
        with self.assertRaises(ValueError):
            vc.rodar(self.caso("http://example.com/x"), self.base)

    def test_caminho_que_altera_o_host_e_recusado(self):
        for cam in (".evil.example/x", "@evil.example/x", "saude", "/a\nb"):
            with self.assertRaises(ValueError, msg=cam):
                vc.rodar(self.caso(cam), "http://localhost")

    def test_host_com_sufixo_recusado_e_remoto_so_com_permissao(self):
        for base in ("http://localhost.evil.example", "http://127.0.0.1.evil.example", "http://evil-localhost"):
            with self.assertRaises(ValueError, msg=base):
                vc.rodar(self.caso(), base)

    def test_redirect_nao_e_seguido(self):
        antes = Outro.acessos
        r = vc.rodar({"casos": [{"nome": "r", "caminho": "/redir", "cabecalhos": {"Authorization": "x"}, "espera": {"status": 200}}]}, self.base)
        self.assertTrue(any("status 302" in x for x in r[0][1]))
        self.assertEqual(Outro.acessos, antes)

    def test_proxy_do_ambiente_e_ignorado(self):
        import os
        os.environ["HTTP_PROXY"] = os.environ["http_proxy"] = "http://127.0.0.1:1"
        try:
            self.assertEqual(self.rodar("/saude", {"status": 200}), [])
        finally:
            del os.environ["HTTP_PROXY"], os.environ["http_proxy"]

    def test_corpo_acima_do_limite_falha(self):
        r = vc.rodar({"casos": [{"nome": "g", "caminho": "/grande", "espera": {"status": 200}}]}, self.base, limite=1000)
        self.assertTrue(any("limite" in x for x in r[0][1]))
        self.assertEqual(vc.rodar({"casos": [{"nome": "g", "caminho": "/grande", "espera": {"status": 200}}]}, self.base, limite=6000)[0][1], [])

    def test_prazo_total_por_caso(self):
        t = time.monotonic()
        r = vc.rodar({"casos": [{"nome": "l", "caminho": "/lento", "espera": {"status": 200}}]}, self.base, timeout=0.5)
        self.assertLess(time.monotonic() - t, 1.5)
        self.assertTrue(any("prazo" in x for x in r[0][1]))

    def test_content_type_ecoado_e_sanitizado(self):
        f = self.rodar("/ctl", {"content_type_contem": "inexistente"})
        self.assertTrue(f and not any("\x1b" in x for x in f))

    def test_cli_saida_limitada_comando_lista_e_config_vazia(self):
        c = {"casos": [{"nome": "o", "comando": [sys.executable, "-c", "print('x'*100000)"], "espera": {"codigo": 0}}]}
        self.assertTrue(any("limite" in x for x in vc.rodar(c, limite=1000)[0][1]))
        with self.assertRaises(ValueError):
            vc.rodar({"casos": [{"nome": "s", "comando": "echo oi", "espera": {"codigo": 0}}]})
        for ruim in ({"casos": []}, {"casos": [{"nome": "x", "caminho": "/"}]}, {"casos": [{"nome": "x", "caminho": "/", "espera": {}}]}):
            with self.assertRaises(ValueError):
                vc.rodar(ruim, self.base)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "c.json"
            p.write_text('{"casos": []}', encoding="utf-8")
            self.assertEqual(vc.main([str(p)]), 2)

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
