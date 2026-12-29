"""Analisador offline do fluxo (v1.14.0, fatia 1): traces, evidências de evals e relatório do monitor-tokens."""

import csv
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]
SCRIPT = SCRIPTS / "analisar-fluxo.py"
COMMIT_A = "a" * 40
COMMIT_B = "b" * 40


def carregar(nome, arquivo):
    spec = importlib.util.spec_from_file_location(nome, arquivo)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def ev(seq, minuto, evento, etapa, task="T-1", fluxo="desenvolvimento", **campos):
    base = {"versao_esquema": 1, "seq": seq, "ts": f"2026-12-10T12:{minuto:02d}:00+00:00", "task_id": task,
            "card_id": None, "fluxo": fluxo, "etapa": etapa, "evento": evento, "papel": None,
            "cliente": None, "modelo": None, "esforco": None, "skills": None, "arquivos": None,
            "tokens_in": None, "tokens_out": None, "gate": None, "gate_resultado": None, "head": None}
    base.update(campos)
    return base


def tarefa_reprovada(task):
    """refinar (2 min) -> testes, com uma reprovação antes do ok, escalada e conclusão em integrar."""
    return [
        ev(1, 0, "iniciar", "refinar", task, skills=["refinar-tarefa"]),
        ev(2, 1, "gate", "refinar", task, gate="plano-valido", gate_resultado="ok", papel="oraculo",
           skills=["refinar-tarefa"]),
        ev(3, 2, "avancar", "refinar", task, papel="oraculo", skills=["refinar-tarefa"]),
        ev(4, 5, "gate", "testes", task, gate="testes-falham-antes", gate_resultado="reprovado",
           papel="severino", skills=["tdd-workflow"]),
        ev(5, 6, "decidir", "testes", task, papel="dono", skills=["tdd-workflow"]),
        ev(6, 8, "gate", "testes", task, gate="testes-falham-antes", gate_resultado="ok",
           papel="severino", skills=["tdd-workflow"]),
        ev(7, 12, "avancar", "testes", task, papel="severino", skills=["tdd-workflow"]),
        ev(8, 20, "concluir", "integrar", task),
    ]


def tarefa_limpa(task):
    return [
        ev(1, 0, "iniciar", "refinar", task, skills=["refinar-tarefa"]),
        ev(2, 1, "gate", "refinar", task, gate="plano-valido", gate_resultado="pendente", papel="oraculo",
           skills=["refinar-tarefa"]),
        ev(3, 2, "gate", "refinar", task, gate="plano-valido", gate_resultado="ok", papel="oraculo",
           skills=["refinar-tarefa"]),
        ev(4, 4, "avancar", "refinar", task, papel="oraculo", skills=["refinar-tarefa"]),
        ev(5, 7, "gate", "testes", task, gate="testes-falham-antes", gate_resultado="ok",
           papel="severino", skills=["tdd-workflow"]),
    ]


def metricas(entrada, saida, duracao):
    return {"uso": {"input_tokens": entrada, "output_tokens": saida}, "modelos_observados": ["m-1"],
            "duracao_ms": duracao}


def resultado(caso, skill, rodada, status, saida=10, duracao=100):
    criticas = [status == "falha_critica"]
    return {"id": caso, "skill": skill, "rodada": rodada, "status": status,
            "resposta": metricas(50, saida, duracao), "avaliador": metricas(5, 1, None),
            "criterios": {"esperados": [status == "aprovado"], "proibidos": [False], "criticas": criticas}}


def evidencia(commit, resultados, rodadas=2, modelo="m-1"):
    return {"schema_version": 1, "commit": commit, "dataset_sha256": "c" * 64, "cliente": "claude",
            "modelo": modelo, "modelo_avaliador": "av-1", "esforco": "low", "rodadas": rodadas,
            "resultados": resultados}


def monitor():
    tokens = {"entrada": 1000, "cache_lida": None, "cache_escrita": None, "saida": 200, "raciocinio": None}
    return {
        "period_days": 7,
        "por_atividade": {"por_cliente": [{"cliente": "claude", "resumo": {"respostas": 10}, "atividades": [
            {"categoria": "codigo", "respostas": 4, "tokens": tokens, "participacao_saida_pct": 50.0},
            {"categoria": "documentacao", "respostas": 2, "tokens": dict(tokens, saida=100),
             "participacao_saida_pct": 25.0},
            {"categoria": "n/d", "respostas": 3, "tokens": dict(tokens, saida=None),
             "participacao_saida_pct": None},
            {"categoria": "sem_escrita", "respostas": 1, "tokens": dict(tokens, saida=100),
             "participacao_saida_pct": 25.0}]}]},
        "por_agente": [{"cliente": "claude", "agente": "severino", "respostas": 6, "tokens": tokens},
                       {"cliente": "claude", "agente": "nome com espaço", "respostas": 1, "tokens": tokens}],
        "por_skill": [{"cliente": "claude", "skill": "tdd-workflow", "invocacoes": 3,
                       "tokens_respostas_da_invocacao": tokens, "tokens_aditivos": False,
                       "qualidade_sessoes_associadas": {"amostras": 2, "aceito": 1, "retrabalho": 1,
                                                        "bloqueado": 0}}],
        "fase_por_trace": {"por_fase": [{"fase": "implementacao", "respostas": 5, "tokens": 900}]},
    }


class Base(unittest.TestCase):
    def setUp(self):
        self.a = carregar("analisar_fluxo", SCRIPT)
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name)

    def repo(self, nome, tarefas):
        traces = self.raiz / nome / ".puck" / "traces"
        traces.mkdir(parents=True)
        os.chmod(traces, 0o700)
        for eventos in tarefas:
            linhas = "".join(json.dumps(e, separators=(",", ":")) + "\n" for e in eventos)
            (traces / f"{eventos[0]['task_id']}.jsonl").write_text(linhas, encoding="utf-8")
        return self.raiz / nome

    def json_arquivo(self, nome, dados):
        caminho = self.raiz / nome
        caminho.write_text(json.dumps(dados), encoding="utf-8")
        return caminho

    def rodar(self, *args):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *map(str, args)],
                              capture_output=True, text=True, timeout=60)


class EtapasTest(Base):
    def relatorio(self, *tarefas, minimo=1):
        return self.a.analisar([self.repo("r", tarefas)], [], None, amostra_minima=minimo)

    def etapa(self, rel, nome):
        return next(e for e in rel["etapas"] if e["etapa"] == nome)

    def test_aprovacao_de_primeira_retrabalho_e_escalada(self):
        rel = self.relatorio(tarefa_reprovada("T-1"), tarefa_limpa("T-2"))
        testes = self.etapa(rel, "testes")
        gate = testes["gates"][0]
        self.assertEqual((gate["gate"], gate["ok"], gate["reprovado"], gate["pendente"]),
                         ("testes-falham-antes", 2, 1, 0))
        self.assertEqual(testes["aprovacao_primeira"], {"amostras": 2, "aprovadas": 1, "taxa": 0.5})
        self.assertEqual(testes["retrabalho"], {"reprovacoes": 1, "tarefas_com_reprovacao": 1})
        self.assertEqual(testes["escaladas"], 1)
        self.assertEqual(testes["fase"], "implementacao")

    def test_pendente_nao_conta_como_primeira_execucao(self):
        rel = self.relatorio(tarefa_limpa("T-2"))
        refinar = self.etapa(rel, "refinar")
        self.assertEqual(refinar["aprovacao_primeira"], {"amostras": 1, "aprovadas": 1, "taxa": 1.0})
        self.assertEqual(refinar["gates"][0]["pendente"], 1)

    def test_duracao_por_etapa_ignora_etapa_em_aberto(self):
        rel = self.relatorio(tarefa_reprovada("T-1"), tarefa_limpa("T-2"))
        self.assertEqual(self.etapa(rel, "refinar")["duracao_segundos"],
                         {"amostras": 2, "soma": 360, "mediana": 180.0, "maximo": 240})
        # testes: só a T-1 saiu da etapa (de 12:02 a 12:12); integrar vai do avanço de testes ao concluir.
        self.assertEqual(self.etapa(rel, "testes")["duracao_segundos"]["amostras"], 1)
        self.assertEqual(self.etapa(rel, "testes")["duracao_segundos"]["soma"], 600)
        self.assertEqual(self.etapa(rel, "integrar")["duracao_segundos"]["soma"], 480)

    def test_tarefas_concluidas_e_abertas(self):
        rel = self.relatorio(tarefa_reprovada("T-1"), tarefa_limpa("T-2"))
        self.assertEqual(rel["tarefas"], {"total": 2, "concluidas": 1, "em_aberto": 1})

    def test_papeis_do_trace(self):
        rel = self.relatorio(tarefa_reprovada("T-1"))
        papeis = {p["papel"]: p for p in rel["papeis"]}
        self.assertEqual(papeis["severino"]["trace"], {"avancos": 1, "decisoes": 0, "gates": 2, "reprovacoes": 1})
        self.assertEqual(papeis["dono"]["trace"]["decisoes"], 1)

    def test_skill_soma_as_etapas_em_que_aparece(self):
        rel = self.relatorio(tarefa_reprovada("T-1"), tarefa_limpa("T-2"))
        skills = {s["skill"]: s for s in rel["skills"]}
        self.assertEqual(skills["tdd-workflow"]["trace"]["reprovacoes"], 1)
        self.assertEqual(skills["tdd-workflow"]["trace"]["aprovacao_primeira"]["taxa"], 0.5)

    def test_cliente_ausente_no_trace_e_nd(self):
        rel = self.relatorio(tarefa_limpa("T-2"))
        self.assertEqual(rel["clientes"]["trace"], {"eventos": 5, "sem_cliente": 5})

    def test_trace_invalido_e_contado_e_pulado(self):
        raiz = self.repo("r", [tarefa_limpa("T-2")])
        (raiz / ".puck" / "traces" / "T-9.jsonl").write_text('{"quebrado": true}\n', encoding="utf-8")
        rel = self.a.analisar([raiz], [], None, amostra_minima=1)
        self.assertEqual(rel["fontes"]["traces"], {"repos": 1, "repos_sem_traces": 0, "arquivos": 2,
                                                    "invalidos": 1})

    def test_symlink_na_pasta_de_traces_e_recusado(self):
        alvo = self.repo("alvo", [tarefa_limpa("T-2")])
        (self.raiz / "falso" / ".puck").mkdir(parents=True)
        os.symlink(alvo / ".puck" / "traces", self.raiz / "falso" / ".puck" / "traces")
        rel = self.a.analisar([self.raiz / "falso"], [], None, amostra_minima=1)
        self.assertEqual(rel["fontes"]["traces"]["invalidos"], 1)
        self.assertEqual(rel["etapas"], [])

    def test_repo_sem_traces(self):
        (self.raiz / "vazio").mkdir()
        rel = self.a.analisar([self.raiz / "vazio"], [], None, amostra_minima=1)
        self.assertEqual(rel["fontes"]["traces"]["repos_sem_traces"], 1)


class EvalsTest(Base):
    def test_historico_por_skill_com_tokens_e_latencia(self):
        e = self.json_arquivo("e1.json", evidencia(COMMIT_A, [
            resultado("C-1", "tdd-workflow", 1, "aprovado", saida=10, duracao=100),
            resultado("C-1", "tdd-workflow", 2, "reprovado", saida=30, duracao=300)]))
        rel = self.a.analisar([], [e], None, amostra_minima=1)
        h = rel["evals"][0]
        self.assertEqual(h["commit"], COMMIT_A[:12])
        self.assertEqual((h["rodadas"], h["aprovadas"], h["falhas_criticas"]), (2, 1, 0))
        self.assertEqual(h["tokens_resposta"]["output_tokens"], 40)
        self.assertIsNone(h["tokens_resposta"]["cache_read_input_tokens"])
        self.assertEqual(h["duracao_ms"], {"amostras": 2, "soma": 400, "mediana": 200.0, "maximo": 300})
        self.assertFalse(h["comparavel_com_anterior"])
        skill = {s["skill"]: s for s in rel["skills"]}["tdd-workflow"]["evals"]
        self.assertEqual((skill["rodadas"], skill["aprovadas"], skill["taxa"]), (2, 1, 0.5))

    def test_compara_so_nas_mesmas_condicoes(self):
        e1 = self.json_arquivo("e1.json", evidencia(COMMIT_A, [
            resultado("C-1", "s1", 1, "aprovado"), resultado("C-1", "s1", 2, "aprovado")]))
        e2 = self.json_arquivo("e2.json", evidencia(COMMIT_B, [
            resultado("C-1", "s1", 1, "aprovado"), resultado("C-1", "s1", 2, "reprovado")]))
        e3 = self.json_arquivo("e3.json", evidencia(COMMIT_A, [
            resultado("C-1", "s1", 1, "aprovado"), resultado("C-1", "s1", 2, "aprovado")], modelo="m-2"))
        rel = self.a.analisar([], [e1, e2, e3], None, amostra_minima=1)
        self.assertTrue(rel["evals"][1]["comparavel_com_anterior"])
        self.assertEqual(rel["evals"][1]["delta_por_skill"], [{"skill": "s1", "taxa": -0.5}])
        self.assertFalse(rel["evals"][2]["comparavel_com_anterior"])
        self.assertNotIn("delta_por_skill", rel["evals"][2])

    def test_evidencia_invalida_e_contada(self):
        ruim = self.json_arquivo("ruim.json", {"schema_version": 9})
        boa = self.json_arquivo("boa.json", evidencia(COMMIT_A, [resultado("C-1", "s1", 1, "aprovado"),
                                                                 resultado("C-1", "s1", 2, "aprovado")]))
        rel = self.a.analisar([], [ruim, boa], None, amostra_minima=1)
        self.assertEqual(rel["fontes"]["evidencias"], {"arquivos": 2, "invalidas": 1})
        self.assertEqual(len(rel["evals"]), 1)

    def test_status_fora_do_contrato_invalida_a_evidencia(self):
        r = resultado("C-1", "s1", 1, "aprovado")
        r["status"] = "talvez"
        e = self.json_arquivo("e.json", evidencia(COMMIT_A, [r, resultado("C-1", "s1", 2, "aprovado")]))
        rel = self.a.analisar([], [e], None, amostra_minima=1)
        self.assertEqual(rel["fontes"]["evidencias"]["invalidas"], 1)


class MonitorTest(Base):
    def test_destino_dos_tokens_e_cruzamento(self):
        m = self.json_arquivo("m.json", monitor())
        rel = self.a.analisar([], [], m, amostra_minima=1)
        destino = rel["destino_tokens"][0]
        self.assertEqual(destino["cliente"], "claude")
        categorias = {c["categoria"]: c for c in destino["categorias"]}
        self.assertEqual(categorias["codigo"]["saida"], 200)
        self.assertIsNone(categorias["n/d"]["saida"])
        papeis = {p["papel"]: p for p in rel["papeis"]}
        self.assertEqual(papeis["severino"]["tokens"][0]["saida"], 200)
        self.assertIn("invalido", papeis)
        skill = {s["skill"]: s for s in rel["skills"]}["tdd-workflow"]
        self.assertEqual(skill["tokens"][0]["invocacoes"], 3)
        self.assertFalse(skill["tokens"][0]["tokens_aditivos"])
        self.assertEqual(rel["tokens_por_fase"], [{"fase": "implementacao", "respostas": 5, "tokens": 900,
                                                    "por_tipo_de_trabalho": {}}])

    def test_monitor_invalido_nao_derruba(self):
        m = self.raiz / "m.json"
        m.write_text('{"a": 1, "a": 2}', encoding="utf-8")
        rel = self.a.analisar([], [], m, amostra_minima=1)
        self.assertEqual(rel["fontes"]["monitor"], "invalido")

    def test_monitor_symlink_e_fifo_sao_invalidos(self):
        alvo = self.json_arquivo("real.json", monitor())
        link = self.raiz / "link.json"
        link.symlink_to(alvo)
        rel_link = self.a.analisar([], [], link, amostra_minima=1)
        self.assertEqual(rel_link["fontes"]["monitor"], "invalido")
        fifo = self.raiz / "pipe.json"
        os.mkfifo(fifo)
        rel_fifo = self.a.analisar([], [], fifo, amostra_minima=1)
        self.assertEqual(rel_fifo["fontes"]["monitor"], "invalido")

    def test_trace_muda_fluxo_concluir_mesma_etapa_e_duracao_negativa(self):
        eventos_neg = [
            ev(1, 10, "iniciar", "refinar", task="T-9", fluxo="desenvolvimento"),
            ev(2, 5, "concluir", "refinar", task="T-9", fluxo="correcao-rapida"),
        ]
        etapas, _, _, resumo_t, _ = self.a.analisar_traces([eventos_neg])
        por_chave = {(e["fluxo"], e["etapa"]): e for e in etapas}
        self.assertIn(("desenvolvimento", "refinar"), por_chave)
        self.assertEqual(por_chave[("desenvolvimento", "refinar")]["duracao_segundos"]["amostras"], 0)
        self.assertEqual(resumo_t["concluidas"], 1)

        eventos_ok = [
            ev(1, 5, "iniciar", "integrar", task="T-10", fluxo="desenvolvimento"),
            ev(2, 7, "concluir", "integrar", task="T-10", fluxo="desenvolvimento"),
        ]
        raiz = self.repo("r_ok", [eventos_ok])
        rel = self.a.analisar([raiz], [], None, amostra_minima=1)
        por_chave_ok = {(e["fluxo"], e["etapa"]): e for e in rel["etapas"]}
        self.assertEqual(por_chave_ok[("desenvolvimento", "integrar")]["duracao_segundos"]["soma"], 120)

    def test_categoria_desconhecida_vira_invalido(self):
        dados = monitor()
        dados["por_atividade"]["por_cliente"][0]["atividades"][0]["categoria"] = "=HYPERLINK(1)"
        rel = self.a.analisar([], [], self.json_arquivo("m.json", dados), amostra_minima=1)
        categorias = [c["categoria"] for c in rel["destino_tokens"][0]["categorias"]]
        self.assertIn("invalido", categorias)
        self.assertNotIn("=HYPERLINK(1)", json.dumps(rel))


class DiagnosticoTest(Base):
    def sinais(self, rel):
        return {(s["tipo"], s["alvo"]) for s in rel["diagnostico"]["sinais"]}

    def test_sinais_respeitam_amostra_minima(self):
        raiz = self.repo("r", [tarefa_reprovada("T-1"), tarefa_reprovada("T-3")])
        rel = self.a.analisar([raiz], [], None, amostra_minima=5)
        self.assertNotIn(("retrabalho_alto", "desenvolvimento/testes"), self.sinais(rel))
        self.assertIn("desenvolvimento/testes", [s["alvo"] for s in rel["diagnostico"]["amostra_insuficiente"]])
        # escalada é fato, não estimativa: sai mesmo com amostra pequena.
        self.assertIn(("escalada_ao_dono", "desenvolvimento/testes"), self.sinais(rel))

    def test_retrabalho_alto_e_etapa_mais_lenta(self):
        raiz = self.repo("r", [tarefa_reprovada("T-1"), tarefa_reprovada("T-3"), tarefa_limpa("T-2")])
        rel = self.a.analisar([raiz], [], None, amostra_minima=2)
        self.assertIn(("retrabalho_alto", "desenvolvimento/testes"), self.sinais(rel))
        self.assertIn(("etapa_mais_lenta", "desenvolvimento/testes"), self.sinais(rel))

    def test_evals_abaixo_e_coleta_incompleta(self):
        e = self.json_arquivo("e.json", evidencia(COMMIT_A, [resultado("C-1", "s1", 1, "reprovado"),
                                                             resultado("C-1", "s1", 2, "reprovado")]))
        rel = self.a.analisar([], [e], self.json_arquivo("m.json", monitor()), amostra_minima=2)
        self.assertIn(("evals_abaixo", "s1"), self.sinais(rel))
        self.assertIn(("coleta_incompleta", "claude"), self.sinais(rel))

    def test_sem_dados_sem_sinais(self):
        rel = self.a.analisar([], [], None, amostra_minima=1)
        self.assertEqual(rel["diagnostico"]["sinais"], [])


class SaidaTest(Base):
    def entradas(self):
        raiz = self.repo("r", [tarefa_reprovada("T-segredo-1"), tarefa_limpa("T-segredo-2")])
        e = self.json_arquivo("e.json", evidencia(COMMIT_A, [resultado("C-1", "s1", 1, "aprovado"),
                                                             resultado("C-1", "s1", 2, "aprovado")]))
        m = self.json_arquivo("m.json", monitor())
        return ["--traces-repo", raiz, "--evidencia", e, "--monitor", m, "--amostra-minima", "1"]

    def test_json_sem_task_id_nem_caminho(self):
        proc = self.rodar(*self.entradas())
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rel = json.loads(proc.stdout)
        self.assertEqual(rel["versao_esquema"], 1)
        self.assertNotIn("T-segredo", proc.stdout)
        self.assertNotIn(str(self.raiz), proc.stdout)

    def test_markdown(self):
        proc = self.rodar(*self.entradas(), "--formato", "md")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("# Análise do fluxo", proc.stdout)
        self.assertIn("| desenvolvimento | testes |", proc.stdout)
        self.assertNotIn("T-segredo", proc.stdout)

    def test_csv(self):
        proc = self.rodar(*self.entradas(), "--formato", "csv")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        linhas = list(csv.reader(io.StringIO(proc.stdout)))
        self.assertEqual(linhas[0], ["caminho", "valor"])
        caminhos = {linha[0]: linha[1] for linha in linhas[1:]}
        self.assertEqual(caminhos["etapas/desenvolvimento/testes/escaladas"], "1")
        self.assertNotIn("T-segredo", proc.stdout)

    def test_csv_neutraliza_formula(self):
        self.assertEqual(self.a.celula("=1+1"), "'=1+1")
        self.assertEqual(self.a.celula(-0.5), "-0.5")
        self.assertEqual(self.a.celula(None), "")

    def test_sem_entrada_e_erro_de_uso(self):
        proc = self.rodar()
        self.assertEqual(proc.returncode, 2)

    def test_amostra_minima_invalida(self):
        proc = self.rodar(*self.entradas()[:2], "--amostra-minima", "0")
        self.assertEqual(proc.returncode, 2)


class ParidadeTest(unittest.TestCase):
    def test_constantes_iguais_as_do_monitor(self):
        a = carregar("analisar_fluxo", SCRIPT)
        m = carregar("monitor_tokens", SCRIPTS / "monitor-tokens.py")
        self.assertEqual(a.ETAPA_FASE, m.ETAPA_FASE)
        self.assertEqual(set(a.ATIVIDADES), set(m.ACTIVITIES))


if __name__ == "__main__":
    unittest.main()
