"""`--com-iris`: instala o MCP de leitura da Íris só por opção, sem credencial e sem sobrescrever."""

import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest

RAIZ = Path(__file__).resolve().parents[3]
APLICADOR = RAIZ / "agents/scripts/aplicar-template-projeto.py"
IRIS = RAIZ / "agents/templates/iris"


class TemplateIris(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.projeto = Path(tmp.name)
        self.alvo = self.projeto / ".mcp.json"

    def aplicar(self, *opcoes):
        proc = subprocess.run([sys.executable, "-IB", str(APLICADOR), str(self.projeto), "--versao", "v0.0.1", *opcoes],
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout

    def test_so_instala_com_a_opcao(self):
        self.aplicar()
        self.assertFalse(self.alvo.exists())
        self.aplicar("--com-iris")
        self.assertEqual(self.alvo.read_bytes(), (IRIS / "mcp.json").read_bytes())

    def test_dry_run_nao_escreve(self):
        self.assertIn(".mcp.json", self.aplicar("--com-iris", "--dry-run"))
        self.assertFalse(self.alvo.exists())

    def test_preserva_arquivo_existente_e_avisa(self):
        self.alvo.write_text('{"mcpServers": {"outro": {}}}', encoding="utf-8")
        saida = self.aplicar("--com-iris")
        self.assertEqual(self.alvo.read_text(encoding="utf-8"), '{"mcpServers": {"outro": {}}}')
        self.assertIn("copie o bloco `iris`", saida)

    def test_chave_so_por_variavel_e_padrao_local(self):
        servidor = json.loads((IRIS / "mcp.json").read_text(encoding="utf-8"))["mcpServers"]["iris"]
        self.assertEqual(servidor["headers"], {"Authorization": "Bearer ${IRIS_MCP_TOKEN}"})
        self.assertEqual(servidor["url"], "http://127.0.0.1:8787/mcp")

    def test_combina_com_outras_opcoes_e_recusa_symlink(self):
        self.aplicar("--stack", "python", "--com-acervo", "--com-iris")
        self.assertTrue(self.alvo.is_file())
        self.assertTrue((self.projeto / "scripts/acervo.py").is_file())
        with tempfile.TemporaryDirectory() as outro:
            proj2 = Path(outro) / "proj"
            proj2.mkdir()
            externo = Path(outro) / "externo.json"
            externo.write_text("{}", encoding="utf-8")
            (proj2 / ".mcp.json").symlink_to(externo)
            proc = subprocess.run([sys.executable, "-IB", str(APLICADOR), str(proj2), "--versao", "v0.0.1", "--com-iris"],
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue((proj2 / ".mcp.json").is_symlink())
            self.assertEqual(externo.read_text(encoding="utf-8"), "{}")
            self.assertIn("copie o bloco `iris`", proc.stdout)

    def test_bloco_do_codex_pede_aprovacao_e_lista_as_ferramentas_do_adr(self):
        bloco = re.search(r"```toml\n(.*?)```", (IRIS / "README.md").read_text(encoding="utf-8"), re.S).group(1)
        servidor = tomllib.loads(bloco)["mcp_servers"]["iris"]
        self.assertEqual(servidor["default_tools_approval_mode"], "prompt")
        self.assertEqual(servidor["bearer_token_env_var"], "IRIS_MCP_TOKEN")
        adr = (RAIZ / "docs/adr/005-iris-por-mcp.md").read_text(encoding="utf-8")
        self.assertEqual(servidor["enabled_tools"], re.findall(r"^\| `(iris_\w+)`", adr, re.M))


if __name__ == "__main__":
    unittest.main()
