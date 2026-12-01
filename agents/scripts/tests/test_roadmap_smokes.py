"""Contrato documental: smokes relatados pelo dono em 01/12/2026; o matcher do apply_patch segue em aberto."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def linhas():
    return (ROOT / "docs/roadmap.md").read_text().splitlines()


def linha_com(trecho):
    return next(l for l in linhas() if trecho in l)


class RoadmapSmokes(unittest.TestCase):
    def test_smoke_no_codex_marcado(self):
        for trecho in ("abrir `/hooks`", "Repetir o smoke", "Registrar o resultado aqui"):
            with self.subTest(trecho=trecho):
                self.assertIn("[x]", linha_com(trecho))

    def test_matcher_do_apply_patch_continua_aberto(self):
        linha = linha_com("payload real do `apply_patch`")
        self.assertIn("[ ]", linha)
        self.assertIn("matcher", linha)

    def test_smokes_de_monitor_e_b2_registrados(self):
        for trecho in ("smoke de `Monitor`", "**Correção B2 das guardas:**"):
            with self.subTest(trecho=trecho):
                linha = linha_com(trecho)
                self.assertIn("01/12/2026", linha)
                self.assertIn("relato do dono", linha)
        self.assertNotIn("permanecem pendentes", linha_com("**Correção B2 das guardas:**"))


if __name__ == "__main__":
    unittest.main()
