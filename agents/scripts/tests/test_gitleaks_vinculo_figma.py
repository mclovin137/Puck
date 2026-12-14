"""v1.13.0 fatia 3: a exceção do gitleaks cobre só a linha `file_key` de docs/design/figma.json."""

import os
from pathlib import Path
import secrets
import shutil
import string
import subprocess
import tempfile
import unittest

RAIZ = Path(__file__).resolve().parents[3]
CONFIG = RAIZ / "agents/hooks/gitleaks.toml"
BINARIO = shutil.which("gitleaks") or ("/tmp/gl/gitleaks" if os.path.exists("/tmp/gl/gitleaks") else None)
CHAVE = "".join(("2sAPLtVcon", "Vh8gT0rdfmEv"))


def aleatorio(n):
    return "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(n))


@unittest.skipUnless(BINARIO, "gitleaks ausente")
class ExcecaoDoVinculo(unittest.TestCase):
    def varrer(self, arquivos):
        with tempfile.TemporaryDirectory() as tmp:
            for rel, texto in arquivos.items():
                caminho = Path(tmp) / rel
                caminho.parent.mkdir(parents=True, exist_ok=True)
                caminho.write_text(texto, encoding="utf-8")
            r = subprocess.run([BINARIO, "dir", "--config", str(CONFIG), "--no-banner", "--no-color", "."], cwd=tmp,
                               capture_output=True, text=True, timeout=60)
            return r.returncode

    def test_file_key_no_vinculo_passa(self):
        self.assertEqual(self.varrer({"docs/design/figma.json": f'{{\n  "file_key": "{CHAVE}"\n}}\n'}), 0)

    def test_outro_segredo_no_mesmo_arquivo_continua_acusado(self):
        texto = f'{{\n  "file_key": "{CHAVE}",\n  "token": "{"ghp_" + aleatorio(36)}"\n}}\n'
        self.assertNotEqual(self.varrer({"docs/design/figma.json": texto}), 0)

    def test_segredo_na_mesma_linha_continua_acusado(self):
        texto = f'{{\n  "file_key": "{CHAVE}", "secret": "{aleatorio(24)}"\n}}\n'
        self.assertNotEqual(self.varrer({"docs/design/figma.json": texto}), 0)

    def test_mesmo_campo_em_outro_arquivo_continua_acusado(self):
        self.assertNotEqual(self.varrer({"docs/outro.json": f'{{\n  "file_key": "{CHAVE}"\n}}\n'}), 0)


if __name__ == "__main__":
    unittest.main()
