"""Aceite documental temporário do ensaio RNF03 no cliente real."""

from pathlib import Path
import unittest


RAIZ = Path(__file__).resolve().parents[3]


class TestAceiteEnsaioSandbox(unittest.TestCase):
    def test_guia_documenta_a_prova_de_reinicio(self):
        guia = (RAIZ / "agents/templates/sandbox/README.md").read_text(encoding="utf-8")
        self.assertIn("## Ensaio de partida e reinício", guia)
        secao = guia.split("## Ensaio de partida e reinício", 1)[1].split("\n## ", 1)[0]
        for requisito in ("docker stop", "devcontainer up", ".bashrc", "api.github.com", "example.com"):
            with self.subTest(requisito=requisito):
                self.assertIn(requisito, secao)

    def test_roadmap_aponta_para_o_ensaio(self):
        roadmap = (RAIZ / "docs/roadmap.md").read_text(encoding="utf-8")
        self.assertIn("**Ensaio de partida e reinício do sandbox (RNF03)**", roadmap)
        self.assertIn("../agents/templates/sandbox/README.md#ensaio-de-partida-e-reinício", roadmap)
