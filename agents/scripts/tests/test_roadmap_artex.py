"""Contrato documental: a avaliação do ARTEX pertence à v1.10.0 (decisão do dono de 01/12/2026) sem perder as restrições."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def secao_artex():
    texto = (ROOT / "docs/roadmap.md").read_text()
    inicio = texto.index("## Avaliar o ARTEX")
    fim = texto.find("\n## ", inicio + 1)
    return texto[inicio:] if fim == -1 else texto[inicio:fim]


class RoadmapArtex(unittest.TestCase):
    def test_artex_planejado_na_v1_10_0(self):
        titulo = secao_artex().splitlines()[0]
        self.assertIn("v1.10.0", titulo)
        self.assertNotIn("sem versão", titulo)

    def test_restricoes_de_execucao_preservadas(self):
        secao = secao_artex()
        for termo in ("nada autoriza instalar, executar", "AGPL-3.0", "ambiente isolado e descartável",
                      "allowlist obrigatória", "Sem API paga"):
            with self.subTest(termo=termo):
                self.assertIn(termo, secao)

    def test_v1_10_0_aponta_para_o_artex(self):
        texto = (ROOT / "docs/roadmap.md").read_text()
        linha = next(l for l in texto.splitlines() if l.lstrip().startswith("- **v1.10.0:**"))
        self.assertIn("ARTEX", linha)

    def test_roadmap_vincula_avaliacao_e_decisao_aceita(self):
        secao = secao_artex()
        relatorio = "analises/artex-v1.10.0.md"
        self.assertIn(f"]({relatorio})", secao)
        self.assertTrue((ROOT / "docs" / relatorio).is_file())
        adr = "adr/003-rastreabilidade-evidencias-seguranca.md"
        self.assertIn(f"]({adr})", secao)
        self.assertIn("status: aceita", (ROOT / "docs" / adr).read_text(encoding="utf-8"))
        self.assertNotIn("decisão de adoção pendente", secao.splitlines()[0])

    def test_saida_da_auditoria_vincula_evidencia_e_revalidacao(self):
        skill = ROOT / "agents/skills/security-audit/SKILL.md"
        saida = skill.read_text(encoding="utf-8").split("## Saída\n", 1)[1].split("## Proveniência", 1)[0]
        campos = "| Controle | Caso e commit | Evidência TRACE | Resultado | Decisão e responsável | Revalidação e commit |"
        self.assertIn(campos, saida)
        self.assertIn("evidencia-handoff.md#unidade-trace", saida)

    def test_referencias_complementares_no_bloco_da_v1_10_0(self):
        secao = secao_artex()
        for repo in (
            "s0md3v/XSStrike",
            "vladko312/SSTImap",
            "Adaptix-Framework/AdaptixC2",
            "mclovin137/atomic-operator",
        ):
            with self.subTest(repo=repo):
                self.assertIn(f"https://github.com/{repo}", secao)


if __name__ == "__main__":
    unittest.main()
