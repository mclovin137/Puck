"""Vínculos documentais das evidências exigidas na promoção da v1.10.0."""

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
SKILL = ROOT / "agents/skills/fechar-versao/SKILL.md"
TITULO = "## Evidências da promoção"


class FecharVersaoProvas(unittest.TestCase):
    def test_provas_sao_conferidas_antes_da_revisao_humana(self):
        texto = SKILL.read_text(encoding="utf-8")
        antes_da_revisao = texto.split("3. **Revisão humana da promoção.**", 1)[0]
        self.assertIn("[evidências da promoção](#evidências-da-promoção)", antes_da_revisao)

    def test_provas_apontam_para_contratos_e_checks_existentes(self):
        texto = SKILL.read_text(encoding="utf-8")
        self.assertIn(TITULO, texto)
        secao = texto.split(TITULO, 1)[1]
        for contrato in ("validar-estabilidade/SKILL.md", "#carga-http-local-rp08",
                         "verificar-visual.py", "`evidencia-evals`", "`gate-pentest`"):
            with self.subTest(contrato=contrato):
                self.assertIn(contrato, secao)
        for destino in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", secao):
            with self.subTest(destino=destino):
                self.assertTrue((SKILL.parent / destino).is_file())

    def test_roadmap_aponta_para_uso_das_provas(self):
        texto = (ROOT / "docs/roadmap.md").read_text(encoding="utf-8")
        self.assertIn("fechar-versao/SKILL.md#evidências-da-promoção", texto)
