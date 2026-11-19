"""Contrato documental dos papéis na v1.3.0: sem Atlas/Hórus vivos, Base do domínio, rótulos e critério de papel novo."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PAPEIS = ("oraculo", "yoda", "severino", "patrick-jane", "neo", "jarvis", "tyrion", "sherlock",
          "zima-blue", "mr-robot", "spock", "mcqueen")


class PapeisDocsV130(unittest.TestCase):
    def test_nenhuma_referencia_viva_a_atlas_ou_horus_como_agente(self):
        vivos = [ROOT / "agents/AGENTS.md", ROOT / "agents/rules.md", ROOT / "agents/agentes/oraculo.md",
                 ROOT / "agents/agentes/yoda.md", ROOT / "agents/agentes/mcqueen.md",
                 ROOT / "clientes/codex/config.toml", ROOT / "clientes/claude/agents/yoda.md",
                 ROOT / "clientes/claude/agents/mcqueen.md", ROOT / "agents/skills/fechar-versao/SKILL.md"]
        for arq in vivos:
            with self.subTest(arquivo=arq.name):
                self.assertNotRegex(arq.read_text(), r"\b(Atlas|Hórus|atlas|horus)\b")

    def test_base_do_dominio_em_cada_papel(self):
        for papel in PAPEIS:
            texto = (ROOT / f"agents/agentes/{papel}.md").read_text()
            with self.subTest(papel=papel):
                self.assertEqual(texto.count("## Base do domínio"), 1)
                bloco = texto.split("## Base do domínio", 1)[1].split("\n## ", 1)[0]
                self.assertIn(f"Engenharia/Papeis/{papel}.md", bloco)
                self.assertIn("planejad", bloco)
                self.assertIn("acervo.py buscar", bloco)
                self.assertIn("Engenharia/Cartoes/", bloco)
                self.assertIn("commit do lock", bloco)
                self.assertLessEqual(len([x for x in bloco.splitlines() if x.strip()]), 6)

    def test_patrick_jane_e_regra_de_processo_e_roadmap_condicionado(self):
        for arq in ("agents/AGENTS.md", "agents/rules.md", "docs/governanca-agentes.md"):
            texto = (ROOT / arq).read_text()
            with self.subTest(arquivo=arq):
                self.assertIn("pode escrever testes e não aprova o que escreveu", texto)
                self.assertIn("regra de processo", texto)
                self.assertIn("mesma conta GitHub", texto)
        self.assertIn("por instrução", (ROOT / "docs/guias/agentes-e-skills.md").read_text())
        self.assertIn("nenhum adaptador antigo", (ROOT / "docs/roadmap.md").read_text())

    def test_rotulos_e_criterio_de_papel_novo(self):
        for arq in ("agents/AGENTS.md", "agents/rules.md", "agents/agentes/README.md", "docs/governanca-agentes.md"):
            texto = (ROOT / arq).read_text()
            with self.subTest(arquivo=arq):
                for termo in ("coordena", "decide", "revisa", "executa", "Quem executa não aprova"):
                    self.assertIn(termo, texto)
        gov = (ROOT / "docs/governanca-agentes.md").read_text()
        for termo in ("problema observado", "fronteira de ferramentas impositível", "caso de eval", "Macintyre"):
            self.assertIn(termo, gov)



if __name__ == "__main__":
    unittest.main()
