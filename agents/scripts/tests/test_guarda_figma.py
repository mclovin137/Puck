"""v1.13.0 fatia 2 (rascunho): escrita no Figma só em arquivo registrado em docs/design/figma.json;
Tyrion com acesso direto às ferramentas de diagrama (decisão do dono de 12/12/2026)."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_guarda_escrita_papel as base  # noqa: E402

GUARDA = base.GUARDA
REGISTRADO = "".join(("Arquivo", "Teste", "0001"))  # montado em tempo de execução (gitleaks)
OUTRO = "".join(("Arquivo", "Outro", "0002"))


class GuardaFigma(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.proj = Path(self._tmp.name).resolve() / "proj"
        (self.proj / "docs/design").mkdir(parents=True)
        (self.proj / "docs/telas.md").write_text("# Telas\n", encoding="utf-8")
        self.registrar([REGISTRADO])
        antigo = os.environ.pop("CLAUDE_PROJECT_DIR", None)
        self.addCleanup(lambda: antigo is not None and os.environ.__setitem__("CLAUDE_PROJECT_DIR", antigo))

    def registrar(self, chaves):
        itens = [{"documento": "docs/telas.md", "fonte": "figma", "file_key": c, "node_id": f"{i}:1",
                  "finalidade": "telas", "sincronizado_em": None} for i, c in enumerate(chaves, 1)]
        (self.proj / "docs/design/figma.json").write_text(json.dumps({"versao": 1, "itens": itens}), encoding="utf-8")

    def decidir(self, ferramenta, papel=None, **entrada):
        payload = {"tool_name": ferramenta, "tool_input": entrada, "cwd": str(self.proj)}
        if papel is not None:
            payload["agent_type"] = papel
        return base.decidir_no_processo(payload)

    def test_escrita_em_arquivo_registrado_passa_para_todo_papel_livre(self):
        for papel in (None, "zima-blue", "severino", "oraculo"):
            with self.subTest(papel=papel):
                self.assertEqual(self.decidir("mcp__Figma__use_figma", papel, fileKey=REGISTRADO), 0)

    def test_escrita_em_arquivo_nao_registrado_e_negada(self):
        for ferramenta in ("mcp__Figma__use_figma", "mcp__figma__upload_assets", "mcp__plugin_figma_figma__use_figma"):
            for papel in (None, "zima-blue"):
                with self.subTest(ferramenta=ferramenta, papel=papel):
                    self.assertEqual(self.decidir(ferramenta, papel, fileKey=OUTRO), 2)

    def test_sem_vinculo_ou_vinculo_invalido_nega_escrita(self):
        (self.proj / "docs/design/figma.json").unlink()
        self.assertEqual(self.decidir("mcp__Figma__use_figma", "zima-blue", fileKey=REGISTRADO), 2)
        (self.proj / "docs/design/figma.json").write_text("{quebrado", encoding="utf-8")
        self.assertEqual(self.decidir("mcp__Figma__use_figma", "zima-blue", fileKey=REGISTRADO), 2)

    def test_vinculo_por_symlink_e_negado(self):
        real = self.proj / "fora.json"
        (self.proj / "docs/design/figma.json").rename(real)
        os.symlink(real, self.proj / "docs/design/figma.json")
        self.assertEqual(self.decidir("mcp__Figma__use_figma", "zima-blue", fileKey=REGISTRADO), 2)

    def test_leitura_e_criacao_sem_file_key_nao_dependem_do_vinculo(self):
        (self.proj / "docs/design/figma.json").unlink()
        self.assertEqual(self.decidir("mcp__Figma__get_design_context", "zima-blue", fileKey=OUTRO, nodeId="1:2"), 0)
        self.assertEqual(self.decidir("mcp__Figma__create_new_file", "zima-blue", fileName="x"), 0)

    def test_tyrion_le_e_gera_diagrama_mas_nao_escreve_tela(self):
        self.assertEqual(self.decidir("mcp__Figma__get_figjam", "tyrion", fileKey=OUTRO), 0)
        self.assertEqual(self.decidir("mcp__Figma__generate_diagram", "tyrion", name="C4"), 0)
        self.assertEqual(self.decidir("mcp__Figma__get_screenshot", "tyrion", fileKey=OUTRO), 0)
        self.assertEqual(self.decidir("mcp__Figma__use_figma", "tyrion", fileKey=REGISTRADO), 2)

    def test_outros_restritos_seguem_sem_figma(self):
        for papel in ("neo", "sherlock", "mcqueen", "spock", "yoda"):
            with self.subTest(papel=papel):
                self.assertEqual(self.decidir("mcp__Figma__get_figjam", papel, fileKey=OUTRO), 2)

    def test_adaptador_do_tyrion_lista_as_ferramentas_de_diagrama(self):
        ferramentas = base.tools("tyrion")
        for nome in ("mcp__Figma__generate_diagram", "mcp__Figma__get_figjam"):
            self.assertIn(nome, ferramentas)


if __name__ == "__main__":
    unittest.main()
