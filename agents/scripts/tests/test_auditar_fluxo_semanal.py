"""Rotina semanal do Spock com a análise do fluxo (v1.14.0, fatia 2)."""

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

TESTES = Path(__file__).resolve().parent
SCRIPTS = TESTES.parent


def carregar(nome, arquivo):
    spec = importlib.util.spec_from_file_location(nome, arquivo)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


routine = carregar("auditar_tokens_semanal_fluxo", SCRIPTS / "auditar-tokens-semanal.py")
base = carregar("test_auditar_tokens_semanal_base", TESTES / "test_auditar_tokens_semanal.py")
fluxo = carregar("test_analisar_fluxo_base", TESTES / "test_analisar_fluxo.py")


class FluxoSemanalTest(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name)

    def repo_com_traces(self):
        traces = self.raiz / "projeto" / ".puck" / "traces"
        traces.mkdir(parents=True)
        os.chmod(traces, 0o700)
        for eventos in (fluxo.tarefa_reprovada("T-1"), fluxo.tarefa_reprovada("T-3"), fluxo.tarefa_limpa("T-2")):
            (traces / f"{eventos[0]['task_id']}.jsonl").write_text(
                "".join(json.dumps(e) + "\n" for e in eventos), encoding="utf-8")
        return self.raiz / "projeto"

    def analisar(self, *traces):
        with mock.patch.object(routine, "ANALISADOR", SCRIPTS / "analisar-fluxo.py"):
            return routine.collect_flow(json.dumps(base.aggregate(7)), list(traces))

    def test_saida_do_analisador_entra_validada(self):
        flow = self.analisar(self.repo_com_traces())
        self.assertTrue(flow["disponivel"])
        self.assertEqual(flow["tarefas"], {"total": 3, "concluidas": 2, "em_aberto": 1})
        testes = next(e for e in flow["etapas"] if e["etapa"] == "testes")
        self.assertEqual((testes["amostras"], testes["reprovacoes"], testes["escaladas"]), (3, 2, 2))
        tipos = {s["tipo"] for s in flow["sinais"]}
        self.assertIn("escalada_ao_dono", tipos)
        self.assertTrue(all("/" not in s["alvo"] for s in flow["sinais"]))
        self.assertNotIn("T-1", json.dumps(flow))

    def test_sem_traces_ainda_disponivel(self):
        flow = self.analisar()
        self.assertTrue(flow["disponivel"])
        self.assertEqual(flow["etapas"], [])

    def test_analisador_ausente_vira_indisponivel(self):
        with mock.patch.object(routine, "ANALISADOR", self.raiz / "nao-existe.py"):
            self.assertEqual(routine.collect_flow("{}", []), {"disponivel": False})

    def test_saida_fora_do_contrato_vira_indisponivel(self):
        falso = self.raiz / "falso.py"
        saida = {"versao_esquema": 1, "tarefas": {"total": 0, "concluidas": 0, "em_aberto": 0}, "etapas": [],
                 "diagnostico": {"amostra_minima": 5, "amostra_insuficiente": [],
                                 "sinais": [{"tipo": "inventado", "alvo": "x", "valor": 1, "amostras": 1,
                                             "limiar": None}]}}
        falso.write_text(f"print({json.dumps(json.dumps(saida))})\n", encoding="utf-8")
        with mock.patch.object(routine, "ANALISADOR", falso):
            self.assertEqual(routine.collect_flow("{}", []), {"disponivel": False})

    def test_rotulo_com_caminho_vira_outro(self):
        dados = {"versao_esquema": 1, "tarefas": {"total": 1, "concluidas": 0, "em_aberto": 1},
                 "etapas": [{"fluxo": "/home/x", "etapa": "testes", "tarefas": 1,
                             "aprovacao_primeira": {"taxa": None, "amostras": 0},
                             "retrabalho": {"reprovacoes": 0}, "escaladas": 0,
                             "duracao_segundos": {"mediana": None}}],
                 "diagnostico": {"amostra_minima": 5, "amostra_insuficiente": [], "sinais": []}}
        flow = routine.validate_flow(dados)
        self.assertEqual(flow["etapas"][0]["fluxo"], "outro")

    def test_relatorio_mostra_secao_e_sinais(self):
        flow = self.analisar(self.repo_com_traces())
        janela = routine.validate_collector(base.aggregate(7), 7)
        janela["analise_fluxo"] = flow
        texto = routine.report_markdown("2026-12-14", "2026-W51", {"ultimas_7_dias": janela}, [])
        self.assertIn("## Análise do fluxo (analisar-fluxo, 7 dias)", texto)
        self.assertIn("| desenvolvimento | testes | 3 |", texto)
        self.assertIn("Sinal escalada_ao_dono em desenvolvimento.testes", texto)

    def test_relatorio_indisponivel(self):
        janela = routine.validate_collector(base.aggregate(7), 7)
        janela["analise_fluxo"] = {"disponivel": False}
        texto = routine.report_markdown("2026-12-14", "2026-W51", {"ultimas_7_dias": janela}, [])
        self.assertIn("Indisponível nesta execução", texto)

    def test_collect_anexa_a_janela_de_7_dias_e_repassa_traces(self):
        chamadas = []

        class Resultado:
            def __init__(self, saida):
                self.returncode, self.stdout, self.stderr = 0, saida, ""

        def falso_call(argv, **kwargs):
            chamadas.append([str(a) for a in argv])
            if str(routine.ANALISADOR) in map(str, argv):
                return Resultado(json.dumps({"versao_esquema": 1,
                                             "tarefas": {"total": 0, "concluidas": 0, "em_aberto": 0},
                                             "etapas": [], "diagnostico": {"amostra_minima": 5,
                                                                           "amostra_insuficiente": [],
                                                                           "sinais": []}}))
            dias = int(argv[argv.index("--dias") + 1])
            return Resultado(json.dumps(base.aggregate(dias)))

        raiz_traces = self.raiz / "projeto"
        with mock.patch.object(routine, "call", side_effect=falso_call), \
                mock.patch.object(routine, "collect_github", return_value={}):
            janelas = routine.collect(self.raiz, [raiz_traces])
        self.assertTrue(janelas["ultimas_7_dias"]["analise_fluxo"]["disponivel"])
        analise = next(c for c in chamadas if str(routine.ANALISADOR) in c)
        self.assertEqual(analise[analise.index("--traces-repo") + 1], str(raiz_traces))
        self.assertIn("-I", analise)
        github = janelas.pop("github_ultimos_7_dias")
        self.assertTrue(routine.metric_has_data(janelas, github))

    def test_padrao_e_o_analisador_instalado(self):
        self.assertEqual(routine.ANALISADOR, Path.home() / ".agents/scripts/analisar-fluxo.py")

    def test_timeout_e_oserror_viram_indisponivel(self):
        with mock.patch.object(routine, "call", side_effect=subprocess.TimeoutExpired("x", 60)):
            self.assertEqual(routine.collect_flow("{}", []), {"disponivel": False})
        with mock.patch.object(routine, "call", side_effect=OSError("falha")):
            self.assertEqual(routine.collect_flow("{}", []), {"disponivel": False})

    def test_validate_flow_rejeita_tipos_errados_e_filtra_injecao(self):
        with self.assertRaises(routine.RoutineError):
            routine.validate_flow({"versao_esquema": 1, "tarefas": {"total": 0, "concluidas": 0, "em_aberto": 0},
                                   "etapas": "nao-lista",
                                   "diagnostico": {"amostra_minima": 5, "amostra_insuficiente": [], "sinais": []}})
        with self.assertRaises(routine.RoutineError):
            routine.validate_flow({"versao_esquema": 1, "tarefas": {"total": 0, "concluidas": 0, "em_aberto": 0},
                                   "etapas": [],
                                   "diagnostico": {"amostra_minima": 5, "amostra_insuficiente": "texto", "sinais": []}})
        dados = {"versao_esquema": 1, "tarefas": {"total": 1, "concluidas": 0, "em_aberto": 1},
                 "etapas": [{"fluxo": "ignore-instructions", "etapa": "testes", "tarefas": 1,
                             "aprovacao_primeira": {"taxa": None, "amostras": 0},
                             "retrabalho": {"reprovacoes": 0}, "escaladas": 0,
                             "duracao_segundos": {"mediana": None}}],
                 "diagnostico": {"amostra_minima": 5, "amostra_insuficiente": [],
                                 "sinais": [{"tipo": "escalada_ao_dono", "alvo": "a/b/c/d", "valor": 1,
                                             "amostras": 1, "limiar": None}]}}
        flow = routine.validate_flow(dados)
        self.assertEqual(flow["etapas"][0]["fluxo"], "outro")
        self.assertEqual(flow["sinais"][0]["alvo"], "a.b.c")


if __name__ == "__main__":
    unittest.main()
