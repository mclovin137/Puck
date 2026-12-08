"""Contrato documental: melhorias da análise na v1.11.0, Base de conhecimento na v1.12.0 e MCP do Figma na v1.13.0
(pedidos do dono de 02/12/2026 e 07/12/2026), antes da v2.0.0, sem perder as restrições de cada bloco."""
import re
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
    def test_melhorias_na_v1_11_0(self):
        bloco = secao("## v1.11.0 — evals do agente")
        self.assertIn("status:", bloco.splitlines()[0])
        ids = re.findall(r"^\| (T\d+) \|", bloco, re.M)
        self.assertEqual(ids, [f"T{n}" for n in range(1, 13)])
        for termo in ("Decisões do dono de 07/12/2026", "não recebe implementações novas",
                      "referências de reuso a ele continuam válidas", "rodada do Neo"):
            with self.subTest(termo=termo):
                self.assertIn(termo, bloco)

    def test_v1_11_0_antes_da_base_e_do_figma(self):
        texto = roadmap()
        self.assertLess(texto.index("## v1.11.0 — evals do agente"), texto.index("## Base de conhecimento"))

    def test_base_de_conhecimento_na_v1_12_0(self):
        titulo = secao("## Base de conhecimento").splitlines()[0]
        self.assertIn("v1.12.0", titulo)
        self.assertNotIn("sem versão", titulo)

    def test_figma_na_v1_13_0(self):
        titulo = secao("## Conexão com o MCP do Figma").splitlines()[0]
        self.assertIn("v1.13.0", titulo)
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
        for versao in ("v1.11.0", "v1.12.0", "v1.13.0"):
            with self.subTest(versao=versao):
                self.assertTrue(any(l.lstrip().startswith(f"- **{versao}:**") for l in linhas))
        plano = (ROOT / "docs/plano-fluxo-puck-ia.md").read_text()
        for versao in ("**v1.11.0**", "**v1.12.0**", "**v1.13.0**"):
            with self.subTest(plano=versao):
                self.assertIn(versao, plano)
        self.assertLess(plano.index("**v1.11.0**"), plano.index("**v1.12.0**"))
        self.assertLess(plano.index("**v1.13.0**"), plano.index("**v2.0.0** — integração"))


if __name__ == "__main__":
    unittest.main()
