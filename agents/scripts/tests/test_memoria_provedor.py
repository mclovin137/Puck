"""v1.16.0, fatia 3 (M3): provedor de LLM do ai-memory fora do repositório e passo de memória na promoção."""

from pathlib import Path
import re
import unittest

RAIZ = Path(__file__).resolve().parents[3]
COMPOSE = RAIZ / "infra/memoria/compose.yml"
README = RAIZ / "infra/memoria/README.md"
FECHAR = RAIZ / "agents/skills/fechar-versao/SKILL.md"


class ProvedorTest(unittest.TestCase):
    def test_compose_le_ambiente_fora_do_repositorio_e_opcional(self):
        texto = COMPOSE.read_text(encoding="utf-8")
        self.assertIn("env_file:", texto)
        self.assertIn("${AI_MEMORY_ENV_FILE:-${HOME}/.config/ai-memory/env}", texto)
        self.assertRegex(texto, r"required: false")

    def test_compose_nao_traz_chave_nem_provedor_fixo(self):
        texto = COMPOSE.read_text(encoding="utf-8")
        for proibido in ("API_KEY", "AI_MEMORY_LLM_PROVIDER", "sk-"):
            self.assertNotIn(proibido, texto)
        self.assertIn('"127.0.0.1:49374:49374"', texto)

    def test_readme_documenta_variaveis_e_permissao(self):
        texto = README.read_text(encoding="utf-8")
        for trecho in ("AI_MEMORY_LLM_PROVIDER", "AI_MEMORY_LLM_MODEL", "AI_MEMORY_CONSOLIDATE_ON_SESSION_END",
                       "chmod 600", "custo"):
            self.assertIn(trecho, texto)
        self.assertNotRegex(texto, r"API_KEY=[A-Za-z0-9]")


class PassoDeMemoriaTest(unittest.TestCase):
    def test_lint_antes_da_consolidacao_e_limpeza_so_com_pedido(self):
        texto = FECHAR.read_text(encoding="utf-8")
        self.assertIn("**Memória da versão.**", texto)
        lint, consolida = texto.index("memory_lint"), texto.index("memory_consolidate")
        self.assertLess(lint, consolida)
        self.assertIn("memory_feedback", texto)
        self.assertRegex(texto, re.compile(r"memory_forget_sweep[^.]*pedido do dono"))
        self.assertIn("session_id", texto)


if __name__ == "__main__":
    unittest.main()
