"""Aceite documental do candidato de promoção da v1.9.0."""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[3]


class TestAceitePromocaoV190(unittest.TestCase):
    def test_primeira_entrada_do_changelog_gera_a_tag_da_promocao(self):
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        versions = re.findall(r"^## (v\d+\.\d+\.\d+)\b", changelog, re.M)
        self.assertTrue(versions)
        self.assertEqual(versions[0], "v1.9.0")

    def test_roadmap_da_promocao_registra_a_versao_e_o_ensaio_rnf03(self):
        roadmap = (ROOT / "docs/roadmap.md").read_text(encoding="utf-8")
        section = re.search(r"^## v1\.9\.0 .*?(?=^## |\Z)", roadmap, re.M | re.S)
        self.assertIsNotNone(section)
        self.assertIn("status: lançado (v1.9.0)", section[0].splitlines()[0])
        self.assertIn("Ensaio de partida e reinício do sandbox (RNF03)", section[0])
