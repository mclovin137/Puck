"""Testes do quadro de contexto da tarefa, em diretório temporário."""

import importlib.util
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "contexto-tarefa.py"
SPEC = importlib.util.spec_from_file_location("contexto_tarefa", SCRIPT)
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


class ContextoTarefaTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.raiz = Path(t.name)

    def run_cli(self, *args):
        M.main(["--raiz", str(self.raiz), *args])

    def test_novo_cria_quadro_e_gitignore(self):
        self.run_cli("novo", "t1")
        texto = (self.raiz / ".contexto" / "t1.md").read_text(encoding="utf-8")
        for s in M.SECOES:
            self.assertIn(f"## {s}", texto)
        self.assertIn(".contexto/", (self.raiz / ".gitignore").read_text())

    def test_gitignore_sem_duplicar(self):
        (self.raiz / ".gitignore").write_text("x", encoding="utf-8")
        self.run_cli("novo", "a")
        self.run_cli("novo", "b")
        linhas = (self.raiz / ".gitignore").read_text().splitlines()
        self.assertEqual(linhas, ["x", ".contexto/"])

    def test_anotar_na_secao_certa(self):
        self.run_cli("novo", "t1")
        self.run_cli("anotar", "t1", "decis", "usar X porque Y", "--autor", "ag")
        self.run_cli("anotar", "t1", "Decisões", "segunda", "--autor", "ag")
        linhas = (self.raiz / ".contexto" / "t1.md").read_text().splitlines()
        i = linhas.index("## Decisões")
        self.assertIn("usar X porque Y", linhas[i + 1])
        self.assertIn("segunda", linhas[i + 2])
        self.assertTrue(linhas[i + 1].startswith("- ["))
        self.assertIn("## Arquivos", linhas)

    def test_recusa_segredo(self):
        self.run_cli("novo", "t1")
        for ruim in ("AK" + "IA" + "ABCDEFGHIJKLMNOP", "ghp_" + "a" * 30, "-----BEGIN RSA PRIVATE KEY-----"):
            with self.assertRaises(SystemExit):
                self.run_cli("anotar", "t1", "Estado", ruim)

    def test_secao_e_id_invalidos(self):
        self.run_cli("novo", "t1")
        with self.assertRaises(SystemExit):
            self.run_cli("anotar", "t1", "inexistente", "x")
        with self.assertRaises(SystemExit):
            self.run_cli("novo", "../fora")

    def test_encerrar_apaga(self):
        self.run_cli("novo", "t1")
        self.run_cli("encerrar", "t1")
        self.assertFalse((self.raiz / ".contexto" / "t1.md").exists())
        with self.assertRaises(SystemExit):
            self.run_cli("ler", "t1")


if __name__ == "__main__":
    unittest.main()
