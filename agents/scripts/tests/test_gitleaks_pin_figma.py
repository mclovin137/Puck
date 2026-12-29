"""Exceção pinada do gitleaks para o file_key do commit da prova FigJam (parecer do Neo)."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[3]
CONFIG = ROOT / "agents/hooks/gitleaks.toml"
COMMIT_PINADO = "5af6d24f93646bb24f0c61979a2e68c5159600c4"


class GitleaksPinFigmaTest(unittest.TestCase):
    def test_allowlist_estritamente_pinada(self):
        dados = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
        self.assertTrue(dados["extend"]["useDefault"])
        listas = dados.get("allowlists") or []
        self.assertEqual(len(listas), 1)
        regra = listas[0]
        self.assertEqual(regra["condition"], "AND")
        self.assertEqual(regra["targetRules"], ["generic-api-key"])
        self.assertEqual(regra["commits"], [COMMIT_PINADO])
        self.assertEqual(regra["paths"], [r"^docs/design/figma\.json$"])
        self.assertEqual(regra["regexTarget"], "line")
        self.assertEqual(regra["regexes"], [r'^\s*"file_key": "[0-9A-Za-z]{22}",?[ \t]*$'])

    def test_nao_silencia_outros_commits_nem_chaves_maiores(self):
        if shutil.which("gitleaks") is None:
            self.skipTest("gitleaks não instalado neste ambiente")
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp) / "docs/design"
            pasta.mkdir(parents=True)
            # Mesmo caminho e comprimento 22, porém fora do commit pinado: deve continuar acusado.
            chave_22 = "aB3dE6gH9jK2mN5pQ8rS1t"
            (pasta / "figma.json").write_text(f'{{\n  "file_key": "{chave_22}"\n}}\n', encoding="utf-8")
            r = subprocess.run(
                ["gitleaks", "dir", "--no-banner", "--redact", "--config", str(CONFIG), str(tmp)],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(r.returncode, 1, f"esperava bloqueio fora do commit pinado: {r.stdout}\n{r.stderr}")

            # Chave alfanumérica de 40 chars sem prefixo também deve ser acusada.
            chave_40 = "xY9zW8vU7tS6rQ5pO4nM3lK2jI1hG0fE9dC8bA7z"
            (pasta / "figma.json").write_text(f'{{\n  "file_key": "{chave_40}"\n}}\n', encoding="utf-8")
            r2 = subprocess.run(
                ["gitleaks", "dir", "--no-banner", "--redact", "--config", str(CONFIG), str(tmp)],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(r2.returncode, 1, f"esperava bloqueio de chave de 40 chars: {r2.stdout}\n{r2.stderr}")


if __name__ == "__main__":
    unittest.main()
