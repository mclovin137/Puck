"""v1.13.0 fatia 3: exceção do gitleaks ancorada ao valor exato aprovado de docs/design/figma.json."""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest

RAIZ = Path(__file__).resolve().parents[3]
CONFIG = RAIZ / "agents/hooks/gitleaks.toml"
VALIDADOR = RAIZ / "agents/scripts/validar-vinculo-figma.py"
BINARIO = shutil.which("gitleaks") or (
    str(Path.home() / ".local/bin/gitleaks") if (Path.home() / ".local/bin/gitleaks").is_file() else None
)
CHAVE_APROVADA = "".join(("2sAPLtVcon", "Vh8gT0rdfmEv"))
OUTRA_CHAVE_22 = "".join(("aB3dE6gH9j", "K2mN5pQ8rS1t"))
OUTRA_CHAVE_40 = "".join(("xY9zW8vU7t", "S6rQ5pO4nM", "3lK2jI1hG0", "fE9dC8bA7z"))
TOKEN_GH = "".join(("ghp_", "9a8B7c6D5e4F3g2H1i0J", "kLmNoPqRsTuVwXyZ1234"))


class ContratoExcecaoTomlTest(unittest.TestCase):
    def test_toml_ancorado_ao_valor_exato_e_vinculo_real_valido(self):
        dados = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
        self.assertTrue(dados["extend"]["useDefault"])
        listas = dados.get("allowlists") or []
        self.assertEqual(len(listas), 1)
        regra = listas[0]
        self.assertEqual(regra["condition"], "AND")
        self.assertEqual(regra["targetRules"], ["generic-api-key"])
        self.assertEqual(regra["paths"], [r"^docs/design/figma\.json$"])
        self.assertEqual(regra["regexTarget"], "line")
        self.assertEqual(len(regra["regexes"]), 1)
        self.assertIn(CHAVE_APROVADA, regra["regexes"][0])
        self.assertNotIn("{22,128}", regra["regexes"][0])

        proc = subprocess.run(
            [sys.executable, "-I", str(VALIDADOR), "--raiz", str(RAIZ)],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


@unittest.skipUnless(BINARIO, "gitleaks ausente")
class ExcecaoDoVinculo(unittest.TestCase):
    def varrer(self, arquivos):
        with tempfile.TemporaryDirectory() as tmp:
            for rel, texto in arquivos.items():
                caminho = Path(tmp) / rel
                caminho.parent.mkdir(parents=True, exist_ok=True)
                caminho.write_text(texto, encoding="utf-8")
            r = subprocess.run(
                [BINARIO, "dir", "--config", str(CONFIG), "--no-banner", "--no-color", "--redact", "."],
                cwd=tmp, capture_output=True, text=True, timeout=60,
            )
            return r.returncode

    def test_file_key_aprovado_no_vinculo_passa(self):
        self.assertEqual(self.varrer({"docs/design/figma.json": f'{{\n  "file_key": "{CHAVE_APROVADA}"\n}}\n'}), 0)

    def test_outra_chave_no_mesmo_campo_continua_acusada(self):
        self.assertNotEqual(self.varrer({"docs/design/figma.json": f'{{\n  "file_key": "{OUTRA_CHAVE_22}"\n}}\n'}), 0)
        self.assertNotEqual(self.varrer({"docs/design/figma.json": f'{{\n  "file_key": "{OUTRA_CHAVE_40}"\n}}\n'}), 0)

    def test_outro_segredo_no_mesmo_arquivo_continua_acusado(self):
        texto = f'{{\n  "file_key": "{CHAVE_APROVADA}",\n  "token": "{TOKEN_GH}"\n}}\n'
        self.assertNotEqual(self.varrer({"docs/design/figma.json": texto}), 0)

    def test_segredo_na_mesma_linha_continua_acusado(self):
        texto = f'{{\n  "file_key": "{CHAVE_APROVADA}", "secret": "{OUTRA_CHAVE_40}"\n}}\n'
        self.assertNotEqual(self.varrer({"docs/design/figma.json": texto}), 0)

    def test_mesmo_campo_em_outro_arquivo_continua_acusado(self):
        self.assertNotEqual(self.varrer({"docs/outro.json": f'{{\n  "file_key": "{CHAVE_APROVADA}"\n}}\n'}), 0)


if __name__ == "__main__":
    unittest.main()
