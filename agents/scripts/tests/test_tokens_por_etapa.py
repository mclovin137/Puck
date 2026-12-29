"""v1.14.0 (decisão 9): tokens por etapa e tipo de trabalho, do monitor ao analisador."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_analisar_fluxo as analisador_base  # noqa: E402
import test_monitor_tokens as monitor_base  # noqa: E402

monitor = monitor_base.monitor


class MonitorEtapaAtividade(unittest.TestCase):
    setUp = monitor_base.FasePorTraceTests.setUp
    escrever = monitor_base.FasePorTraceTests.escrever
    fluxo_completo = monitor_base.FasePorTraceTests.fluxo_completo
    usage = monitor_base.FasePorTraceTests.usage
    h = monitor_base.FasePorTraceTests.h

    def atividade(self, event_id, categoria):
        self.db.execute("UPDATE usage SET activity=? WHERE event_id=?", (categoria, event_id))
        self.db.commit()

    def test_cruza_etapa_com_atividade_dominante(self):
        self.fluxo_completo()
        monitor.ingest_traces(self.db, self.repo)
        self.usage("cod", self.h(2.5), inp=100, out=10)
        self.usage("teste", self.h(2.6), inp=50, out=5)
        self.usage("antigo", self.h(2.7), inp=1, out=1)
        self.usage("plano", self.h(0.5), inp=20, out=2)
        self.atividade("cod", "codigo")
        self.atividade("teste", "teste")
        self.atividade("plano", "sem_escrita")
        por_fase = {f["fase"]: f for f in monitor.json_report(self.db, 7)["fase_por_trace"]["por_fase"]}
        self.assertEqual(por_fase["implementacao"]["por_atividade"],
                         {"codigo": {"respostas": 1, "tokens": 110}, "teste": {"respostas": 1, "tokens": 55},
                          "n/d": {"respostas": 1, "tokens": 2}})
        self.assertEqual(por_fase["refinamento"]["por_atividade"], {"sem_escrita": {"respostas": 1, "tokens": 22}})


class AnalisadorTipoDeTrabalho(analisador_base.Base):
    def test_agrupa_por_tipo_e_mostra_no_markdown(self):
        dados = analisador_base.monitor()
        dados["fase_por_trace"]["por_fase"][0]["por_atividade"] = {
            "codigo": {"respostas": 3, "tokens": 600}, "teste": {"respostas": 1, "tokens": 200},
            "sem_escrita": {"respostas": 1, "tokens": 100}, "inventada": {"respostas": 1, "tokens": 1}}
        relatorio = self.a.analisar([], [], self.json_arquivo("monitor.json", dados))
        fase = relatorio["tokens_por_fase"][0]
        self.assertEqual(fase["por_tipo_de_trabalho"], {"implementacao": {"respostas": 3, "tokens": 600},
                                                         "testes": {"respostas": 1, "tokens": 200},
                                                         "analise_ou_conversa": {"respostas": 1, "tokens": 100},
                                                         "n/d": {"respostas": 1, "tokens": 1}})
        texto = self.a.em_markdown(relatorio)
        self.assertIn("## Tokens por etapa e tipo de trabalho", texto)
        self.assertIn("| implementacao | testes | 1 | 200 |", texto)

    def test_monitor_antigo_sem_detalhe(self):
        relatorio = self.a.analisar([], [], self.json_arquivo("monitor.json", analisador_base.monitor()))
        self.assertEqual(relatorio["tokens_por_fase"][0]["por_tipo_de_trabalho"], {})

    def test_por_atividade_malformado_e_ignorado(self):
        dados = analisador_base.monitor()
        dados["fase_por_trace"]["por_fase"][0]["por_atividade"] = {
            "codigo": {"respostas": -1, "tokens": 100},
            "teste": {"respostas": True, "tokens": 50},
            "documentacao": {"respostas": 2, "tokens": "abc"},
            "mista": "invalido",
            "configuracao": {"respostas": 1, "tokens": 40},
        }
        relatorio = self.a.analisar([], [], self.json_arquivo("monitor.json", dados))
        self.assertEqual(relatorio["tokens_por_fase"][0]["por_tipo_de_trabalho"],
                         {"configuracao": {"respostas": 1, "tokens": 40}})


if __name__ == "__main__":
    unittest.main()
