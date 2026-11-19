import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SKILLS = ROOT / "agents/skills"
PLUGIN = ROOT / "agents/plugins/fluxo/skills"


def frontmatter(path):
    texto = path.read_text(encoding="utf-8")
    m = re.match(r"---\nname: (\S+)\ndescription: (.+)\n(?:.*\n)*?---\n", texto)
    return (m.group(1), m.group(2)) if m else (None, None)


class CatalogoSkillsV140(unittest.TestCase):
    def test_skills_removidas_e_fundidas(self):
        self.assertFalse((SKILLS / "grilling").exists())
        self.assertFalse((PLUGIN / "planejar-implementacao").exists())
        self.assertIn("planejar", (SKILLS / "refinar-tarefa/SKILL.md").read_text(encoding="utf-8"))
        self.assertIn("estressar decisão", (PLUGIN / "explorar-ideia/SKILL.md").read_text(encoding="utf-8"))

    def test_novas_skills_com_frontmatter_e_nome_da_pasta(self):
        for nome in ("consultar-base", "curar-fonte", "rodar-evals"):
            n, d = frontmatter(SKILLS / nome / "SKILL.md")
            self.assertEqual(n, nome)
            self.assertTrue(d and d.startswith("Use "), nome)

    def test_nenhuma_referencia_a_nomes_removidos(self):
        alvos = [ROOT / "agents/AGENTS.md", ROOT / "agents/skills/README.md", ROOT / "README.md"]
        alvos += list((ROOT / "agents/agentes").glob("*.md"))
        for a in alvos:
            t = a.read_text(encoding="utf-8")
            self.assertNotIn("grilling", t, a)
            self.assertNotIn("planejar-implementacao", t, a)

    def test_tabela_de_gatilhos_cobre_novas_skills(self):
        t = (ROOT / "agents/AGENTS.md").read_text(encoding="utf-8")
        for nome in ("consultar-base", "curar-fonte", "rodar-evals"):
            self.assertIn(f"`{nome}`", t)

    def test_contagem_do_readme_confere_com_o_disco(self):
        n = len(list(SKILLS.glob("*/SKILL.md")))
        p = len(list(PLUGIN.glob("*/SKILL.md")))
        self.assertIn(f"{n} skills globais", (ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertIn(f"{p} do plugin `fluxo`", (ROOT / "README.md").read_text(encoding="utf-8"))

    def test_humanizer_com_limiar_objetivo(self):
        self.assertIn("300 palavras", (SKILLS / "humanizer/SKILL.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
