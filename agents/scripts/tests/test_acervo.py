"""Contrato offline do leitor instalado em projetos consumidores."""

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


AGENTS = Path(__file__).resolve().parents[2]
LEITOR = AGENTS / "templates/acervo/acervo.py"
APLICADOR = AGENTS / "scripts/aplicar-template-projeto.py"
DOCUMENTO = "Projeto/Guia.md"


class AcervoTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.raiz = Path(temp.name)
        self.vault = self.raiz / "vault"
        self.vault.mkdir()
        self.projeto = self.raiz / "consumidor"
        self.projeto.mkdir()
        fonte = "a" * 40
        self.git("init", "-q")
        self.blob(DOCUMENTO, "# Guia\n## Confiabilidade\nO ensaio comprova restauração.\n## Outro\nSeção separada.\n")
        self.blob("00 - Puck IA.md", "# Índice\n")
        self.blob("Projeto/Fora.md", "# Documento fora do lock\n")
        docs = [{"source_path": "guia.md", "vault_path": DOCUMENTO, "sha256": self.hash(DOCUMENTO)}]
        self.blob("manifesto.json", json.dumps({"schema": 2, "source_commit": fonte, "canonical_documents": docs}))
        self.git("add", ".")
        self.git("-c", "user.name=Teste", "-c", "user.email=teste@example.test", "commit", "-qm", "Snapshot")
        self.lock = {"schema": 2, "repository": "https://github.com/mclovin137/puck-ia.git",
                     "branch": "backup/conhecimento-puck-ia", "commit": self.git("rev-parse", "HEAD"),
                     "source_commit": fonte, "manifesto": {"path": "manifesto.json", "sha256": self.hash("manifesto.json")},
                     "index": {"path": "00 - Puck IA.md", "sha256": self.hash("00 - Puck IA.md")}, "documents": docs}

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.vault, text=True, timeout=10).strip()

    def blob(self, nome, texto):
        arquivo = self.vault / nome
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(texto, encoding="utf-8")

    def hash(self, nome):
        return hashlib.sha256((self.vault / nome).read_bytes()).hexdigest()

    def consultar(self, *args, bruto=None):
        (self.projeto / ".acervo.json").write_text(bruto if bruto is not None else json.dumps(self.lock), encoding="utf-8")
        return subprocess.run([sys.executable, "-IB", str(LEITOR), "--vault", str(self.vault), *args],
                              cwd=self.projeto, capture_output=True, text=True, timeout=15)

    def test_busca_sumario_e_secao_do_snapshot_fixado(self):
        self.blob(DOCUMENTO, "Mudança local fora do snapshot.\n")
        busca = self.consultar("buscar", "restauracao")
        self.assertEqual(busca.returncode, 0, busca.stderr)
        self.assertIn(DOCUMENTO, busca.stdout)
        sumario = self.consultar("ler", "guia.md", "--sumario")
        self.assertEqual(sumario.returncode, 0, sumario.stderr)
        self.assertIn("Confiabilidade", sumario.stdout)
        self.assertNotIn("O ensaio", sumario.stdout)
        secao = self.consultar("ler", DOCUMENTO, "--secao", "confiabilidade")
        self.assertEqual(secao.returncode, 0, secao.stderr)
        self.assertIn("O ensaio comprova restauração.", secao.stdout)
        self.assertNotIn("Seção separada", secao.stdout)

    def test_recusa_fora_do_lock_e_hash_divergente(self):
        fora = self.consultar("ler", "Projeto/Fora.md")
        self.assertNotEqual(fora.returncode, 0)
        self.assertIn("lock", fora.stderr)
        self.assertEqual(fora.stdout, "")
        self.lock["documents"][0]["sha256"] = "0" * 64
        divergente = self.consultar("buscar", "Guia")
        self.assertEqual(divergente.returncode, 1)
        self.assertIn("SHA-256 divergente", divergente.stderr)
        self.assertEqual(divergente.stdout, "")

    def test_recusa_lock_malformado_e_duplicado(self):
        for bruto in ('{"schema": 2}', '{"schema":1,"schema":2}', '{'):
            with self.subTest(bruto=bruto):
                proc = self.consultar("verificar", bruto=bruto)
                self.assertEqual(proc.returncode, 1)
                self.assertEqual(proc.stdout, "")
                self.assertIn("Erro no acervo", proc.stderr)

    def test_instala_so_com_opt_in(self):
        comando = [sys.executable, "-IB", str(APLICADOR), str(self.projeto)]
        for opt in ([], ["--com-acervo"]):
            proc = subprocess.run([*comando, *opt], capture_output=True, text=True, timeout=15)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            destino = self.projeto / "scripts/acervo.py"
            self.assertEqual(destino.is_file(), bool(opt))
        self.assertEqual(destino.read_bytes(), LEITOR.read_bytes())


if __name__ == "__main__":
    unittest.main()
