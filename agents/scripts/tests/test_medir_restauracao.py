"""Contrato offline da medição de recuperação do RF13."""
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "agents/templates/ci/ambiente-efemero/medir-restauracao.py"


def checksum(registros):
    return hashlib.sha256(json.dumps(registros).encode("utf-8")).hexdigest()


class MedirRestauracaoTest(unittest.TestCase):
    def setUp(self):
        self.prova = {
            "versao_esquema": 1,
            "commit": "a" * 40,
            "imagem": "sha256:" + "b" * 64,
            "ultima_confirmada": {"sequencia": 3, "instante_ms": 160},
            "ponto_recuperado": {
                "sequencia": 2, "instante_ms": 120, "sha256": checksum([(1,), (2,)]),
            },
            "perda_ms": 200,
            "pronto_ms": 300,
            "sha256_restaurado": checksum([(1,), (2,)]),
            "metas": {"rpo_ms": 40, "rto_ms": 100},
        }

    def executar(self, entrada=None):
        if entrada is None:
            entrada = json.dumps(self.prova).encode("utf-8")
        return subprocess.run([sys.executable, "-IB", str(SCRIPT)], input=entrada,
                              capture_output=True, check=False, timeout=5)

    def test_backup_real_sintetico_e_metas_inclusivas(self):
        with tempfile.TemporaryDirectory() as pasta:
            def registros(conexao):
                return conexao.execute("SELECT id FROM fixture ORDER BY id").fetchall()

            from contextlib import closing
            with (closing(sqlite3.connect(":memory:")) as origem,
                  closing(sqlite3.connect(Path(pasta) / "backup.sqlite")) as backup,
                  closing(sqlite3.connect(":memory:")) as recuperado):
                origem.execute("CREATE TABLE fixture (id INTEGER PRIMARY KEY)")
                origem.executemany("INSERT INTO fixture VALUES (?)", [(1,), (2,)])
                origem.commit()
                self.prova["ponto_recuperado"]["sha256"] = checksum(registros(origem))
                origem.backup(backup)
                origem.execute("INSERT INTO fixture VALUES (3)")
                origem.commit()
                self.assertEqual(len(registros(origem)), 3)
                backup.backup(recuperado)
                self.prova["sha256_restaurado"] = checksum(registros(recuperado))

        saida = self.executar()
        self.assertEqual(saida.returncode, 0, saida.stderr)
        relatorio = json.loads(saida.stdout)
        self.assertEqual(relatorio["commit"], self.prova["commit"])
        self.assertEqual(relatorio["imagem"], self.prova["imagem"])
        self.assertEqual(relatorio["medicoes"], {"rpo_ms": 40, "rto_ms": 100, "registros_perdidos": 1})
        self.assertEqual(relatorio["resultado"], "aprovado")
        self.assertNotIn(self.prova["sha256_restaurado"].encode(), saida.stdout)

    def test_reprova_excesso_de_cada_meta(self):
        for medida in ("rpo_ms", "rto_ms"):
            with self.subTest(medida=medida):
                self.prova["metas"][medida] -= 1
                saida = self.executar()
                self.assertEqual(saida.returncode, 1, saida.stderr)
                self.assertEqual(json.loads(saida.stdout)["resultado"], "reprovado")
                self.prova["metas"][medida] += 1

    def test_checksum_divergente_nao_comprova_recuperacao(self):
        self.prova["sha256_restaurado"] = checksum([(1,), (99,)])
        saida = self.executar()
        self.assertEqual(saida.returncode, 1, saida.stderr)
        relatorio = json.loads(saida.stdout)
        self.assertFalse(relatorio["valores_conferidos"])
        self.assertEqual(relatorio["medicoes"], {
            "rpo_ms": None, "rto_ms": None, "registros_perdidos": None,
        })

    def test_recusa_entrada_inconsistente_ou_incompleta(self):
        for campo, invalido in (
            ("versao_esquema", True), ("commit", "abc123"),
            ("ultima_confirmada", {"sequencia": 2, "instante_ms": 160}),
            ("perda_ms", 100), ("pronto_ms", 199),
            ("metas", {"rpo_ms": 40}), ("sha256_restaurado", None),
        ):
            with self.subTest(campo=campo):
                anterior = self.prova[campo]
                self.prova[campo] = invalido
                saida = self.executar()
                self.assertEqual(saida.returncode, 2, saida.stderr)
                self.assertEqual(saida.stdout, b"")
                self.prova[campo] = anterior

    def test_recusa_json_invalido_ambiguo_ou_acima_do_limite(self):
        json_valido = json.dumps(self.prova).encode("utf-8")
        for entrada in (b"\xff", b"{" + b'"perda_ms": 200,' + json_valido[1:],
                        json_valido + b" " * 16384):
            with self.subTest(tamanho=len(entrada)):
                saida = self.executar(entrada)
                self.assertEqual(saida.returncode, 2, saida.stderr)
                self.assertEqual(saida.stdout, b"")

    def test_instalacao_opcional(self):
        with tempfile.TemporaryDirectory() as pasta:
            destino = Path(pasta) / "scripts/ci/medir-restauracao.py"
            comando = [sys.executable, str(ROOT / "agents/scripts/aplicar-template-projeto.py"),
                       pasta, "--versao", "v0.0.1"]
            subprocess.run(comando, check=True, capture_output=True)
            self.assertFalse(destino.exists())
            subprocess.run(comando + ["--com-estabilidade"], check=True, capture_output=True)
            self.assertEqual(destino.read_bytes(), SCRIPT.read_bytes())
