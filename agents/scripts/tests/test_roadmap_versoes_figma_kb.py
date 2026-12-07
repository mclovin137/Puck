"""Contrato documental: Base de conhecimento na v1.11.0 e MCP do Figma na v1.12.0 (pedido do dono de 02/12/2026),
antes da v2.0.0, sem perder as restrições de cada bloco."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def roadmap():
    return (ROOT / "docs/roadmap.md").read_text()


def secao(inicio_titulo):
    texto = roadmap()
    inicio = texto.index(inicio_titulo)
    fim = texto.find("\n## ", inicio + 1)
    return texto[inicio:] if fim == -1 else texto[inicio:fim]


class RoadmapVersoesFigmaKb(unittest.TestCase):
    def test_base_de_conhecimento_na_v1_11_0(self):
        titulo = secao("## Base de conhecimento").splitlines()[0]
        self.assertIn("v1.11.0", titulo)
        self.assertNotIn("sem versão", titulo)

    def test_figma_na_v1_12_0(self):
        titulo = secao("## Conexão com o MCP do Figma").splitlines()[0]
        self.assertIn("v1.12.0", titulo)
        self.assertNotIn("sem versão", titulo)

    def test_restricoes_preservadas(self):
        kb = secao("## Base de conhecimento")
        for termo in ("passa por refinamento antes de começar", "nenhum código externo é executado", "Sem API paga"):
            with self.subTest(bloco="kb", termo=termo):
                self.assertIn(termo, kb)
        figma = secao("## Conexão com o MCP do Figma")
        for termo in ("revisão do Neo", "não foi testado"):
            with self.subTest(bloco="figma", termo=termo):
                self.assertIn(termo, figma)

    def test_referencias_e_plano_listam_as_versoes(self):
        linhas = roadmap().splitlines()
        for versao in ("v1.11.0", "v1.12.0"):
            with self.subTest(versao=versao):
                self.assertTrue(any(l.lstrip().startswith(f"- **{versao}:**") for l in linhas))
        plano = (ROOT / "docs/plano-fluxo-puck-ia.md").read_text()
        for versao in ("**v1.11.0**", "**v1.12.0**"):
            with self.subTest(plano=versao):
                self.assertIn(versao, plano)
        self.assertLess(plano.index("**v1.12.0**"), plano.index("**v2.0.0** — integração"))


if __name__ == "__main__":
    unittest.main()
