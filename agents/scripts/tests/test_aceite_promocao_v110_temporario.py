"""Aceite documental do rascunho de promoção da v1.10.0."""

from pathlib import Path
import re
import unittest


RAIZ = Path(__file__).resolve().parents[3]


class AceitePromocaoV110(unittest.TestCase):
    def test_changelog_identifica_candidata_e_preserva_versao_anterior(self):
        changelog = (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8")
        versoes = re.findall(r"^## (v\d+\.\d+\.\d+)\b", changelog, re.MULTILINE)
        self.assertEqual(versoes[:2], ["v1.10.0", "v1.9.0"])

    def test_roadmap_registra_o_aceite_sem_lancar_o_rascunho(self):
        roadmap = (RAIZ / "docs/roadmap.md").read_text(encoding="utf-8")
        self.assertRegex(roadmap, r"(?m)^## v1\.9\.0 .*status: lançado")
        secao = re.search(r"(?ms)^## v1\.10\.0 .*?(?=^## |\Z)", roadmap)
        self.assertIsNotNone(secao)
        self.assertIn("status: em revisão", secao[0].splitlines()[0])
        for criterio in ("RF13", "RP08", "RNF11", "RF14", "PuckBenchmark"):
            self.assertIn(criterio, secao[0])
