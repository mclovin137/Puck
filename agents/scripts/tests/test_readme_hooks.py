"""Contrato documental: a tabela de hooks do README lista exatamente os scripts registrados nos clientes."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = re.compile(r"\.agents/(?:hooks|scripts)/([\w.-]+\.(?:py|sh))")


def comandos(config):
    for grupos in config.get("hooks", {}).values():
        for grupo in grupos:
            for hook in grupo.get("hooks", []):
                yield hook.get("command", "")


def registrados(caminho):
    dados = json.loads((ROOT / caminho).read_text(encoding="utf-8"))
    return {m.group(1) for c in comandos(dados) for m in SCRIPT.finditer(c)}


def tabela_do_readme():
    texto = (ROOT / "README.md").read_text(encoding="utf-8")
    secao = texto.split("\n## Hooks\n", 1)[1].split("\n## ", 1)[0]
    linhas = [l for l in secao.splitlines() if l.startswith("| `")]
    return {re.match(r"\| `([^`]+)`", l).group(1) for l in linhas}


class ReadmeHooks(unittest.TestCase):
    def test_tabela_igual_ao_registro_dos_clientes(self):
        esperado = registrados("clientes/claude/settings.json") | registrados("clientes/codex/hooks.json")
        self.assertTrue(esperado, "nenhum script de hook encontrado nos registros")
        self.assertEqual(tabela_do_readme(), esperado)

    def test_hook_substituido_fora_da_tabela(self):
        self.assertNotIn("alerta-sessao-longa.py", tabela_do_readme())

    def test_tetos_da_guarda_de_sessao(self):
        secao = (ROOT / "README.md").read_text(encoding="utf-8").split("\n## Hooks\n", 1)[1].split("\n## ", 1)[0]
        linha = next(l for l in secao.splitlines() if l.startswith("| `guarda-orcamento-sessao.py`"))
        self.assertIn("80 mil", linha)
        self.assertIn("100 mil", linha)


if __name__ == "__main__":
    unittest.main()
