"""Exercita a persistência da aplicação de exemplo sem exigir Docker."""
import importlib.util
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch


EXEMPLO = Path(__file__).resolve().parents[2] / "templates/ci/exemplos/rf13"


def importar(nome):
    spec = importlib.util.spec_from_file_location(nome, EXEMPLO / f"{nome}.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class ConsumidorRF13Test(unittest.TestCase):
    def test_backup_restaurado_e_compativel_com_versao_anterior(self):
        app = importar("app")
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

    def test_ensaio_instala_clis_e_cria_revisoes_no_consumidor_temporario(self):
        ensaio = importar("ensaiar")
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            externo = raiz / "git-externo"
            repo = raiz / "consumidor"
            with patch.dict(os.environ, {"GIT_DIR": str(externo)}):
                fonte = ensaio.preparar_consumidor(repo, "python@sha256:" + "a" * 64)
                anterior = ensaio.commitar(repo, fonte, 1)
                candidato = ensaio.commitar(repo, fonte, 2)
            self.assertFalse(externo.exists())
            self.assertRegex(anterior, r"^[0-9a-f]{40}$")
            self.assertRegex(candidato, r"^[0-9a-f]{40}$")
            self.assertNotEqual(anterior, candidato)
            for nome in ("ambiente-efemero", "medir-restauracao", "conferir-rollback", "conferir-evidencias"):
                self.assertTrue((repo / f"scripts/ci/{nome}.py").is_file())


if __name__ == "__main__":
    unittest.main()
