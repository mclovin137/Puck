import re
import subprocess
import sys
import unittest
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[2] / "templates" / "design"
OBRIGATORIOS = (
    "--cor-fundo", "--cor-superficie", "--cor-texto", "--cor-texto-suave", "--cor-primaria",
    "--cor-sobre-primaria", "--cor-acento", "--cor-sucesso", "--cor-erro", "--cor-aviso",
    "--texto-md", "--espaco-4", "--raio-md", "--sombra-2", "--dur-media", "--ease-saida",
)


class DesignTokensTest(unittest.TestCase):
    def test_contraste_aa_passa(self):
        r = subprocess.run([sys.executable, "-B", str(DESIGN / "contraste.py")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_cinco_temas(self):
        css = (DESIGN / "tokens.css").read_text(encoding="utf-8")
        for n in range(1, 6):
            self.assertRegex(css, rf'\[data-tema="{n}"\]')

    def test_tokens_obrigatorios_em_cada_tema(self):
        css = (DESIGN / "tokens.css").read_text(encoding="utf-8")
        self.assertTrue(all(t in css for t in OBRIGATORIOS[10:]))
        for bloco in re.findall(r'\[data-tema="\d"\][^{]*\{([^}]*)\}', css):
            for t in OBRIGATORIOS[:10]:
                self.assertIn(t + ":", bloco)

    def test_duracoes_dentro_do_padrao(self):
        css = (DESIGN / "tokens.css").read_text(encoding="utf-8")
        for v in re.findall(r"--dur-\w+:\s*(\d+)ms", css):
            self.assertTrue(120 <= int(v) <= 300, v)

    def test_reduced_motion_em_base(self):
        base = (DESIGN / "base.css").read_text(encoding="utf-8")
        self.assertIn("prefers-reduced-motion: reduce", base)
        self.assertIn("animation-duration", base)

    def test_exemplo_e_capturas(self):
        self.assertTrue((DESIGN / "exemplo" / "index.html").is_file())
        for n in range(1, 6):
            png = DESIGN / "exemplo" / "capturas" / f"tema-{n}.png"
            self.assertTrue(png.is_file() and png.stat().st_size <= 300 * 1024, png.name)


if __name__ == "__main__":
    unittest.main()
