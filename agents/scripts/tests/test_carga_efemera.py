"""Contrato do ensaio de carga do projeto consumidor."""
import http.server
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "agents/templates/ci/carga/executar.py"


class AplicacaoSintetica(http.server.BaseHTTPRequestHandler):
    caminhos = []

    def do_GET(self):
        self.caminhos.append(self.path)
        if self.path == "/redirecionar":
            self.send_response(302)
            self.send_header("Location", "/fixture")
        elif self.path == "/incompleto":
            self.wfile.write(b"HTTP/1.1 200 OK\r\n")
            return
        else:
            self.send_response(204)
        self.end_headers()

    def log_message(self, *_):
        pass


class CargaEfemeraTest(unittest.TestCase):
    def setUp(self):
        AplicacaoSintetica.caminhos.clear()
        servidor = http.server.HTTPServer(("127.0.0.1", 0), AplicacaoSintetica)
        self.porta = servidor.server_port
        thread = threading.Thread(target=servidor.serve_forever, args=(0.01,), daemon=True)
        thread.start()

        def encerrar():
            servidor.shutdown()
            servidor.server_close()
            thread.join()

        self.addCleanup(encerrar)

    def rodar_carga(self, caminho, *opcoes):
        return subprocess.run(
            [sys.executable, "-IB", str(SCRIPT), "--porta", str(self.porta),
             "--caminho", caminho, "--duracao", "1", "--taxa", "2",
             "--p95-ms", "1000", "--p99-ms", "1000", "--erros-pct", "0", *opcoes],
            capture_output=True, text=True, timeout=5, check=False,
        )

    def test_cenario_local_aprovado(self):
        saida = self.rodar_carga("/fixture")
        self.assertEqual(saida.returncode, 0, saida.stderr)
        relatorio = json.loads(saida.stdout)
        self.assertEqual(relatorio["versao_esquema"], 1)
        self.assertEqual(relatorio["resultado"], "aprovado")
        self.assertEqual(relatorio["medicoes"]["sucessos"], 2)
        self.assertGreaterEqual(relatorio["medicoes"]["p99_ms"], relatorio["medicoes"]["p95_ms"])
        self.assertEqual(AplicacaoSintetica.caminhos, ["/fixture", "/fixture"])

    def test_redirecionamento_conta_como_erro(self):
        saida = self.rodar_carga("/redirecionar")
        self.assertEqual(saida.returncode, 1, saida.stderr)
        relatorio = json.loads(saida.stdout)
        self.assertEqual(relatorio["resultado"], "reprovado")
        self.assertEqual(relatorio["medicoes"]["erros_pct"], 100)
        self.assertIsNone(relatorio["medicoes"]["p95_ms"])
        self.assertEqual(AplicacaoSintetica.caminhos, ["/redirecionar", "/redirecionar"])

    def test_2xx_incompleto_nao_aprova_mesmo_com_tolerancia_total(self):
        saida = self.rodar_carga("/incompleto", "--erros-pct", "100")
        self.assertEqual(saida.returncode, 1, saida.stderr)
        self.assertEqual(json.loads(saida.stdout)["medicoes"]["falhas"], 2)

    def test_recusa_taxa_acima_do_limite_e_meta_nao_finita(self):
        for opcao in (("--taxa", "21"), ("--p99-ms", "inf"), ("--erros-pct", "nan")):
            with self.subTest(opcao=opcao):
                saida = self.rodar_carga("/fixture", *opcao)
                self.assertEqual(saida.returncode, 2)
        self.assertEqual(AplicacaoSintetica.caminhos, [])

    def test_recusa_alvo_absoluto_e_controles(self):
        for caminho in ("http://example.invalid/", "//example.invalid/", "/a\r\nb"):
            with self.subTest(caminho=caminho):
                saida = self.rodar_carga(caminho)
                self.assertEqual(saida.returncode, 2)
                self.assertEqual(saida.stdout, "")
        self.assertEqual(AplicacaoSintetica.caminhos, [])

    def test_instalacao_opcional(self):
        with tempfile.TemporaryDirectory() as pasta:
            destino = Path(pasta) / "scripts/ci/carga.py"
            comando = [sys.executable, str(ROOT / "agents/scripts/aplicar-template-projeto.py"),
                       pasta, "--versao", "v0.0.1"]
            subprocess.run(comando, check=True, capture_output=True)
            self.assertFalse(destino.exists())
            subprocess.run(comando + ["--com-estabilidade"], check=True, capture_output=True)
            self.assertEqual(destino.read_bytes(), SCRIPT.read_bytes())

    def test_atraso_perde_slots_sem_compensar_com_rajada(self):
        spec = importlib.util.spec_from_file_location("carga", SCRIPT)
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        instante = 0.0
        inicios = []

        def dormir(duracao):
            nonlocal instante
            instante += duracao

        def consultar(*_):
            inicios.append(instante)
            dormir(0.61 if len(inicios) == 1 else 0.01)
            return True

        with (patch.object(modulo.time, "monotonic", side_effect=lambda: instante),
              patch.object(modulo.time, "sleep", side_effect=dormir),
              patch.object(modulo, "consultar", side_effect=consultar)):
            medicoes = modulo.medir(self.porta, "/fixture", duracao=1, taxa=4)
        self.assertEqual(inicios, [0, 0.75])
        self.assertEqual(medicoes["perdidas"], 2)
        self.assertEqual(medicoes["erros_pct"], 50)


if __name__ == "__main__":
    unittest.main()
