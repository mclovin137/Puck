"""v1.15.0 (rascunho): gerir-quadro e conduzir-fluxo leem `.puck-quadro.json` por quadro-config.py."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

RAIZ = Path(__file__).resolve().parents[3]
SCRIPT = RAIZ / "agents/scripts/quadro-config.py"
TEMPLATE = RAIZ / "agents/scripts/aplicar-template-projeto.py"


class QuadroConfig(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)

    def ler(self):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), "--raiz", str(self.raiz)],
                              capture_output=True, text=True, timeout=20)

    def escrever(self, texto):
        (self.raiz / ".puck-quadro.json").write_text(texto, encoding="utf-8")

    def test_projeto_novo_do_template_le_ligado(self):
        subprocess.run([sys.executable, "-I", str(TEMPLATE), str(self.raiz), "--templates", str(RAIZ / "agents/templates"),
                        "--versao", "v0.0.1"], check=True, capture_output=True, timeout=60)
        self.assertEqual(json.loads(self.ler().stdout), {"ligado": True, "ferramenta": "plane", "origem": "arquivo"})

    def test_ausente_e_desligado(self):
        r = self.ler()
        self.assertEqual((r.returncode, json.loads(r.stdout)), (0, {"ligado": False, "ferramenta": None, "origem": "ausente"}))
        self.escrever('{"version": 1, "enabled": false, "ferramenta": "plane"}')
        self.assertFalse(json.loads(self.ler().stdout)["ligado"])

    def test_invalido_ou_link_e_erro(self):
        for texto in ("{quebrado", '{"version": 1, "enabled": "sim", "ferramenta": "plane"}',
                      '{"version": 1, "enabled": true, "ferramenta": "jira"}',
                      '{"version": true, "enabled": true, "ferramenta": "plane"}',
                      '{"version": 1, "enabled": true, "ferramenta": "plane", "token": "x"}', " " * 5000):
            with self.subTest(texto=texto[:40]):
                self.escrever(texto)
                self.assertEqual(self.ler().returncode, 2)
        (self.raiz / ".puck-quadro.json").unlink()
        (self.raiz / "fora.json").write_text('{"version": 1, "enabled": true, "ferramenta": "plane"}', encoding="utf-8")
        os.symlink(self.raiz / "fora.json", self.raiz / ".puck-quadro.json")
        self.assertEqual(self.ler().returncode, 2)

    def test_skills_consultam_a_configuracao(self):
        texto = (RAIZ / "agents/skills/gerir-quadro/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("quadro-config.py", texto)


if __name__ == "__main__":
    unittest.main()
