"""v1.16.0, fatias 2 e 4: precedência das decisões (M5) e lições com eval por regra (M4)."""

from pathlib import Path
import unittest

RAIZ = Path(__file__).resolve().parents[3]


def ler(relativo):
    return (RAIZ / relativo).read_text(encoding="utf-8")


def secao(texto, titulo):
    inicio = texto.index(titulo)
    fim = texto.find("\n## ", inicio + 1)
    return texto[inicio:fim if fim != -1 else None]


class PrecedenciaTest(unittest.TestCase):
    def test_rules_define_a_fonte_por_tipo_de_decisao(self):
        doc = secao(ler("agents/rules.md"), "## Documentação por necessidade")
        self.assertIn("Fonte por tipo de decisão", doc)
        for trecho in ("ADR", "roadmap", "decisions/", "handoff nunca é fonte"):
            self.assertIn(trecho, doc)

    def test_gerar_adr_registra_ponteiro_na_memoria(self):
        texto = ler("agents/skills/gerar-adr/SKILL.md")
        self.assertIn("decisions/", texto)
        self.assertIn("ponteiro", texto)


class LicoesTest(unittest.TestCase):
    def test_fechar_versao_tem_passo_de_licoes(self):
        texto = ler("agents/skills/fechar-versao/SKILL.md")
        self.assertIn("**Lições da versão.**", texto)
        for trecho in ("2 ou mais PRs", "gotchas/", "por PR", "eval"):
            self.assertIn(trecho, texto)

    def test_licao_nunca_vira_regra_sem_pr(self):
        texto = ler("agents/skills/fechar-versao/SKILL.md")
        self.assertNotIn("aplicar a regra automaticamente", texto)
        self.assertIn("nunca é aplicada sem PR", texto)


if __name__ == "__main__":
    unittest.main()
