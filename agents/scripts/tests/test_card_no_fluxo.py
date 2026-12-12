"""v1.15.0, fatia 3 (rascunho): `etapa-atual` aponta o card da tarefa na base congelada."""

from pathlib import Path
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_fluxo as base  # noqa: E402
import test_verificar_rastreabilidade as spec  # noqa: E402


class CardNoFluxoTest(base.Repo):
    def base_com(self, arquivos):
        self.git("switch", "-q", "dev")
        for caminho, conteudo in arquivos.items():
            self.escrever(caminho, conteudo)
        self.base = self.commit("Card")
        self.git("update-ref", "refs/remotes/origin/dev", self.base)
        self.git("switch", "-qC", "feat/y")

    def etapa(self, task):
        return json.loads(self.fluxo("etapa-atual", "--task", task).stdout)

    def test_aponta_card_e_blob_da_base(self):
        self.base_com({"docs/cards/T-001.md": spec.card(1, [(1, "RF-001")])})
        self.iniciar(task="T-001")
        blob = self.git("rev-parse", f"{self.base}:docs/cards/T-001.md").strip()
        self.assertEqual(self.etapa("T-001")["card"], {"caminho": "docs/cards/T-001.md", "blob": blob})

    def test_card_editado_depois_da_base_nao_muda_o_blob(self):
        self.base_com({"docs/cards/T-001.md": spec.card(1, [(1, "RF-001")])})
        self.iniciar(task="T-001")
        blob = self.git("rev-parse", f"{self.base}:docs/cards/T-001.md").strip()
        self.escrever("docs/cards/T-001.md", "# T-001\n\nalterado na branch\n")
        self.assertEqual(self.etapa("T-001")["card"]["blob"], blob)

    def test_sem_card_ou_tarefa_fora_do_padrao_devolve_nulo(self):
        self.base_com({})
        self.iniciar(task="T-001")
        self.assertIsNone(self.etapa("T-001")["card"])
        self.git("switch", "-qc", "feat/z")
        self.iniciar(task="T-1")
        self.assertIsNone(self.etapa("T-1")["card"])


class SkillLeCard(unittest.TestCase):
    def test_conduzir_fluxo_le_card_pelo_blob(self):
        raiz = Path(__file__).resolve().parents[3]
        texto = (raiz / "agents/skills/conduzir-fluxo/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("card", texto)
        self.assertIn("git show", texto)


if __name__ == "__main__":
    unittest.main()
