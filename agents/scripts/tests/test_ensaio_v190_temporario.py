"""Aceite temporário da documentação entregue pelo ensaio v1.9.0."""

from pathlib import Path
import unittest


RAIZ = Path(__file__).resolve().parents[3]


class TestAceiteEnsaioV190(unittest.TestCase):
    def test_documenta_como_instalar_o_template_sem_reprovar_o_primeiro_pr(self):
        guia = (RAIZ / "agents/templates/ci/README.md").read_text(encoding="utf-8")
        self.assertIn("### Primeiro PR de um consumidor novo", guia)
        secao = guia.split("### Primeiro PR de um consumidor novo", 1)[1].split("\n## ", 1)[0]
        for requisito in ("30 arquivos", "scripts/ci/requisitos-metricas.txt", "gate-rapida"):
            with self.subTest(requisito=requisito):
                self.assertIn(requisito, secao)

    def test_roadmap_liga_as_duas_execucoes_ao_candidato(self):
        roadmap = (RAIZ / "docs/roadmap.md").read_text(encoding="utf-8")
        self.assertIn("**Ensaio no GitHub Actions do consumidor Node", roadmap)
        secao = roadmap.split("**Ensaio no GitHub Actions do consumidor Node", 1)[1].split("\n", 1)[0]
        for requisito in ("453adb0", "47730212078", "47730314263", "sem relatório"):
            with self.subTest(requisito=requisito):
                self.assertIn(requisito, secao)
