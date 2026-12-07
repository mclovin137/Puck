"""Contrato da evidência offline de rollback do RF13."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "agents/templates/ci/ambiente-efemero/conferir-rollback.py"


def checksum(valor):
    return hashlib.sha256(valor.encode()).hexdigest()


class ConferirRollbackTest(unittest.TestCase):
    def setUp(self):
        anterior = {"commit": "b" * 40, "imagem": "sha256:" + "2" * 64}
        self.prova = {
            "versao_esquema": 1,
            "candidato": {"commit": "a" * 40, "imagem": "sha256:" + "1" * 64},
            "anterior": anterior,
            "observado": anterior.copy(),
            "estrategia_dados": "restaurar",
            "saude": True,
            "leitura": {"esperado": checksum("prévio"), "observado": checksum("prévio")},
            "escrita": {
                "chave_ausente_antes": True,
                "esperado": checksum("novo"), "relido": checksum("novo"),
            },
        }

    def executar(self, entrada=None):
        if entrada is None:
            entrada = json.dumps(self.prova).encode()
        return subprocess.run([sys.executable, "-IB", str(SCRIPT)], input=entrada,
                              capture_output=True, check=False, timeout=5)

    def test_confere_leitura_e_escrita_em_fixture_restaurada(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "restaurado.sqlite"
            with (closing(sqlite3.connect(":memory:")) as origem,
                  closing(sqlite3.connect(arquivo)) as restaurado):
                origem.execute("CREATE TABLE fixture (id INTEGER PRIMARY KEY, valor TEXT)")
                origem.execute("INSERT INTO fixture VALUES (1, 'prévio')")
                origem.commit()
                origem.backup(restaurado)
                valor, = restaurado.execute("SELECT valor FROM fixture WHERE id=1").fetchone()
                self.prova["leitura"]["observado"] = checksum(valor)
                ausente = restaurado.execute("SELECT 1 FROM fixture WHERE id=2").fetchone()
                self.prova["escrita"]["chave_ausente_antes"] = ausente is None
                restaurado.execute("INSERT INTO fixture VALUES (2, 'novo')")
                restaurado.commit()
            with closing(sqlite3.connect(arquivo)) as leitura:
                valor, = leitura.execute("SELECT valor FROM fixture WHERE id=2").fetchone()
                self.prova["escrita"]["relido"] = checksum(valor)

        saida = self.executar()
        self.assertEqual(saida.returncode, 0, saida.stderr)
        relatorio = json.loads(saida.stdout)
        for campo in ("candidato", "anterior", "observado", "estrategia_dados"):
            self.assertEqual(relatorio[campo], self.prova[campo])
        self.assertEqual(relatorio["resultado"], "aprovado")
        self.assertTrue(all(relatorio["verificacoes"].values()))
        self.assertNotIn(checksum("prévio").encode(), saida.stdout)
        self.assertNotIn(checksum("novo").encode(), saida.stdout)

    def test_reprova_cada_condicao_independentemente(self):
        for objeto, campo, valor, verificacao in (
            ("observado", "commit", "c" * 40, "versao_anterior"),
            ("observado", "imagem", "sha256:" + "3" * 64, "versao_anterior"),
            ("candidato", "imagem", self.prova["anterior"]["imagem"], "versao_anterior"),
            ("candidato", "commit", self.prova["anterior"]["commit"], "versao_anterior"),
            (None, "saude", False, "saude"),
            ("leitura", "observado", checksum("outro"), "leitura"),
            ("leitura", "observado", None, "leitura"),
            ("escrita", "relido", checksum("outro"), "escrita"),
            ("escrita", "relido", None, "escrita"),
            ("escrita", "chave_ausente_antes", False, "escrita"),
        ):
            with self.subTest(objeto=objeto, campo=campo):
                alvo = self.prova if objeto is None else self.prova[objeto]
                anterior = alvo[campo]
                alvo[campo] = valor
                saida = self.executar()
                alvo[campo] = anterior
                self.assertEqual(saida.returncode, 1, saida.stderr)
                relatorio = json.loads(saida.stdout)
                self.assertEqual(relatorio["resultado"], "reprovado")
                self.assertFalse(relatorio["verificacoes"][verificacao])

    def test_recusa_prova_invalida_sem_repetir_a_entrada(self):
        valida = json.dumps(self.prova).encode()
        for entrada in (
            b"\xff", valida + b" " * 16384,
            b'{"saude": false,' + valida[1:],
            valida.replace(b'"versao_esquema": 1', b'"versao_esquema": true'),
            valida.replace(b'"saude": true', b'"saude": 1'),
            valida.replace(b'"saude": true,', b'"extra": "valor privado",'),
            valida.replace(b'"restaurar"', b'"valor privado"'),
            valida.replace(checksum("novo").encode(), b"valor privado"),
            valida.replace(self.prova["anterior"]["imagem"].encode(), b"imagem:tag"),
        ):
            with self.subTest(tamanho=len(entrada)):
                saida = self.executar(entrada)
                self.assertEqual(saida.returncode, 2)
                self.assertEqual(saida.stdout, b"")
                self.assertNotIn(b"valor privado", saida.stderr)
                self.assertIn("inválida".encode(), saida.stderr)

    def test_instalacao_opcional(self):
        with tempfile.TemporaryDirectory() as pasta:
            destino = Path(pasta) / "scripts/ci/conferir-rollback.py"
            comando = [sys.executable, str(ROOT / "agents/scripts/aplicar-template-projeto.py"),
                       pasta, "--versao", "v0.0.1"]
            subprocess.run(comando, check=True, capture_output=True, timeout=10)
            self.assertFalse(destino.exists())
            subprocess.run(comando + ["--com-estabilidade"], check=True,
                           capture_output=True, timeout=10)
            self.assertEqual(destino.read_bytes(), SCRIPT.read_bytes())
