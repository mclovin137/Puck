"""v1.14.0: a rotina semanal do Spock mostra análise × conversa dentro de sem_escrita."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_auditar_tokens_semanal as base  # noqa: E402

routine = base.routine
TK = {"entrada": 1000, "cache_lida": 0, "cache_escrita": 0, "saida": 40, "raciocinio": None}


def coleta(subcategorias):
    dados = base.aggregate(7)
    linha = {"categoria": "sem_escrita", "respostas": 3, "tokens": TK}
    if subcategorias is not None:
        linha["subcategorias"] = subcategorias
    dados["por_atividade"] = {"por_cliente": [{"cliente": "claude", "atividades": [linha]}], "por_agente": []}
    return dados


class SpockAnalise(unittest.TestCase):
    def test_detalhe_sanitizado_e_no_relatorio(self):
        sub = {"analise": {"respostas": 2, "tokens": TK}, "conversa": {"respostas": 1, "tokens": TK}}
        limpo = routine.validate_collector(coleta(sub), 7)
        linha = limpo["por_atividade"]["por_cliente"][0]["atividades"][0]
        self.assertEqual(linha["subcategorias"]["analise"]["respostas"], 2)
        relatorio = routine.report_markdown("2026-12-14", "2026-W51", {"ultimas_7_dias": limpo}, [])
        self.assertIn("↳ análise (com leitura) | 2 |", relatorio)
        self.assertIn("↳ conversa (sem leitura/escrita reconhecida) | 1 |", relatorio)

    def test_coletor_antigo_sem_detalhe_segue_igual(self):
        limpo = routine.validate_collector(coleta(None), 7)
        self.assertNotIn("subcategorias", limpo["por_atividade"]["por_cliente"][0]["atividades"][0])
        relatorio = routine.report_markdown("2026-12-14", "2026-W51", {"ultimas_7_dias": limpo}, [])
        self.assertNotIn("↳", relatorio)

    def test_detalhe_invalido_recusa(self):
        for sub in ({"/home/x": {"respostas": 1, "tokens": TK}}, {"analise": "muito"}, ["analise"],
                    {"analise": {"respostas": 1, "tokens": "x"}},
                    {"analise": {"respostas": -1, "tokens": TK}},
                    {"conversa": {"respostas": True, "tokens": TK}}):
            with self.subTest(sub=sub), self.assertRaises(routine.RoutineError):
                routine.validate_collector(coleta(sub), 7)


if __name__ == "__main__":
    unittest.main()
