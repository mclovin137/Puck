"""v1.13.0 fatia 4: MCP do Figma no Codex; toda chamada exige confirmação humana (default_tools_approval_mode=prompt)."""

from pathlib import Path
import tomllib
import unittest

RAIZ = Path(__file__).resolve().parents[3]
CHAVES_PERMITIDAS = {"url", "default_tools_approval_mode", "tools"}
CHAVES_PROIBIDAS = (
    "bearer_token", "bearer_token_env_var", "bearer_token_file",
    "http_headers", "headers", "env_http_headers", "env", "oauth", "command", "args",
)


class CodexFigma(unittest.TestCase):
    def setUp(self):
        with open(RAIZ / "clientes/codex/config.toml", "rb") as arquivo:
            self.figma = tomllib.load(arquivo)["mcp_servers"]["figma"]

    def test_servidor_oficial_sem_credencial_nem_comando_no_arquivo(self):
        self.assertEqual(self.figma["url"], "https://mcp.figma.com/mcp")
        self.assertLessEqual(set(self.figma), CHAVES_PERMITIDAS)
        for chave in CHAVES_PROIBIDAS:
            self.assertNotIn(chave, self.figma)

    def test_todas_ferramentas_pedem_confirmacao_humana(self):
        self.assertEqual(self.figma["default_tools_approval_mode"], "prompt")
        ferramentas = self.figma.get("tools", {})
        self.assertEqual(ferramentas, {}, "até o smoke real no Codex, nenhuma ferramenta Figma é aprovada automaticamente")


if __name__ == "__main__":
    unittest.main()
