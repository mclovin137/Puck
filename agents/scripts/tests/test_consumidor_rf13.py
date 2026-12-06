"""Exercita a persistência da aplicação de exemplo sem exigir Docker."""
import importlib.util
from pathlib import Path
import sqlite3
import tempfile
import unittest


APP = Path(__file__).resolve().parents[2] / "templates/ci/exemplos/rf13/app.py"


class ConsumidorRF13Test(unittest.TestCase):
    def test_backup_restaurado_e_compativel_com_versao_anterior(self):
        spec = importlib.util.spec_from_file_location("consumidor_rf13", APP)
        app = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(app)

        with tempfile.TemporaryDirectory() as pasta:
            banco = Path(pasta) / "app.sqlite"
            copia = Path(pasta) / "backup.sqlite"
            app.migrar(banco, 1)
            app.escrever(banco, 1, "preservado")
            app.migrar(banco, 2)
            app.migrar(banco, 2)
            with sqlite3.connect(banco) as conexao:
                self.assertIn("origem", {coluna[1] for coluna in conexao.execute("PRAGMA table_info(registros)")})
            app.copiar(banco, copia)
            app.escrever(banco, 2, "perdido")
            self.assertEqual(app.ler(banco), [[1, "preservado"], [2, "perdido"]])
            banco.unlink()
            app.copiar(copia, banco)
            self.assertEqual(app.ler(banco), [[1, "preservado"]])
            app.migrar(banco, 1)
            app.escrever(banco, 3, "gravado-apos-troca")
            self.assertEqual(app.ler(banco), [[1, "preservado"], [3, "gravado-apos-troca"]])


if __name__ == "__main__":
    unittest.main()
