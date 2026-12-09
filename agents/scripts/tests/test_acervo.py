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
DOCUMENTO_PUCK = "Engenharia/Guia.md"
REPOSITORIO_PUCK = "https://github.com/exemplo/base-puck.git"


class AcervoTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.raiz = Path(temp.name)
        self.vault = self.raiz / "vault"
        self.vault.mkdir()
        self.projeto = self.raiz / "consumidor"
        self.projeto.mkdir()
        self.git("init", "-q")
        self.blob("Projeto/Fora.md", "# Documento fora do lock\n")
        self.criar_snapshot()

    def criar_snapshot(self, *, schema=2):
        fonte = "a" * 40
        documento = DOCUMENTO_PUCK if schema == 3 else DOCUMENTO
        indice = "00 - Puck.md" if schema == 3 else "00 - Puck IA.md"
        repositorio = REPOSITORIO_PUCK if schema == 3 else "https://github.com/mclovin137/puck-ia.git"
        branch = "main" if schema == 3 else "backup/conhecimento-puck-ia"
        self.blob(documento, "# Guia\n## Confiabilidade\nO ensaio comprova restauração.\n## Outro\nSeção separada.\n")
        self.blob(indice, "# Índice\n")
        docs = [{"source_path": "guia.md", "vault_path": documento, "sha256": self.hash(documento)}]
        self.blob("manifesto.json", json.dumps({"schema": schema, "source_commit": fonte, "canonical_documents": docs}))
        self.git("add", ".")
        self.git("-c", "user.name=Teste", "-c", "user.email=teste@example.test", "commit", "-qm", "Snapshot")
        self.lock = {"schema": schema, "repository": repositorio,
                     "branch": branch, "commit": self.git("rev-parse", "HEAD"),
                     "source_commit": fonte, "manifesto": {"path": "manifesto.json", "sha256": self.hash("manifesto.json")},
                     "index": {"path": indice, "sha256": self.hash(indice)}, "documents": docs}

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.vault, text=True, timeout=10).strip()

    def blob(self, nome, texto):
        arquivo = self.vault / nome
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(texto, encoding="utf-8")

    def hash(self, nome):
        return hashlib.sha256((self.vault / nome).read_bytes()).hexdigest()

    def consultar(self, *args, bruto=None, repositorio=None):
        (self.projeto / ".acervo.json").write_text(bruto if bruto is not None else json.dumps(self.lock), encoding="utf-8")
        origem = ["--repositorio-acervo", repositorio] if repositorio is not None else []
        return subprocess.run([sys.executable, "-IB", str(LEITOR), "--vault", str(self.vault), *origem, *args],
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

    def test_le_base_do_puck_com_origem_explicita_e_blobs_fixados(self):
        self.criar_snapshot(schema=3)
        self.blob(DOCUMENTO_PUCK, "Mudança local fora do snapshot.\n")
        busca = self.consultar("buscar", "restauracao", repositorio=REPOSITORIO_PUCK)
        self.assertEqual(busca.returncode, 0, busca.stderr)
        self.assertIn(DOCUMENTO_PUCK, busca.stdout)
        secao = self.consultar("ler", DOCUMENTO_PUCK, "--secao", "Confiabilidade", repositorio=REPOSITORIO_PUCK)
        self.assertEqual(secao.returncode, 0, secao.stderr)
        self.assertIn("O ensaio comprova restauração.", secao.stdout)

    def test_recusa_origem_ausente_incorreta_ou_aberta_no_schema_tres(self):
        self.criar_snapshot(schema=3)
        for origem in (None, "https://github.com/exemplo/outra-base.git", "file:///tmp/base.git"):
            with self.subTest(origem=origem):
                if origem and origem.startswith("file:"):
                    self.lock["repository"] = origem
                proc = self.consultar("verificar", repositorio=origem)
                self.assertEqual(proc.returncode, 1, proc.stderr)
                self.assertIn("origem", proc.stderr)
                self.assertEqual(proc.stdout, "")

    def test_schema_tres_recusa_branch_indice_area_e_hash_divergentes(self):
        self.criar_snapshot(schema=3)
        for campo, diferenca, erro in (
            ("branch", "outra", "branch"),
            ("index", self.lock["index"] | {"path": "00 - Puck IA.md"}, "índice"),
            ("documents", [self.lock["documents"][0] | {"vault_path": DOCUMENTO}], "área autorizada"),
            ("documents", [self.lock["documents"][0] | {"sha256": "0" * 64}], "SHA-256 divergente"),
        ):
            with self.subTest(campo=campo, erro=erro):
                bruto = json.dumps(self.lock | {campo: diferenca})
                proc = self.consultar("verificar", bruto=bruto, repositorio=REPOSITORIO_PUCK)
                self.assertEqual(proc.returncode, 1, proc.stderr)
                self.assertIn(erro, proc.stderr)
                self.assertEqual(proc.stdout, "")

    def test_origem_explicita_nao_redefine_o_repositorio_legado(self):
        proc = self.consultar("verificar", repositorio=self.lock["repository"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        proc = self.consultar("verificar", repositorio=REPOSITORIO_PUCK)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("origem", proc.stderr)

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
