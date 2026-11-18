"""Contrato dos papéis na v1.3.0: Atlas no McQueen, Hórus como skill, redes no Jarvis, Base do domínio."""
import re
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PAPEIS = ("oraculo", "yoda", "severino", "patrick-jane", "neo", "jarvis", "tyrion", "sherlock",
          "zima-blue", "mr-robot", "spock", "mcqueen")


class PapeisV130(unittest.TestCase):
    def test_doze_papeis_canonicos_e_atlas_horus_removidos(self):
        nomes = {p.stem for p in (ROOT / "agents/agentes").glob("*.md")} - {"README"}
        self.assertEqual(nomes, set(PAPEIS))
        config = tomllib.loads((ROOT / "clientes/codex/config.toml").read_text())
        for extinto in ("atlas", "horus"):
            self.assertNotIn(extinto, config["agents"])
            self.assertFalse((ROOT / f"clientes/claude/agents/{extinto}.md").exists())
            self.assertFalse((ROOT / f"clientes/codex/agents/{extinto}.toml").exists())

    def test_mcqueen_cobre_sistema_e_dados_somente_leitura(self):
        texto = (ROOT / "agents/agentes/mcqueen.md").read_text()
        for termo in ("consultas", "índices", "transações", "CPU", "concorrência"):
            self.assertIn(termo, texto)
        self.assertNotIn("encaminhar a análise ao Atlas", texto)
        claude = (ROOT / "clientes/claude/agents/mcqueen.md").read_text()
        self.assertIn("tools: Read, Grep, Glob", claude)
        self.assertNotIn("Atlas", claude)

    def test_skill_observabilidade_valida(self):
        texto = (ROOT / "agents/skills/observabilidade/SKILL.md").read_text()
        cab = re.match(r"---\nname: observabilidade\ndescription: (.+)\n---\n", texto)
        self.assertIsNotNone(cab)
        for termo in ("cardinalidade", "sampling", "SLI", "SLO", "Jarvis", "Yoda", "número universal"):
            self.assertIn(termo, texto)
        self.assertLess(len(texto.splitlines()), 60)

    def test_redes_movidas_do_neo_para_o_jarvis(self):
        for nome in ("diagnostico-redes.md", "metodo-investigacao.md", "playbook-redes.md"):
            self.assertTrue((ROOT / "agents/agentes/jarvis" / nome).is_file(), nome)
            self.assertFalse((ROOT / "agents/agentes/neo" / nome).exists(), nome)
        self.assertTrue((ROOT / "agents/agentes/neo/evidencia-handoff.md").is_file())
        jarvis = (ROOT / "agents/agentes/jarvis.md").read_text()
        self.assertIn("jarvis/diagnostico-redes.md", jarvis)
        self.assertIn("observabilidade", jarvis)
        self.assertNotIn("investigação de redes", (ROOT / "clientes/claude/agents/neo.md").read_text())

    def test_links_relativos_do_material_movido_resolvem(self):
        for base in ("agents/agentes/jarvis", "agents/agentes/neo"):
            for arq in (ROOT / base).glob("*.md"):
                for alvo in re.findall(r"\]\(([^)#:]+\.md)(?:#[^)]*)?\)", arq.read_text()):
                    with self.subTest(arquivo=arq.name, alvo=alvo):
                        self.assertTrue((arq.parent / alvo).resolve().is_file())

    def test_jarvis_a0_a1_por_instrucao_e_instalador_seguro(self):
        jarvis = (ROOT / "agents/agentes/jarvis.md").read_text()
        redes = (ROOT / "agents/agentes/jarvis/diagnostico-redes.md").read_text()
        for texto in (jarvis, redes):
            self.assertIn("por instrução", texto)
            self.assertIn("workspace-write", texto)
            self.assertIn("dado não confiável", texto)
        for arq in (ROOT / "agents/agentes/jarvis").glob("*.md"):
            self.assertNotIn("security-review", arq.read_text(), arq.name)
        inst = (ROOT / "manutencao/instalar.sh").read_text()
        self.assertIn(': "${HOME:?', inst)
        self.assertNotIn("rm -rf -- \"$HOME/.agents/agentes/neo", inst)

    def test_hook_mantem_nomes_extintos_por_compatibilidade(self):
        hook = (ROOT / "agents/hooks/guarda-escrita-papel.py").read_text()
        self.assertIn('"atlas": ()', hook)
        self.assertIn('"horus": ()', hook)
        self.assertIn("Compatibilidade (v1.3.0)", hook)



if __name__ == "__main__":
    unittest.main()
