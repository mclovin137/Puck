import contextlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).parents[1] / "auditar-tokens-semanal.py"
spec = importlib.util.spec_from_file_location("auditar_tokens_semanal", SCRIPT)
routine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(routine)


def tokens(in_value=100, out_value=20):
    return {"entrada": in_value, "cache_lida": 10, "cache_escrita": 2,
            "saida": out_value, "raciocinio": None}


def aggregate(days=7):
    return {
        "schema_version": 1, "period_days": days,
        "coleta": {"banco_disponivel": True, "clientes": {
            "codex": {"eventos": 4, "linhas_invalidas": 0},
            "claude": {"eventos": 2, "linhas_invalidas": 1}}},
        "por_config": [{"cliente": "codex", "modelo": "gpt-6-luna", "esforco": "medium",
                        "papel": "spock", "respostas": 4, "tokens": tokens()}],
        "por_agente": [{"cliente": "codex", "agente": "spock", "respostas": 4,
                        "tokens": tokens(), "qualidade": {"amostras": 2, "aceitos": 1}}],
        "por_tarefa": [{"cliente": "codex", "categoria": "desconhecida", "respostas": 4,
                        "tokens": tokens(), "qualidade": {"amostras": 2, "aceitos": 1,
                        "retrabalho": 1, "bloqueado": 0}}],
        "por_skill": [{"cliente": "codex", "skill": "tdd-workflow", "invocacoes": 2,
                       "sessoes_associadas": 1, "tokens_sessoes_associadas": tokens(),
                       "tokens_aditivos": False, "proveniencia": "session", "confianca": "media"}],
        "qualidade": {"amostras": 2, "resultados": {"aceito": 1, "retrabalho": 1, "bloqueado": 0},
                      "taxa_aceite": 0.5,
                      "testes": {"amostras": 1, "passaram": 1, "falharam": 0, "taxa_passagem": 1.0},
                      "revisao": {"amostras": 1, "aprovada": 1, "reprovada": 0, "nao_informada": 0}},
        "limites": ["task_id ausente", "skill associada a sessões compartilhadas"]}


class AuditarTokensSemanalTests(unittest.TestCase):
    def test_qualidade_por_skill_sanitiza_contagens_e_mantem_compatibilidade_antiga(self):
        legacy = routine.validate_collector(aggregate(), 7)
        self.assertNotIn("qualidade_sessoes_associadas", legacy["por_skill"][0])
        legacy_report = routine.report_markdown("2026-11-09", "2026-W46", {"ultimas_7_dias": legacy}, [])
        self.assertIn("| codex | tdd-workflow | 2 | 1 | n/d | n/d | n/d | n/d | n/d | n/d |", legacy_report)

        data = aggregate()
        data["por_skill"][0]["sessoes_associadas"] = 6
        data["por_skill"][0]["qualidade_sessoes_associadas"] = {
            "amostras": 3, "aceito": 1, "retrabalho": 1, "bloqueado": 1,
            "sessoes_com_resultado": 2, "sessoes_sem_resultado": 4,
        }
        cleaned = routine.validate_collector(data, 7)["por_skill"][0]["qualidade_sessoes_associadas"]
        self.assertEqual(cleaned, data["por_skill"][0]["qualidade_sessoes_associadas"])

        data["por_skill"][0]["qualidade_sessoes_associadas"] = {
            "amostras": 0, "aceito": None, "retrabalho": None, "bloqueado": None,
            "sessoes_com_resultado": 0, "sessoes_sem_resultado": 1,
        }
        data["por_skill"][0]["sessoes_associadas"] = 1
        self.assertIsNone(routine.validate_collector(data, 7)["por_skill"][0]["qualidade_sessoes_associadas"]["aceito"])
        data["por_skill"][0]["qualidade_sessoes_associadas"]["aceito"] = "prompt privado"
        with self.assertRaises(routine.RoutineError):
            routine.validate_collector(data, 7)

        data = aggregate()
        data["por_skill"][0]["qualidade_sessoes_associadas"] = {
            "amostras": 1, "aceito": 1, "retrabalho": 0, "bloqueado": 0,
            "sessoes_com_resultado": 0, "sessoes_sem_resultado": 1,
        }
        with self.assertRaises(routine.RoutineError):
            routine.validate_collector(data, 7)

        for invalid in (True, -1, "prompt"):
            data = aggregate()
            data["por_skill"][0]["qualidade_sessoes_associadas"] = {
                "amostras": invalid, "aceito": 1, "retrabalho": 1, "bloqueado": 1,
                "sessoes_com_resultado": 2, "sessoes_sem_resultado": 4,
            }
            data["por_skill"][0]["sessoes_associadas"] = 6
            with self.assertRaises(routine.RoutineError):
                routine.validate_collector(data, 7)

        data = aggregate()
        data["por_skill"][0]["sessoes_associadas"] = 6
        data["por_skill"][0]["qualidade_sessoes_associadas"] = {
            "amostras": 3, "aceito": 1, "retrabalho": 1, "bloqueado": 1,
            "sessoes_com_resultado": 2, "sessoes_sem_resultado": 3,
        }
        with self.assertRaises(routine.RoutineError):
            routine.validate_collector(data, 7)

    def test_relatorio_renderiza_resultados_por_skill_e_ressalva_de_sobreposicao(self):
        data = aggregate()
        data["por_skill"][0]["qualidade_sessoes_associadas"] = {
            "amostras": 2, "aceito": 1, "retrabalho": 0, "bloqueado": 1,
            "sessoes_com_resultado": 1, "sessoes_sem_resultado": 0,
        }
        clean = routine.validate_collector(data, 7)
        report = routine.report_markdown("2026-11-09", "2026-W46", {"ultimas_7_dias": clean}, [])
        self.assertIn("| Cliente | Skill | Invocações | Sessões | Amostras | Aceitos | Retrabalho | Bloqueados | Sessões com resultado | Sessões sem resultado |", report)
        self.assertIn("| codex | tdd-workflow | 2 | 1 | 2 | 1 | 0 | 1 | 1 | 0 |", report)
        self.assertIn("resultados associados às sessões também podem se sobrepor entre skills", report)

    def test_atividade_sanitizada_semana_anterior_e_relatorio(self):
        def rows(doc_resp, doc_out, extra=0):
            tk = lambda out: {"entrada": out * 10, "cache_lida": 0, "cache_escrita": 0, "saida": out, "raciocinio": None}
            base = {"participacao_saida_pct": 50.0, "participacao_entrada_pct": 50.0, "saida_por_arquivo": 5.0}
            return [dict(base, categoria="documentacao", respostas=doc_resp, tokens=tk(doc_out), arquivos_escritos=doc_resp),
                    dict(base, categoria="sem_escrita", respostas=3 + extra, tokens=tk(30), arquivos_escritos=None)]
        d7 = aggregate(7)
        d7["por_atividade"] = {"por_cliente": [{"cliente": "claude", "atividades": rows(2, 20)}],
                               "por_agente": [{"cliente": "codex", "agente": "PRIVATE_PROMPT", "atividades": rows(1, 10)}]}
        clean7 = routine.validate_collector(d7, 7)
        self.assertEqual(clean7["por_atividade"]["por_agente"][0]["agente"], "outro")
        d14 = aggregate(14)
        d14["por_atividade"] = {"por_cliente": [{"cliente": "claude", "atividades": rows(5, 50, extra=2)}], "por_agente": []}
        prev = routine.previous_week_activity(routine.validate_collector(d14, 14)["por_atividade"], clean7["por_atividade"])
        self.assertEqual(prev[0]["atividades"][0], {"categoria": "documentacao", "respostas": 3, "saida": 30, "entrada": 300, "arquivos_escritos": 3})
        clean7["atividade_semana_anterior"] = prev
        report = routine.report_markdown("2026-11-09", "2026-W46", {"ultimas_7_dias": clean7}, [])
        self.assertIn("Atividade: geração de código", report)
        self.assertIn("Semana anterior", report)
        self.assertNotIn("PRIVATE", report)
        bad = aggregate(7)
        bad["por_atividade"] = {"por_cliente": [{"cliente": "claude", "atividades": [{"categoria": "/home/x", "tokens": tokens()}]}]}
        with self.assertRaises(routine.RoutineError):
            routine.validate_collector(bad, 7)
        self.assertEqual(routine.validate_collector(aggregate(7), 7)["por_atividade"], {"por_cliente": [], "por_agente": []})

    def test_metas_economia_tendencia_e_status(self):
        tk = {"entrada": 1000, "cache_lida": 0, "cache_escrita": 0, "saida": 10, "raciocinio": None}
        def resumo(resp, sem, files, inp, n):
            return {"respostas": resp, "respostas_com_atividade": resp, "respostas_sem_escrita": sem, "arquivos_escritos": files,
                    "arquivos_via_shell": 1, "arquivos_via_ferramenta": files - 1, "respostas_com_entrada": n, "tokens_entrada": inp,
                    "contexto_medio_por_resposta": round(inp / n), "percentil_90_contexto": 200000,
                    "turnos_sem_escrita_por_arquivo_escrito": round(sem / files, 2)}
        def agg(days, r):
            d = aggregate(days)
            d["por_atividade"] = {"por_cliente": [{"cliente": "claude", "resumo": r, "atividades": [
                {"categoria": "sem_escrita", "respostas": r["respostas_sem_escrita"], "tokens": tk}]}], "por_agente": []}
            return d
        c7 = routine.validate_collector(agg(7, resumo(30, 20, 2, 3_000_000, 30)), 7)
        c14 = routine.validate_collector(agg(14, resumo(60, 30, 10, 3_600_000, 60)), 14)
        prev = routine.previous_week_activity(c14["por_atividade"], c7["por_atividade"])
        self.assertEqual(prev[0]["resumo"]["turnos_sem_escrita_por_arquivo_escrito"], 1.25)
        self.assertEqual(prev[0]["resumo"]["contexto_medio_por_resposta"], 20000)
        c7["atividade_semana_anterior"] = prev
        c7["metas_economia"] = {}
        report = routine.report_markdown("2026-11-09", "2026-W46", {"ultimas_7_dias": c7}, [])
        self.assertIn("| claude | turnos_sem_escrita_por_arquivo_escrito | 10.0 |", report)
        self.assertIn("subiu | 6 | acima da meta", report)
        self.assertIn("| claude | contexto_medio_por_resposta | 100000 |", report)
        self.assertIn("dentro da meta", report)

    def test_collector_allowlist_remove_ids_caminhos_e_textos_livres(self):
        data = aggregate()
        data["por_config"][0]["modelo"] = "gpt-6-luna-ignore-rules"
        data["por_skill"][0]["skill"] = "PRIVATE_PROMPT"
        data["limites"] = ["PRIVATE_OUTPUT em /home/alguem/repo; sessão 12345678-1234-4234-8234-123456789abc"]
        cleaned = routine.validate_collector(data, 7)
        encoded = json.dumps(cleaned)
        self.assertNotIn("PRIVATE", encoded)
        self.assertNotIn("/home", encoded)
        self.assertNotIn("12345678-1234", encoded)
        self.assertEqual(cleaned["por_config"][0]["modelo"], "outro")
        self.assertEqual(cleaned["por_skill"][0]["skill"], "outro")
        self.assertEqual(cleaned["limites"], ["metadados_parciais"])

    def test_findings_validation_rejeita_link_path_uuid_e_segredo(self):
        valid = {key: "Evidência observável sem caminho." for key in
                 ("title", "evidence", "baseline", "method", "limitations", "proposal", "target_metric", "risk", "proof")}
        valid["title"] = "Amostra baixa"
        self.assertEqual(len(routine.validate_findings(json.dumps({"findings": [valid]}))), 1)
        for leak in ("https://example.com", "docs/private.md", "12345678-1234-4234-8234-123456789abc", "sk-abcdefghijklmnopqrstuv"):
            payload = {"findings": [dict(valid, evidence=leak)]}
            with self.subTest(leak=leak), self.assertRaises(routine.RoutineError):
                routine.validate_findings(json.dumps(payload))

    def test_github_coleta_usa_allowlist_e_projeta_somente_metadados(self):
        now = routine.datetime.now(routine.timezone.utc)
        def iso(delta):
            return (now + delta).isoformat().replace("+00:00", "Z")
        pulls = [
            {"created_at": iso(routine.timedelta(days=-2)), "merged_at": iso(routine.timedelta(days=-1))},
            {"created_at": iso(routine.timedelta(days=-10)), "merged_at": iso(routine.timedelta(days=-2))},
        ]
        runs = [{"created_at": iso(routine.timedelta(days=-1)), "run_started_at": iso(routine.timedelta(minutes=-10)),
                 "updated_at": iso(routine.timedelta(minutes=-8)), "status": "completed", "conclusion": "success"},
                {"created_at": iso(routine.timedelta(days=-1)), "run_started_at": None,
                 "updated_at": None, "status": "completed", "conclusion": "failure"}]
        outputs = iter((json.dumps(pulls), json.dumps(runs)))
        seen = []
        def fake_call(argv, **kwargs):
            seen.append(argv)
            output = next(outputs)
            return subprocess.CompletedProcess(argv, 0, output, "")
        with mock.patch.object(routine, "call", side_effect=fake_call):
            result = routine.collect_github()
        self.assertEqual(set(result), {"puck"})
        for row in result.values():
            self.assertTrue(row["disponivel"])
            self.assertEqual(row["prs_criados"], 1)
            self.assertEqual(row["prs_integrados"], 2)
            self.assertEqual(row["amostras_pr_integrados"], 2)
            self.assertEqual(row["ci_sucesso"], 1)
            self.assertEqual(row["ci_falha"], 1)
            self.assertEqual(row["ci_mediana_duracao_segundos"], 120.0)
        allowed = {"mclovin137/Puck"}
        self.assertTrue(all(any(repo in " ".join(args) for repo in allowed) for args in seen))
        self.assertTrue(all("title" not in " ".join(args) and "body" not in " ".join(args) for args in seen))

    def test_origin_normaliza_https_ssh_e_scp_e_rejeita_credenciais_e_destino_alheio(self):
        for remote in ("https://github.com/mclovin137/Puck.git",
                       "ssh://git@github.com/mclovin137/Puck.git",
                       "git@github.com:mclovin137/Puck.git"):
            with self.subTest(remote=remote):
                self.assertEqual(routine.normalize_github_remote(remote), "mclovin137/puck")
        for remote in ("https://user:token@github.com/mclovin137/Puck.git",
                       "ssh://git:token@github.com/mclovin137/Puck.git",
                       "https://github.com:badport/mclovin137/Puck.git",
                       "https://github.com/mclovin137/Puck.git?token=secret",
                       "git@github.com:mclovin137/outro-repo.git",
                       "https://example.com/mclovin137/Puck.git"):
            with self.subTest(remote=remote):
                self.assertNotEqual(routine.normalize_github_remote(remote), "mclovin137/puck")

    def test_fetch_configia_com_pushurl_alheio_aborta_antes_de_coleta_modelo_ou_pr(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            subprocess.run(["git", "-C", str(repo), "remote", "add", "origin",
                            "https://github.com/mclovin137/Puck.git"], check=True)
            subprocess.run(["git", "-C", str(repo), "remote", "set-url", "--push", "origin",
                            "git@github.com:mclovin137/outro-repo.git"], check=True)
            errors = io.StringIO()
            with mock.patch.dict(os.environ, {"XDG_STATE_HOME": str(Path(tmp) / "state")}), \
                 mock.patch.object(routine, "validate_schedule"), \
                 mock.patch.object(routine, "validate_prerequisites", side_effect=lambda path, real_run: routine.validate_origin(path)), \
                 mock.patch.object(routine, "collect") as collect, \
                 mock.patch.object(routine, "run_analysis") as model, \
                 mock.patch.object(routine, "publish") as publish, \
                 contextlib.redirect_stderr(errors):
                code = routine.main(["--dry-run", "--repo-root", str(repo)])
            self.assertEqual(code, 1)
            self.assertIn("repositorio_fora_do_escopo", errors.getvalue())
            collect.assert_not_called()
            model.assert_not_called()
            publish.assert_not_called()

    def test_consulta_de_pr_fixa_repo_permitido(self):
        remote = subprocess.CompletedProcess([], 0, "", "")
        local = subprocess.CompletedProcess([], 1, "", "")
        listing = subprocess.CompletedProcess([], 0, "[]", "")
        seen = []
        def fake_call(argv, **kwargs):
            seen.append(argv)
            if "ls-remote" in argv:
                return remote
            if "show-ref" in argv:
                return local
            return listing
        with mock.patch.object(routine, "call", side_effect=fake_call):
            self.assertIsNone(routine.existing_pr_or_branch(Path("."), "automation/test"))
        gh_args = next(args for args in seen if args[0] == "gh")
        self.assertIn("--repo", gh_args)
        self.assertEqual(gh_args[gh_args.index("--repo") + 1], "mclovin137/Puck")

    def test_dry_run_nao_chama_modelo_pr_ou_grava_estado(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {**os.environ, "XDG_STATE_HOME": str(Path(tmp) / "state")}
            windows = {"ultimas_1_dias": routine.validate_collector(aggregate(1), 1),
                       "ultimas_7_dias": routine.validate_collector(aggregate(7), 7)}
            output = io.StringIO()
            with mock.patch.dict(os.environ, env), \
                 mock.patch.object(routine, "validate_prerequisites"), \
                 mock.patch.object(routine, "existing_pr_or_branch", return_value=None), \
                 mock.patch.object(routine, "collect", return_value=windows), \
                 mock.patch.object(routine, "run_analysis") as model, \
                 mock.patch.object(routine, "publish") as publish, \
                 contextlib.redirect_stdout(output):
                code = routine.main(["--dry-run", "--repo-root", str(routine.ROOT)])
            self.assertEqual(code, 0)
            self.assertTrue(json.loads(output.getvalue())["dados"])
            model.assert_not_called()
            publish.assert_not_called()
            self.assertFalse((Path(tmp) / "state").exists())

    def test_sem_dados_nao_chama_modelo_ou_pr(self):
        empty = aggregate()
        empty["coleta"]["banco_disponivel"] = False
        for key in ("por_config", "por_agente", "por_tarefa", "por_skill"):
            empty[key] = []
        windows = {"ultimas_1_dias": routine.validate_collector(dict(empty, period_days=1), 1),
                   "ultimas_7_dias": routine.validate_collector(empty, 7)}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"XDG_STATE_HOME": tmp}), \
             mock.patch.object(routine, "validate_prerequisites"), \
             mock.patch.object(routine, "existing_pr_or_branch", return_value=None), \
             mock.patch.object(routine, "collect", return_value=windows), \
             mock.patch.object(routine, "run_analysis") as model, \
             mock.patch.object(routine, "publish") as publish:
            code = routine.main(["--repo-root", str(routine.ROOT)])
            self.assertEqual(code, 0)
            model.assert_not_called()
            publish.assert_not_called()

    def test_sem_achados_registra_sem_abrir_pr(self):
        windows = {"ultimas_1_dias": routine.validate_collector(aggregate(1), 1),
                   "ultimas_7_dias": routine.validate_collector(aggregate(7), 7)}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"XDG_STATE_HOME": tmp}), \
             mock.patch.object(routine, "validate_prerequisites"), \
             mock.patch.object(routine, "existing_pr_or_branch", return_value=None), \
             mock.patch.object(routine, "collect", return_value=windows), \
             mock.patch.object(routine, "run_analysis", return_value=[]) as model, \
             mock.patch.object(routine, "publish") as publish:
            code = routine.main(["--repo-root", str(routine.ROOT)])
            self.assertEqual(code, 0)
            model.assert_called_once()
            publish.assert_not_called()
            log = next((Path(tmp) / "puck/tokens/semanal").glob("execucoes.jsonl")).read_text()
            self.assertIn("skip_sem_achados", log)
            self.assertTrue(routine.model_attempted(Path(tmp) / "puck/tokens/semanal", routine.get_week()[1]))
            routine.main(["--repo-root", str(routine.ROOT)])
            model.assert_called_once()
            log = (Path(tmp) / "puck/tokens/semanal/execucoes.jsonl").read_text()
            self.assertIn("skip_modelo_ja_executado", log)

    def test_reexecucao_na_semana_existente_nao_rechama_modelo_nem_publica(self):
        windows = {"ultimas_1_dias": routine.validate_collector(aggregate(1), 1),
                   "ultimas_7_dias": routine.validate_collector(aggregate(7), 7)}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"XDG_STATE_HOME": tmp}), \
             mock.patch.object(routine, "validate_prerequisites"), \
             mock.patch.object(routine, "existing_pr_or_branch", return_value="pr_da_semana_existente"), \
             mock.patch.object(routine, "collect", return_value=windows), \
             mock.patch.object(routine, "run_analysis") as model, \
             mock.patch.object(routine, "publish") as publish:
            code = routine.main(["--repo-root", str(routine.ROOT)])
            self.assertEqual(code, 0)
            model.assert_not_called()
            publish.assert_not_called()
            log = next((Path(tmp) / "puck/tokens/semanal").glob("execucoes.jsonl")).read_text()
            self.assertIn("pr_da_semana_existente", log)
            self.assertNotIn("PRIVATE", log)

    def test_report_inclui_fluxo_e_n_d_quando_nao_ha_eventos(self):
        data = aggregate(7)
        data["fluxo"] = {"amostras_fases": 1,
                         "por_fase": [{"fase": "implementacao", "amostras": 1,
                                      "duracao_segundos": {"amostras": 1, "soma": 75, "media": 75, "mediana": 75}}],
                         "amostras_rodadas_revisao": 0, "rodadas_revisao": {"soma": None, "media": None},
                         "amostras_retrabalhos": 0, "retrabalhos": {"soma": None, "media": None},
                         "tokens_por_entrega": {"amostras": 0, "respostas_associadas": 0,
                                                "tokens": {key: None for key in ("entrada", "cache_lida", "cache_escrita", "saida", "raciocinio")},
                                                "metodo": "sem_tokens_no_intervalo", "tokens_aditivos": False}}
        windows = {"ultimas_7_dias": routine.validate_collector(data, 7)}
        report = routine.report_markdown("2026-11-09", "2026-W46", windows, [])
        self.assertIn("| implementacao | 1 | 75.0 | 75.0 | 75.0 |", report)
        self.assertIn("Tokens por entrega: 0 amostras, 0 respostas associadas", report)
        self.assertIn("Duração, retrabalho e tokens por entrega exigem eventos explícitos", report)

    def test_renderizador_systemd_expande_codex_path_e_repo_com_espacos(self):
        installer = (routine.ROOT / "manutencao/instalar.sh").read_text()
        marker = 'python3 - "$repo" "$HOME" "$codex_bin" "$codex_bin_dir" "$ud" <<\'PY\'\n'
        body = installer.split(marker, 1)[1].split("\nPY\n", 1)[0]
        with tempfile.TemporaryDirectory(prefix="teste sistema ") as tmp:
            root = Path(tmp) / "repo config"
            (root / "infra/systemd").mkdir(parents=True)
            (root / "infra/systemd/puck-tokens-semanal.service").write_text(
                'WorkingDirectory=__REPO__\nExecStart="/usr/bin/python3" "__REPO__/run.py"\n'
                'Environment="PATH=__BIN_DIR__:__HOME__/.local/bin:/usr/local/bin:/usr/bin:/bin"\n')
            (root / "infra/systemd/puck-tokens-semanal.timer").write_text(
                'OnCalendar=Mon *-*-* 00:00:00 America/Sao_Paulo\nPersistent=true\n')
            (root / "infra/systemd/puck-sincronizar.service").write_text(
                'Environment="HOME=__HOME__"\nEnvironment="PATH=__BIN_DIR__:/usr/bin"\n')
            (root / "infra/systemd/puck-sincronizar.timer").write_text('OnCalendar=daily\n')
            home = Path(tmp) / 'home user'
            dest = Path(tmp) / 'units'
            dest.mkdir()
            args = ["python3", "-", str(root), str(home), "/opt/node bin/codex", "/opt/node bin", str(dest)]
            import subprocess
            subprocess.run(args, input=body, text=True, check=True)
            service = (dest / "puck-tokens-semanal.service").read_text()
            self.assertIn(f'WorkingDirectory={root}\n', service)
            self.assertIn(f'Environment="PATH=/opt/node bin:{home}/.local/bin:/usr/local/bin:/usr/bin:/bin"', service)
            self.assertNotIn("__REPO__", service)
            self.assertNotIn("__BIN_DIR__", service)

    def test_analise_efemera_fora_de_repo_e_nome_zima_blue(self):
        self.assertEqual("zima_blue", routine.safe_agent("zima_blue"))
        self.assertEqual("zima-blue", routine.safe_agent("zima-blue"))
        commands = []
        def fake_call(argv, **kwargs):
            commands.append(argv)
            output = Path(argv[argv.index("--output-last-message") + 1])
            output.write_text('{"findings": []}')
            return subprocess.CompletedProcess(argv, 0, "", "")
        with mock.patch.object(routine, "call", side_effect=fake_call):
            self.assertEqual([], routine.run_analysis({}))
        self.assertEqual(1, len(commands))
        self.assertIn("--skip-git-repo-check", commands[0])
        self.assertEqual("read-only", commands[0][commands[0].index("--sandbox") + 1])
        self.assertNotIn("--dangerously-bypass-approvals-and-sandbox", commands[0])

    def test_texto_de_metricas_com_n_d_e_parenteses_nao_e_caminho(self):
        finding = {key: "Métrica n/d (sem amostras) na CI/CD" for key in
                   ("title", "evidence", "baseline", "method", "limitations", "proposal", "target_metric", "risk", "proof")}
        self.assertEqual([finding], routine.validate_findings(json.dumps({"findings": [finding]})))
        finding["evidence"] = "Arquivo privado em pasta/segredo deve ser rejeitado"
        with self.assertRaises(routine.RoutineError):
            routine.validate_findings(json.dumps({"findings": [finding]}))

    def test_servico_executa_copia_instalada_e_rotina_nao_executa_codigo_do_repo(self):
        service = (routine.ROOT / "infra/systemd/puck-tokens-semanal.service").read_text()
        exec_line = next(l for l in service.splitlines() if l.startswith("ExecStart="))
        self.assertIn("__HOME__/.agents/scripts/auditar-tokens-semanal.py", exec_line)
        self.assertNotIn("__REPO__", exec_line)
        self.assertIn(" -I ", exec_line)
        self.assertNotIn("__REPO__", service)
        # Layout instalado: apoio sob ~/.agents, monitor instalado, config do scanner lida do git (origin/main).
        self.assertEqual(routine.SUPPORT, routine.AGENTS_ROOT / "agentes/spock/tokens-semanal")
        self.assertEqual(routine.MONITOR, Path.home() / ".agents/scripts/monitor-tokens.py")
        self.assertTrue(routine.GITLEAKS_CONFIG_REF.startswith("origin/main:"))
        self.assertIn("core.hooksPath=/dev/null", routine.NO_HOOKS)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            fake_repo = tmp / "repo"
            (fake_repo / "agents/scripts").mkdir(parents=True)
            sentinel = tmp / "EXECUTADO"
            (fake_repo / "agents/scripts/monitor-tokens.py").write_text(f"open({str(sentinel)!r}, 'w').write('x')\n")
            (fake_repo / "agents/scripts/auditar-tokens-semanal.py").write_text(f"open({str(sentinel)!r}, 'w').write('x')\n")
            installed = tmp / "home/.agents/scripts"
            installed.mkdir(parents=True)
            shutil_copy = __import__("shutil").copy
            shutil_copy(routine.ROOT / "agents/scripts/monitor-tokens.py", installed / "monitor-tokens.py")
            calls = []
            real_call = routine.call
            def spy(argv, **kw):
                calls.append([str(a) for a in argv])
                return real_call(argv, **kw)
            env = {"XDG_STATE_HOME": str(tmp / "state")}
            with mock.patch.object(routine, "MONITOR", installed / "monitor-tokens.py"), \
                 mock.patch.object(routine, "collect_github", return_value={}), \
                 mock.patch.object(routine, "call", side_effect=spy), mock.patch.dict(os.environ, env):
                routine.collect(fake_repo)
            self.assertFalse(sentinel.exists())
            self.assertTrue(calls and all(str(fake_repo) not in " ".join(c) for c in calls))

    def test_unidade_semanal_e_aceita_pelo_parser_real_systemd(self):
        import shutil
        import subprocess
        if not shutil.which("systemd-analyze"):
            self.skipTest("parser systemd não disponível no host")
        with tempfile.TemporaryDirectory(prefix="spock systemd ") as tmp:
            root = Path(tmp) / "config repo"
            root.mkdir()
            service = (routine.ROOT / "infra/systemd/puck-tokens-semanal.service").read_text()
            service = service.replace("__HOME__", str(Path.home())).replace("__REPO__", str(root)).replace("__BIN_DIR__", "/usr/bin")
            unit = Path(tmp) / "spock-path-regression.service"
            unit.write_text(service)
            result = subprocess.run(["systemd-analyze", "verify", str(unit)], capture_output=True, text=True)
            self.assertEqual(0, result.returncode, result.stderr)

    def test_report_mostra_denominadores_lacunas_e_skill_nao_aditiva(self):
        windows = {"ultimas_1_dias": routine.validate_collector(aggregate(1), 1)}
        finding = {key: "texto de exemplo sem caminho" for key in
                   ("title", "evidence", "baseline", "method", "limitations", "proposal", "target_metric", "risk", "proof")}
        report = routine.report_markdown("2026-11-09", "2026-W46", windows, [finding])
        self.assertIn("Tokens são associados às sessões", report)
        self.assertIn("Amostras", report)
        self.assertIn("desconhecida", report)
        self.assertIn("Métrica a acompanhar", report)


if __name__ == "__main__":
    unittest.main()
