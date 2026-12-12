"""v1.13.0 fatia 4 (rascunho): MCP do Figma no Codex; só leitura aprovada, escrita pede confirmação."""

from pathlib import Path
import tomllib
import unittest

RAIZ = Path(__file__).resolve().parents[3]
LEITURA = {"get_design_context", "get_screenshot", "get_metadata", "get_figjam", "get_variable_defs",
           "search_design_system", "get_libraries", "whoami"}


class CodexFigma(unittest.TestCase):
    def setUp(self):
        with open(RAIZ / "clientes/codex/config.toml", "rb") as arquivo:
            self.figma = tomllib.load(arquivo)["mcp_servers"]["figma"]

    def test_servidor_oficial_sem_credencial_no_arquivo(self):
        self.assertEqual(self.figma["url"], "https://mcp.figma.com/mcp")
        for chave in ("bearer_token", "bearer_token_env_var", "http_headers", "env"):
            self.assertNotIn(chave, self.figma)

    def test_escrita_pede_confirmacao_e_so_leitura_e_aprovada(self):
        self.assertEqual(self.figma["default_tools_approval_mode"], "prompt")
        aprovadas = {n for n, c in self.figma.get("tools", {}).items() if c.get("approval_mode") == "approve"}
        self.assertEqual(aprovadas, LEITURA)
        self.assertNotIn("use_figma", aprovadas)

    def test_leitura_aprovada_e_a_mesma_do_guarda_claude(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("guarda_codex_figma", RAIZ / "agents/hooks/guarda-escrita-papel.py")
        guarda = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(guarda)
        leitura_claude = getattr(guarda, "FIGMA_LEITURA", None)
        if leitura_claude is None:
            self.skipTest("guarda do Figma ainda não integrado (#209)")
        self.assertLessEqual(LEITURA, set(leitura_claude))


if __name__ == "__main__":
    unittest.main()
