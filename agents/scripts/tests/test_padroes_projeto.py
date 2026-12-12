"""v1.15.0 fatia 2 (rascunho): quadro e documentação ligados por padrão em projeto novo."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "agents/scripts/aplicar-template-projeto.py"
DOC = ".puck-documentacao.json"
QUADRO = ".puck-quadro.json"


def aplicar(destino, *extra, check=True):
    return subprocess.run(["python3", "-I", str(SCRIPT), str(destino), "--templates", str(ROOT / "agents/templates"),
                           "--versao", "v0.0.1", *extra], capture_output=True, text=True, check=check)


class PadroesLigados(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dest = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def ler(self, nome):
        return json.loads((self.dest / nome).read_text(encoding="utf-8"))

    def test_projeto_novo_nasce_com_documentacao_e_quadro(self):
        r = aplicar(self.dest)
        self.assertEqual(self.ler(DOC), {"version": 1, "enabled": True})
        self.assertEqual(self.ler(QUADRO), {"version": 1, "enabled": True, "ferramenta": "plane"})
        self.assertIn(DOC, r.stdout)
        self.assertIn(QUADRO, r.stdout)

    def test_desligar_explicitamente(self):
        r = aplicar(self.dest, "--sem-documentacao", "--sem-quadro")
        self.assertFalse((self.dest / DOC).exists())
        self.assertFalse((self.dest / QUADRO).exists())
        self.assertIn("desligad", r.stdout)

    def test_desligar_um_so(self):
        aplicar(self.dest, "--sem-quadro")
        self.assertTrue((self.dest / DOC).is_file())
        self.assertFalse((self.dest / QUADRO).exists())

    def test_projeto_ja_adequado_nao_ganha_padroes(self):
        """Decisão do dono de 10/12: a exigência fica desligada nos projetos já adequados."""
        aplicar(self.dest, "--sem-documentacao", "--sem-quadro")
        r = aplicar(self.dest, "--versao", "v0.0.2", "--atualizar")
        self.assertFalse((self.dest / DOC).exists())
        self.assertFalse((self.dest / QUADRO).exists())
        self.assertIn("já adequado", r.stdout)

    def test_nao_sobrescreve_configuracao_existente(self):
        (self.dest / DOC).write_text('{"version": 1, "enabled": false}\n', encoding="utf-8")
        aplicar(self.dest)
        self.assertEqual(self.ler(DOC), {"version": 1, "enabled": False})

    def test_recusa_link_simbolico(self):
        alvo = self.dest / "fora.json"
        alvo.write_text("{}", encoding="utf-8")
        os.symlink(alvo, self.dest / QUADRO)
        r = aplicar(self.dest, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(alvo.read_text(encoding="utf-8"), "{}")

    def test_dry_run_nao_grava(self):
        r = aplicar(self.dest, "--dry-run")
        self.assertFalse((self.dest / DOC).exists())
        self.assertFalse((self.dest / QUADRO).exists())
        self.assertIn(QUADRO, r.stdout)

    def test_configuracao_gerada_e_aceita_pelo_docflow(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("docflow_padrao", ROOT / "agents/scripts/docflow.py")
        docflow = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(docflow)
        aplicar(self.dest)
        self.assertTrue(docflow.parse_config(self.dest))


class EscreverCardPlanejaTestes(unittest.TestCase):
    def test_skill_escrever_card_aciona_planejar_testes_por_padrao(self):
        texto = (ROOT / "agents/skills/escrever-card/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("planejar-testes", texto)
        self.assertRegex(texto, r"(?i)por padrão")


if __name__ == "__main__":
    unittest.main()
