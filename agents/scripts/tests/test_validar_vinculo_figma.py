"""v1.13.0, fatia 1: contrato de docs/design/figma.json e validador offline."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "validar-vinculo-figma.py"
SHA = "a" * 40
# Montado em tempo de execução: um literal com cara de chave dispara a regra generic-api-key do gitleaks.
ARQUIVO_FIGMA = "".join(("Arquivo", "Teste", "0001"))


def item(**campos):
    base = {"documento": "docs/arquitetura/c4.md", "fonte": "repositorio", "file_key": ARQUIVO_FIGMA,
            "node_id": "12:34", "finalidade": "diagrama C4 de contexto", "sincronizado_em": SHA}
    base.update(campos)
    return base


class ValidarVinculoFigmaTest(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name)
        (self.raiz / "docs/arquitetura").mkdir(parents=True)
        (self.raiz / "docs/arquitetura/c4.md").write_text("# C4\n", encoding="utf-8")
        (self.raiz / "docs/design").mkdir(parents=True)
        (self.raiz / "docs/design/login.md").write_text("# Login\n", encoding="utf-8")

    def gravar(self, dados):
        destino = self.raiz / "docs/design/figma.json"
        destino.write_text(json.dumps(dados) if not isinstance(dados, str) else dados, encoding="utf-8")
        return destino

    def rodar(self, *extra):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), "--raiz", str(self.raiz), *extra],
                              capture_output=True, text=True, timeout=30)

    def erros(self, dados, *extra):
        self.gravar(dados)
        proc = self.rodar(*extra)
        return proc.returncode, proc.stdout + proc.stderr

    def test_vinculo_valido_com_as_duas_fontes(self):
        codigo, saida = self.erros({"versao": 1, "itens": [
            item(), item(documento="docs/design/login.md", fonte="figma", node_id="56:78",
                         finalidade="tela de login", sincronizado_em=None)]})
        self.assertEqual(codigo, 0, saida)
        self.assertIn("2 item(ns)", saida)

    def test_sem_arquivo_e_ok_com_aviso(self):
        proc = self.rodar()
        self.assertEqual(proc.returncode, 0)
        self.assertIn("sem vínculo", proc.stdout)

    def test_campos_e_formatos(self):
        casos = {
            "fonte": item(fonte="canva"),
            "file_key": item(file_key="abc/../x"),
            "node_id": item(node_id="12-34"),
            "sincronizado_em": item(sincronizado_em="main"),
            "finalidade": item(finalidade=""),
            "documento absoluto": item(documento="/etc/passwd"),
            "documento com ..": item(documento="docs/../../x.md"),
            "campo extra": {**item(), "url": "https://figma.com/x"},
            "campo faltando": {k: v for k, v in item().items() if k != "fonte"},
        }
        for nome, valor in casos.items():
            with self.subTest(nome):
                codigo, saida = self.erros({"versao": 1, "itens": [valor]})
                self.assertEqual(codigo, 1, saida)

    def test_documento_de_origem_ausente(self):
        codigo, saida = self.erros({"versao": 1, "itens": [item(documento="docs/nao-existe.md")]})
        self.assertEqual(codigo, 1)
        self.assertIn("documento ausente", saida)

    def test_no_duplicado(self):
        codigo, saida = self.erros({"versao": 1, "itens": [item(), item(documento="docs/design/login.md")]})
        self.assertEqual(codigo, 1)
        self.assertIn("duplicado", saida)

    def test_versao_e_raiz(self):
        for dados in ({"versao": 2, "itens": []}, {"itens": []}, [], '{"versao": 1, "versao": 1, "itens": []}',
                      "não é json"):
            with self.subTest(dados=str(dados)[:30]):
                codigo, _ = self.erros(dados)
                self.assertEqual(codigo, 1)

    def test_repositorio_publico_avisa(self):
        codigo, saida = self.erros({"versao": 1, "itens": [item()]}, "--repositorio-publico")
        self.assertEqual(codigo, 0)
        self.assertIn("compartilhamento restrito", saida)

    def test_documento_symlink_e_recusado(self):
        (self.raiz / "docs/link.md").symlink_to("/etc/hostname")
        codigo, saida = self.erros({"versao": 1, "itens": [item(documento="docs/link.md")]})
        self.assertEqual(codigo, 1, saida)

    def test_json_grande_demais(self):
        codigo, _ = self.erros("{" + " " * (300 * 1024) + "}")
        self.assertEqual(codigo, 1)

    def test_versao_booleana_e_tipos_invalidos_em_file_key_e_finalidade(self):
        codigo, _ = self.erros({"versao": True, "itens": []})
        self.assertEqual(codigo, 1)
        for caso in (
            item(file_key=["nao", "hashavel"]),
            item(node_id={"a": 1}),
            item(finalidade="   "),
            item(finalidade="ok\x7f"),
            item(finalidade="ok\u202e"),
            item(documento="."),
            item(documento="docs/./arquitetura/c4.md"),
            item(documento=".GIT/config"),
            item(documento=".PUCK/gates.json"),
            item(documento="docs/arquitetura/c4.md/sub"),
            item(documento="docs/arquitetura"),
        ):
            with self.subTest(caso=caso):
                c, saida = self.erros({"versao": 1, "itens": [caso]})
                self.assertEqual(c, 1, saida)

    def test_sha256_valido_e_raiz_inexistente_erro_de_uso(self):
        codigo, saida = self.erros({"versao": 1, "itens": [item(sincronizado_em="b" * 64)]})
        self.assertEqual(codigo, 0, saida)
        proc = subprocess.run([sys.executable, "-I", str(SCRIPT), "--raiz", str(self.raiz / "nao-existe")],
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 2)

    def test_symlink_em_diretorio_pai_de_figma_json_e_fifo_sao_recusados(self):
        fora = tempfile.TemporaryDirectory()
        self.addCleanup(fora.cleanup)
        (Path(fora.name) / "figma.json").write_text(json.dumps({"versao": 1, "itens": []}), encoding="utf-8")
        design = self.raiz / "docs/design"
        for p in design.iterdir():
            p.unlink()
        design.rmdir()
        design.symlink_to(fora.name)
        proc = self.rodar()
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)

        design.unlink()
        design.mkdir()
        fifo = design / "figma.json"
        import os
        os.mkfifo(fifo)
        proc_fifo = self.rodar()
        self.assertEqual(proc_fifo.returncode, 1, proc_fifo.stdout + proc_fifo.stderr)


if __name__ == "__main__":
    unittest.main()
