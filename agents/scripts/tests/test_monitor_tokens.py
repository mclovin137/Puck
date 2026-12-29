import importlib.util
import contextlib
import io
import json
import sqlite3
import os
import shutil
import subprocess
import tempfile
import time
import unittest
import unittest.mock
from datetime import datetime, timedelta, timezone
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "monitor-tokens.py"
spec = importlib.util.spec_from_file_location("monitor_tokens", SCRIPT)
monitor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor)


def line(obj):
    return (json.dumps(obj) + "\n").encode()


class MonitorTokensTests(unittest.TestCase):
    def test_codex_fork_usage_ignores_parent_and_incremental_upsert_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "codex"
            root.mkdir()
            db = sqlite3.connect(Path(tmp) / "usage.sqlite3")
            monitor.init_db(db)
            now = datetime.now(timezone.utc).isoformat()
            child_id = "22222222-2222-4222-8222-222222222222"
            path = root / f"rollout-{child_id}.jsonl"
            path.write_bytes(b"".join([
                line({"type": "session_meta", "payload": {"id": "11111111-1111-4111-8111-111111111111"}}),
                line({"type": "turn_context", "payload": {"turn_id": "parent-turn", "model": "parent-model", "effort": "high", "agent_role": "parent-role"}}),
                line({"type": "response_item", "payload": {"type": "function_call", "name": "exec_command", "call_id": "inherited-tool", "arguments": "cat /opt/skills/old-skill/SKILL.md", "turn_id": "parent-turn"}}),
                line({"type": "token_usage_record", "payload": {"thread_id": "11111111-1111-4111-8111-111111111111", "turn_id": "parent-turn", "id": "parent-response", "usage": {"input_tokens": 900}}}),
                line({"type": "session_meta", "payload": {"id": child_id, "agent_role": "worker", "task_id": "T-42"}}),
                line({"type": "turn_context", "payload": {"turn_id": "child-turn", "model": "gpt-test", "effort": "medium", "agent_role": "worker"}}),
                line({"type": "response_item", "payload": {"type": "function_call", "name": "exec_command", "call_id": "not-read", "arguments": "touch /opt/skills/not-read/SKILL.md", "turn_id": "child-turn"}}),
                line({"type": "response_item", "payload": {"type": "function_call", "name": "exec_command", "call_id": "own-tool", "arguments": "cat /opt/skills/real-skill/SKILL.md", "turn_id": "child-turn"}}),
                line({"type": "token_usage_record", "timestamp": now, "payload": {"thread_id": child_id, "turn_id": "child-turn", "id": "response-1", "usage": {"input_tokens": 120, "cached_input_tokens": 30, "cache_write_input_tokens": 9, "output_tokens": 40, "reasoning_output_tokens": 10}}}),
            ]))
            self.assertEqual(monitor.ingest(db, "codex", root), (1, 0))
            self.assertEqual(monitor.ingest(db, "codex", root), (0, 0))
            self.assertEqual(db.execute("SELECT COUNT(*), SUM(input_tokens), SUM(cache_read_tokens), SUM(cache_write_tokens), model, effort, role,task_id FROM usage").fetchone(), (1, 120, 30, 9, "gpt-test", "medium", "worker", "T-42"))
            self.assertEqual(db.execute("SELECT skill,provenance,confidence FROM skill_events").fetchall(), [("real-skill", "codex_skill_md_path", "heuristica")])
            self.assertNotIn("cat /opt/skills/real-skill/SKILL.md", repr(db.execute("SELECT * FROM skill_events").fetchall()))
            db.close()

    def test_codex_session_meta_role_parent_enrich_existing_rows_on_reprocess(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "codex"
            root.mkdir()
            db = sqlite3.connect(Path(tmp) / "usage.sqlite3")
            # Existing production DB shape from before metadata enrichment.
            db.execute("CREATE TABLE usage (client TEXT NOT NULL,event_id TEXT NOT NULL,timestamp TEXT,session_id TEXT,parent_id TEXT,role TEXT,model TEXT,effort TEXT,input_tokens INTEGER,cache_read_tokens INTEGER,cache_write_tokens INTEGER,output_tokens INTEGER,reasoning_tokens INTEGER,PRIMARY KEY(client,event_id))")
            db.execute("CREATE TABLE cursors (file_key TEXT PRIMARY KEY,offset INTEGER NOT NULL,prefix_sig TEXT)")
            db.execute("CREATE TABLE file_meta (file_key TEXT PRIMARY KEY,thread_id TEXT)")
            db.execute("CREATE TABLE turn_meta (file_key TEXT NOT NULL,turn_id TEXT NOT NULL,model TEXT,effort TEXT,role TEXT,parent_agent TEXT,PRIMARY KEY(file_key,turn_id))")
            monitor.init_db(db)
            thread = "44444444-4444-4444-8444-444444444444"
            now = datetime.now(timezone.utc).isoformat()
            path = root / f"rollout-{thread}.jsonl"
            path.write_bytes(b"".join([
                line({"type": "session_meta", "payload": {"id": thread, "agent_role": "worker", "parent_thread_id": "root-thread", "forked_from_id": "ignored-parent", "source": {"subagent": {"thread_spawn": {"agent_role": "nested-role"}}}}}),
                line({"type": "turn_context", "payload": {"thread_id": thread, "turn_id": "own-turn", "model": "gpt-real-shape", "effort": "medium"}}),
                line({"type": "token_usage_record", "timestamp": now, "payload": {"thread_id": thread, "turn_id": "own-turn", "id": "response-1", "usage": {"input_tokens": 120, "cached_input_tokens": 30, "output_tokens": 40, "reasoning_output_tokens": 10}}}),
            ]))
            key = monitor.hashlib.sha256(str(path.resolve()).encode()).hexdigest()
            prefix = monitor.hashlib.sha256(path.read_bytes()[:4096]).hexdigest()
            db.execute("INSERT INTO usage (client,event_id,timestamp,session_id,input_tokens,cache_read_tokens,cache_write_tokens,output_tokens,reasoning_tokens) VALUES (?,?,?,?,?,?,?,?,?)", ("codex", f"{thread}:response-1", now, thread, 120, 30, 7, 40, 10))
            db.execute("INSERT INTO cursors (file_key,offset,prefix_sig) VALUES (?,?,?)", (key, path.stat().st_size, prefix))
            db.execute("INSERT INTO file_meta (file_key,thread_id) VALUES (?,?)", (key, thread))
            db.commit()
            self.assertEqual(monitor.ingest(db, "codex", root), (0, 0))
            self.assertIsNone(db.execute("SELECT role FROM usage WHERE client='codex'").fetchone()[0])
            self.assertEqual(monitor.ingest(db, "codex", root, reprocess=True), (1, 0))
            self.assertEqual(db.execute("SELECT COUNT(*),role,parent_id,model,effort,input_tokens,cache_write_tokens,output_tokens FROM usage").fetchone(), (1, "worker", "root-thread", "gpt-real-shape", "medium", 120, 7, 40))
            db.close()

    def test_codex_nested_agent_role_and_forked_from_parent_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "codex"
            root.mkdir()
            db = sqlite3.connect(Path(tmp) / "usage.sqlite3")
            monitor.init_db(db)
            thread = "55555555-5555-4555-8555-555555555555"
            now = datetime.now(timezone.utc).isoformat()
            path = root / f"rollout-{thread}.jsonl"
            path.write_bytes(b"".join([
                line({"type": "session_meta", "payload": {"id": thread, "forked_from_id": "parent-thread", "source": {"subagent": {"thread_spawn": {"agent_role": "neo"}}}}}),
                line({"type": "turn_context", "payload": {"turn_id": "t1", "model": "gpt-real-shape", "effort": "medium"}}),
                line({"type": "token_usage_record", "timestamp": now, "payload": {"thread_id": thread, "turn_id": "t1", "id": "r1", "usage": {"input_tokens": 10, "output_tokens": 3}}}),
            ]))
            self.assertEqual(monitor.ingest(db, "codex", root), (1, 0))
            self.assertEqual(db.execute("SELECT role,parent_id FROM usage").fetchone(), ("neo", "parent-thread"))
            db.close()

    def test_sync_scripts_collect_on_feature_branch_without_export_or_push(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = tmp / "repo"
            repo.mkdir()
            home = tmp / "home"
            (home / ".agents/scripts").mkdir(parents=True)
            marker = tmp / "collected"
            # Coletor INSTALADO é o executado; o do repositório nunca roda.
            (home / ".agents/scripts/monitor-tokens.py").write_text(
                "from pathlib import Path\nPath(" + repr(str(marker)) + ").write_text('ok')\n")
            lib = home / ".local/lib/puck"
            lib.mkdir(parents=True)
            export_marker = tmp / "exported"
            (lib / "exportar.sh").write_text("#!/bin/sh\ntouch " + str(export_marker) + "\n")
            (lib / "exportar.sh").chmod(0o755)
            shutil.copy(Path(__file__).parents[3] / "manutencao/sincronizar-diario.sh", lib / "sincronizar-diario.sh")
            hook = Path(__file__).parents[2] / "hooks/sincronizar-config.sh"
            fakebin = tmp / "bin"
            fakebin.mkdir()
            git_calls = tmp / "git-calls"
            fake_git = fakebin / "git"
            fake_git.write_text("#!/bin/sh\necho \"$*\" >> \"$GIT_CALLS\"\nif [ \"$1\" = branch ]; then echo feature/test; fi\n")
            fake_git.chmod(0o755)
            (home / ".agents/.puck-repo").write_text(str(repo))
            env = os.environ.copy()
            env.update(HOME=str(home), PATH=str(fakebin) + os.pathsep + env["PATH"], GIT_CALLS=str(git_calls))
            subprocess.run(["bash", str(lib / "sincronizar-diario.sh")], env=env, check=True, timeout=10)
            self.assertTrue(marker.exists())
            self.assertFalse(export_marker.exists())
            self.assertNotIn("push", git_calls.read_text())
            marker.unlink()
            subprocess.run(["bash", str(hook)], input="{}", text=True, env=env, check=True, timeout=10)
            deadline = time.monotonic() + 5
            while not marker.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertTrue(marker.exists())
            self.assertFalse(export_marker.exists())
            self.assertNotIn("push", git_calls.read_text())

    def test_claude_streaming_duplicate_uses_max_and_input_includes_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "claude"
            root.mkdir()
            db = sqlite3.connect(Path(tmp) / "usage.sqlite3")
            monitor.init_db(db)
            now = datetime.now(timezone.utc).isoformat()
            def rec(fresh, read, created, output):
                return {"type": "assistant", "timestamp": now, "sessionId": "s", "parentUuid": "parent-message-not-agent", "attributionAgent": "worker-agent", "agentId": "agent-id", "isSidechain": True, "message": {"id": "msg-1", "model": "claude-test", "usage": {"input_tokens": fresh, "cache_read_input_tokens": read, "cache_creation_input_tokens": created, "output_tokens": output}}}
            (root / "session.jsonl").write_bytes(line(rec(10, 20, 5, 7)) + line(rec(10, 30, 5, 12)))
            self.assertEqual(monitor.ingest(db, "claude", root), (2, 0))
            self.assertEqual(db.execute("SELECT COUNT(*), input_tokens, cache_read_tokens, cache_write_tokens, output_tokens FROM usage").fetchone(), (1, 45, 30, 5, 12))
            self.assertEqual(db.execute("SELECT role,parent_id,session_id FROM usage").fetchone(), ("worker-agent", None, "s"))
            db.close()

    def test_incomplete_final_jsonl_line_is_retried_and_report_only_does_not_create_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            root = tmp / "codex"
            root.mkdir()
            db_path = tmp / "usage.sqlite3"
            db = sqlite3.connect(db_path)
            monitor.init_db(db)
            session_id = "33333333-3333-4333-8333-333333333333"
            path = root / f"rollout-{session_id}.jsonl"
            prefix = line({"type": "session_meta", "payload": {"id": session_id}})
            partial = b'{"type":"token_usage_record","payload":{"thread_id":"' + session_id.encode() + b'","id":"r","usage":{"input_tokens":2}}'
            path.write_bytes(prefix + partial)
            self.assertEqual(monitor.ingest(db, "codex", root), (0, 0))
            path.write_bytes(prefix + partial + b"}\n")
            self.assertEqual(monitor.ingest(db, "codex", root), (1, 0))
            db.close()
            absent_db = tmp / "does-not-exist.sqlite3"
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(monitor.main(["--somente-relatorio", "--db", str(absent_db)]), 0)
            self.assertFalse(absent_db.exists())

    def test_explicit_result_flow_json_is_aggregated_safely_and_idempotently(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "usage.sqlite3"
            session = "66666666-6666-4666-8666-666666666666"
            common = ["--db", str(db_path)]
            result_args = common + ["--registrar-resultado", "--cliente", "codex", "--sessao", session,
                "--tarefa", "T-123", "--resultado", "aceito", "--agente", "spock",
                "--testes-passaram", "2", "--testes-falharam", "1", "--revisao", "aprovada", "--evidencia-id", "ev-abc"]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(monitor.main(result_args), 0)
                self.assertEqual(monitor.main(result_args), 0)
            start = (datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=5)).isoformat()
            end = (datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=4)).isoformat()
            flow_args = common + ["--registrar-fluxo", "--cliente", "codex", "--sessao", session,
                "--tarefa", "T-123", "--fase", "entrega", "--inicio", start, "--fim", end,
                "--rodadas-revisao", "1", "--retrabalhos", "0", "--evidencia-id", "flow-1"]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(monitor.main(flow_args), 0)
            db = sqlite3.connect(db_path)
            monitor.put(db, {"client": "codex", "event_id": "private-response-id", "timestamp": (datetime.fromisoformat(start) + timedelta(seconds=30)).isoformat(),
                "session_id": session, "parent_id": None, "role": "worker", "model": "gpt-model", "effort": "medium",
                "input_tokens": 10, "cache_read_tokens": 2, "cache_write_tokens": None, "output_tokens": 4, "reasoning_tokens": None, "task_id": "T-123"})
            db.commit()
            report = monitor.json_report(db, 7)
            serialized = json.dumps(report, ensure_ascii=False)
            self.assertNotIn(session, serialized)
            self.assertNotIn("T-123", serialized)
            self.assertNotIn("private-response-id", serialized)
            self.assertEqual(report["qualidade"]["amostras"], 1)
            self.assertEqual(report["qualidade"]["taxa_aceite"], 1.0)
            self.assertEqual(report["fluxo"]["por_fase"][-1]["duracao_segundos"]["soma"], 60.0)
            self.assertEqual(report["fluxo"]["tokens_por_entrega"]["tokens"]["entrada"], 10)
            self.assertFalse(report["fluxo"]["tokens_por_entrega"]["tokens_aditivos"])
            db.close()

    def test_flow_rejects_reversed_interval_and_json_absent_database_has_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "invalid.sqlite3"
            args = ["--db", str(db_path), "--registrar-fluxo", "--cliente", "codex", "--sessao", "abc",
                    "--tarefa", "T-1", "--fase", "validacao", "--inicio", "2026-11-04T12:00:00Z", "--fim", "2026-11-04T11:00:00Z"]
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                monitor.main(args)
            self.assertFalse(db_path.exists())
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(monitor.main(["--db", str(db_path), "--somente-relatorio", "--json"]), 0)
            absent = json.loads(output.getvalue())
            self.assertFalse(absent["coleta"]["banco_disponivel"])
            self.assertIn("fluxo", absent)
            existing = Path(tmp) / "existing.sqlite3"
            db = sqlite3.connect(existing)
            monitor.init_db(db)
            db.commit()
            db.close()
            before = existing.read_bytes()
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(monitor.main(["--db", str(existing), "--somente-relatorio", "--json"]), 0)
            self.assertEqual(existing.read_bytes(), before)

    def test_json_reader_handles_pre_enrichment_database_without_mutating_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "legacy.sqlite3"
            db = sqlite3.connect(db_path)
            db.execute("CREATE TABLE usage (client TEXT NOT NULL,event_id TEXT NOT NULL,timestamp TEXT,session_id TEXT,parent_id TEXT,role TEXT,model TEXT,effort TEXT,input_tokens INTEGER,cache_read_tokens INTEGER,cache_write_tokens INTEGER,output_tokens INTEGER,reasoning_tokens INTEGER,PRIMARY KEY(client,event_id))")
            now = datetime.now(timezone.utc).isoformat()
            db.execute("INSERT INTO usage VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", ("codex", "private-response", now, "private-session", None, None, "gpt-model", "medium", 10, 2, None, 4, None))
            db.commit()
            db.close()
            before = db_path.read_bytes()
            db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            report = monitor.json_report(db, 7)
            db.close()
            serialized = json.dumps(report)
            self.assertNotIn("private-response", serialized)
            self.assertNotIn("private-session", serialized)
            self.assertEqual(report["por_tarefa"][0]["categoria"], "desconhecida")
            self.assertEqual(report["coleta"]["clientes"]["codex"]["eventos"], None)
            self.assertEqual(db_path.read_bytes(), before)

    def test_database_and_report_do_not_contain_conversation_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "claude"
            root.mkdir()
            db_path = Path(tmp) / "usage.sqlite3"
            db = sqlite3.connect(db_path)
            monitor.init_db(db)
            now = datetime.now(timezone.utc).isoformat()
            record = {"type": "assistant", "timestamp": now, "sessionId": "claude-session", "prompt": "PRIVATE_PROMPT", "message": {"id": "m", "model": "model-x", "content": [{"type": "text", "text": "PRIVATE_OUTPUT"}, {"type": "tool_use", "id": "toolu_1", "name": "Skill", "input": {"skill": "humanizer", "prompt": "PRIVATE_SKILL_ARGUMENT"}}], "usage": {"input_tokens": 4, "output_tokens": 2}}}
            (root / "session.jsonl").write_bytes(line(record))
            monitor.ingest(db, "claude", root)
            report = monitor.summarize(db, 7)
            stored = repr(db.execute("SELECT * FROM usage").fetchall())
            stored += repr(db.execute("SELECT * FROM skill_events").fetchall())
            public = json.dumps(monitor.json_report(db, 7), ensure_ascii=False)
            self.assertNotIn("PRIVATE_PROMPT", report + stored)
            self.assertNotIn("PRIVATE_OUTPUT", report + stored)
            self.assertNotIn("PRIVATE_SKILL_ARGUMENT", report + stored)
            self.assertNotIn("PRIVATE_PROMPT", public)
            self.assertNotIn("claude-session", public)
            self.assertEqual(db.execute("SELECT skill FROM skill_events").fetchone(), ("humanizer",))
            db.close()


SECRET_DIR = "/home/PRIVATE_USER/PRIVATE_PROJECT"


def claude_msg(msg_id, blocks, usage=None, ts=None):
    return line({"type": "assistant", "timestamp": ts or datetime.now(timezone.utc).isoformat(), "sessionId": "claude-session",
                 "message": {"id": msg_id, "model": "claude-test", "content": blocks,
                             "usage": usage or {"input_tokens": 10, "cache_read_input_tokens": 100, "cache_creation_input_tokens": 5, "output_tokens": 50}}})


def tool(name, path, tid):
    key = "notebook_path" if name == "NotebookEdit" else "file_path"
    return {"type": "tool_use", "id": tid, "name": name, "input": {key: f"{SECRET_DIR}/{path}", "content": "PRIVATE_CONTENT"}}


def patch(*entries):
    return "*** Begin Patch\n" + "".join(f"*** {kind} File: {SECRET_DIR}/{path}\n@@\n+PRIVATE_CONTENT\n" for kind, path in entries) + "*** End Patch\n"


class ActivityTests(unittest.TestCase):
    def test_classify_path_categories(self):
        c = monitor.classify_path
        self.assertEqual(c("src/app.py"), "codigo")
        self.assertEqual(c("hooks/guard.sh"), "codigo")
        self.assertEqual(c("src/tests/test_app.py"), "teste")
        self.assertEqual(c("web/app.spec.ts"), "teste")
        self.assertEqual(c("pkg/foo_test.go"), "teste")
        self.assertEqual(c("docs/guia.md"), "documentacao")
        self.assertEqual(c("README"), "documentacao")
        self.assertEqual(c("docs/adr/0001-x.txt"), "documentacao")
        self.assertEqual(c("diagrama.puml"), "documentacao")
        self.assertEqual(c("tests/README.md"), "documentacao")
        self.assertEqual(c("package.json"), "configuracao")
        self.assertEqual(c(".github/workflows/ci.yml"), "configuracao")
        self.assertEqual(c("Dockerfile"), "configuracao")
        self.assertEqual(c("C:\\x\\y.PY"), "codigo")

    def test_activity_from_counts_dominant_tie_and_none(self):
        self.assertEqual(monitor.activity_from_counts([0, 0, 0, 0]), "sem_escrita")
        self.assertEqual(monitor.activity_from_counts([3, 1, 0, 0]), "codigo")
        self.assertEqual(monitor.activity_from_counts([1, 0, 1, 0]), "mista")

    def test_claude_activities_split_records_privacy_and_reprocess(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "claude"
            root.mkdir()
            path = root / "s.jsonl"
            path.write_bytes(b"".join([
                claude_msg("m-code", [{"type": "thinking", "thinking": "PRIVATE_PROMPT"}]),
                claude_msg("m-code", [tool("Write", "src/a.py", "t1"), tool("Edit", "src/b.py", "t2")]),
                claude_msg("m-test", [tool("MultiEdit", "tests/test_a.py", "t3")]),
                claude_msg("m-doc", [tool("Write", "docs/a.md", "t4")]),
                claude_msg("m-cfg", [tool("Edit", "pyproject.toml", "t5")]),
                claude_msg("m-nb", [tool("NotebookEdit", "src/n.ipynb", "t6")]),
                claude_msg("m-mixed", [tool("Write", "src/a.py", "t7"), tool("Write", "docs/a.md", "t8")]),
                claude_msg("m-dom", [tool("Write", "docs/a.md", "t9"), tool("Write", "docs/b.md", "t10"), tool("Write", "src/a.py", "t11")]),
                claude_msg("m-read", [{"type": "tool_use", "id": "t12", "name": "Read", "input": {"file_path": f"{SECRET_DIR}/x.py"}}]),
                claude_msg("m-text", [{"type": "text", "text": "PRIVATE_OUTPUT"}]),
            ]))
            db = sqlite3.connect(Path(tmp) / "u.sqlite3")
            monitor.init_db(db)
            monitor.ingest(db, "claude", root)
            monitor.ingest(db, "claude", root, reprocess=True)  # idempotente
            got = dict(db.execute("SELECT event_id,activity FROM usage").fetchall())
            self.assertEqual(got, {"m-code": "codigo", "m-test": "teste", "m-doc": "documentacao", "m-cfg": "configuracao",
                                   "m-nb": "codigo", "m-mixed": "mista", "m-dom": "documentacao", "m-read": "sem_escrita", "m-text": "sem_escrita"})
            self.assertEqual(db.execute("SELECT files_codigo,files_documentacao FROM usage WHERE event_id='m-dom'").fetchone(), (1, 2))
            self.assertEqual(db.execute("SELECT files_codigo FROM usage WHERE event_id='m-code'").fetchone(), (2,))
            dump = repr(db.execute("SELECT * FROM usage").fetchall()) + repr(db.execute("SELECT * FROM file_meta").fetchall())
            for secret in ("PRIVATE_USER", "PRIVATE_PROJECT", "PRIVATE_CONTENT", "src/a.py", "a.md", "PRIVATE_OUTPUT"):
                self.assertNotIn(secret, dump)
            report = monitor.json_report(db, 7)
            rows = {a["categoria"]: a for a in report["por_atividade"]["por_cliente"][0]["atividades"]}
            self.assertEqual(rows["codigo"]["respostas"], 2)
            self.assertEqual(rows["codigo"]["arquivos_escritos"], 3)
            self.assertEqual(rows["codigo"]["tokens"]["saida"], 100)
            self.assertEqual(rows["codigo"]["saida_por_arquivo"], 33.33)
            self.assertEqual(rows["sem_escrita"]["arquivos_escritos"], None)
            self.assertEqual(round(sum(a["participacao_saida_pct"] for a in rows.values()), 1), 100.0)
            self.assertNotIn("PRIVATE", json.dumps(report) + monitor.summarize(db, 7))
            self.assertIn("Atividade (claude)", monitor.summarize(db, 7))
            db.close()

    def test_codex_activities_attach_to_next_own_response_and_privacy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "codex"
            root.mkdir()
            tid = "33333333-3333-4333-8333-333333333333"
            now = datetime.now(timezone.utc).isoformat()
            usage = lambda rid: line({"type": "token_usage_record", "timestamp": now, "payload": {"thread_id": tid, "turn_id": "t", "id": rid, "usage": {"input_tokens": 100, "output_tokens": 20}}})
            call = lambda cid, text, kind="custom_tool_call": line({"type": "response_item", "payload": {"type": kind, "name": "apply_patch", "call_id": cid, "input": text}})
            shell_patch = line({"type": "response_item", "payload": {"type": "function_call", "name": "exec_command", "call_id": "sh", "arguments": json.dumps({"cmd": "apply_patch <<'EOF'\n" + patch(("Add", "docs/x.md")) + "EOF"})}})
            (root / f"rollout-{tid}.jsonl").write_bytes(b"".join([
                line({"type": "session_meta", "payload": {"id": tid}}),
                line({"type": "turn_context", "payload": {"turn_id": "t", "model": "gpt-test"}}),
                call("c1", patch(("Add", "src/a.py"), ("Update", "src/b.py"))), usage("r-code"),
                call("c2", patch(("Update", "tests/test_a.py"))), usage("r-test"),
                shell_patch, usage("r-doc"),
                call("c4", patch(("Update", "ci/config.yaml"))), usage("r-cfg"),
                call("c5", patch(("Add", "src/a.py"), ("Delete", "docs/old.md"))), usage("r-mixed"),
                line({"type": "response_item", "payload": {"type": "function_call", "name": "exec_command", "call_id": "rd", "arguments": "{\"cmd\":\"cat src/a.py\"}"}}), usage("r-read"),
            ]))
            db = sqlite3.connect(Path(tmp) / "u.sqlite3")
            monitor.init_db(db)
            monitor.ingest(db, "codex", root)
            monitor.ingest(db, "codex", root, reprocess=True)
            got = {k.split(":", 1)[1]: v for k, v in db.execute("SELECT event_id,activity FROM usage")}
            self.assertEqual(got, {"r-code": "codigo", "r-test": "teste", "r-doc": "documentacao", "r-cfg": "configuracao", "r-mixed": "mista", "r-read": "sem_escrita"})
            dump = repr(db.execute("SELECT * FROM usage").fetchall()) + repr(db.execute("SELECT * FROM file_meta").fetchall())
            for secret in ("PRIVATE", "src/a.py", "docs/x.md", "apply_patch"):
                self.assertNotIn(secret, dump)
            db.close()

    def test_shell_write_targets_detects_and_avoids_false_positives(self):
        t = monitor.shell_write_targets
        self.assertEqual(t("sed -i 's/a/b/' src/a.py"), ["src/a.py"])
        self.assertEqual(t("sed -i.bak -e 's/a/b/' x.md y.md"), ["x.md", "y.md"])
        self.assertEqual(t("perl -pi -e 's/a/b/' a.pl"), ["a.pl"])
        self.assertEqual(t("echo hi > out.json"), ["out.json"])
        self.assertEqual(t("echo hi >> docs/a.md"), ["docs/a.md"])
        self.assertEqual(t("make 2>&1 | tee -a build.log"), ["build.log"])
        self.assertEqual(t("cp a.py b/c.py && mv x y.md"), ["b/c.py", "y.md"])
        self.assertEqual(t("cat > src/x.py <<'EOF'\nprint(1 > 2)\nEOF"), ["src/x.py"])
        for command in ("ls 2>&1", "ls > /dev/null 2>&1", "grep 'a>b' f.py", "echo a > $F", "echo a > /tmp/x",
                        "python3 - <<'EOF'\nopen('x.py','w').write('a')\nEOF", "cat src/a.py", "echo 'aberta"):
            self.assertEqual(t(command), [], command)

    def test_shell_writes_claude_and_codex_origin_counts_and_privacy(self):
        with tempfile.TemporaryDirectory() as tmp:
            croot, xroot = Path(tmp) / "claude", Path(tmp) / "codex"
            croot.mkdir(); xroot.mkdir()
            bash = lambda tid, cmd: {"type": "tool_use", "id": tid, "name": "Bash", "input": {"command": cmd}}
            (croot / "s.jsonl").write_bytes(b"".join([
                claude_msg("c-sh", [bash("b1", f"sed -i 's/a/b/' {SECRET_DIR}/src/a.py")]),
                claude_msg("c-mix", [tool("Write", "docs/a.md", "w1"), bash("b2", f"echo x > {SECRET_DIR}/src/b.py"), bash("b3", f"echo y >> {SECRET_DIR}/src/c.py")]),
                claude_msg("c-fp", [bash("b4", "ls 2>&1 > /dev/null; grep 'a>b' f")]),
            ]))
            tid = "44444444-4444-4444-8444-444444444444"
            now = datetime.now(timezone.utc).isoformat()
            usage = lambda rid: line({"type": "token_usage_record", "timestamp": now, "payload": {"thread_id": tid, "turn_id": "t", "id": rid, "usage": {"input_tokens": 100, "output_tokens": 20}}})
            execc = lambda cid, cmd: line({"type": "response_item", "payload": {"type": "function_call", "name": "exec_command", "call_id": cid, "arguments": json.dumps({"cmd": cmd})}})
            (xroot / f"rollout-{tid}.jsonl").write_bytes(b"".join([
                line({"type": "session_meta", "payload": {"id": tid}}),
                line({"type": "turn_context", "payload": {"turn_id": "t", "model": "gpt-test"}}),
                execc("e1", f"cat > {SECRET_DIR}/docs/n.md <<'EOF'\nPRIVATE_CONTENT\nEOF"), usage("x-doc"),
                execc("e2", "echo ok 2>&1 | tee -a /dev/null"), usage("x-none"),
            ]))
            db = sqlite3.connect(Path(tmp) / "u.sqlite3")
            monitor.init_db(db)
            monitor.ingest(db, "claude", croot); monitor.ingest(db, "codex", xroot)
            monitor.ingest(db, "claude", croot, reprocess=True)
            rows = {k.split(":")[-1]: v for k, *v in db.execute("SELECT event_id,activity,files_shell,files_codigo,files_documentacao FROM usage")}
            self.assertEqual(rows["c-sh"], ["codigo", 1, 1, 0])
            self.assertEqual(rows["c-mix"], ["codigo", 2, 2, 1])
            self.assertEqual(rows["c-fp"], ["sem_escrita", 0, 0, 0])
            self.assertEqual(rows["x-doc"], ["documentacao", 1, 0, 1])
            self.assertEqual(rows["x-none"], ["sem_escrita", 0, 0, 0])
            dump = repr(db.execute("SELECT * FROM usage").fetchall())
            for secret in ("PRIVATE", "src/a.py", "sed -i", "n.md"):
                self.assertNotIn(secret, dump)
            report = monitor.json_report(db, 7)
            claude = next(c for c in report["por_atividade"]["por_cliente"] if c["cliente"] == "claude")
            self.assertEqual(claude["resumo"]["arquivos_escritos"], 4)
            self.assertEqual(claude["resumo"]["arquivos_via_shell"], 3)
            self.assertEqual(claude["resumo"]["arquivos_via_ferramenta"], 1)
            self.assertEqual(claude["resumo"]["respostas_sem_escrita"], 1)
            self.assertEqual(claude["resumo"]["turnos_sem_escrita_por_arquivo_escrito"], 0.25)
            self.assertEqual(claude["resumo"]["contexto_medio_por_resposta"], 115)
            self.assertEqual(claude["resumo"]["percentil_90_contexto"], 115)
            self.assertIn("via shell", monitor.summarize(db, 7))
            self.assertNotIn("PRIVATE", json.dumps(report))
            db.close()

    def test_context_metrics_zero_denominators_are_nd(self):
        self.assertIsNone(monitor.percentile_90([]))
        self.assertEqual(monitor.percentile_90(list(range(1, 11))), 9)
        summary = monitor.activity_summary([{"activity": "sem_escrita", "input_tokens": None}])
        self.assertIsNone(summary["turnos_sem_escrita_por_arquivo_escrito"])
        self.assertIsNone(summary["contexto_medio_por_resposta"])
        self.assertEqual(summary["respostas_com_entrada"], 0)

    def test_deeply_nested_json_is_invalid_line_and_cursor_advances(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "claude"
            root.mkdir()
            path = root / "s.jsonl"
            deep = b"[" * 200_000 + b"\n"
            nested_args = line({"type": "assistant", "sessionId": "claude-session", "message": {"id": "m-ok", "model": "m", "content": [], "usage": {"input_tokens": 1, "output_tokens": 2}}})
            path.write_bytes(deep + nested_args)
            db = sqlite3.connect(Path(tmp) / "u.sqlite3")
            monitor.init_db(db)
            self.assertEqual(monitor.ingest(db, "claude", root), (1, 1))
            self.assertEqual(db.execute("SELECT offset FROM cursors").fetchone()[0], path.stat().st_size)
            self.assertEqual(monitor.ingest(db, "claude", root), (0, 0))
            db.close()
        self.assertEqual(monitor.shell_command_text("exec_command", "[" * 200_000), "")
        self.assertEqual(monitor.shell_command_text("exec_command", json.dumps({"cmd": "x" * 1_100_000})), "")
        self.assertEqual(monitor.shell_command_text("exec_command", json.dumps({"cmd": "echo a > b.md"})), "echo a > b.md")

    def test_old_database_migrates_and_reports_nd_then_reprocess_fills(self):
        with tempfile.TemporaryDirectory() as tmp:
            dbfile = Path(tmp) / "old.sqlite3"
            db = sqlite3.connect(dbfile)
            db.execute("CREATE TABLE usage (client TEXT NOT NULL,event_id TEXT NOT NULL,timestamp TEXT,session_id TEXT,parent_id TEXT,role TEXT,model TEXT,effort TEXT,input_tokens INTEGER,cache_read_tokens INTEGER,cache_write_tokens INTEGER,output_tokens INTEGER,reasoning_tokens INTEGER,PRIMARY KEY(client,event_id))")
            now = datetime.now(timezone.utc).isoformat()
            db.execute("INSERT INTO usage VALUES ('claude','m-code',?, 's',NULL,'worker','claude-test','medium',115,100,5,50,NULL)", (now,))
            db.commit()
            # relatório sem migração: colunas ausentes => n/d
            report = monitor.json_report(db, 7)
            self.assertEqual([a["categoria"] for a in report["por_atividade"]["por_cliente"][0]["atividades"]], ["n/d"])
            monitor.init_db(db)
            self.assertEqual(db.execute("SELECT activity FROM usage").fetchone(), (None,))
            root = Path(tmp) / "claude"
            root.mkdir()
            (root / "s.jsonl").write_bytes(claude_msg("m-code", [tool("Write", "src/a.py", "t1")], {"input_tokens": 10, "output_tokens": 50}))
            monitor.ingest(db, "claude", root, reprocess=True)
            self.assertEqual(db.execute("SELECT activity,input_tokens,cache_read_tokens,output_tokens,role FROM usage").fetchone(), ("codigo", 115, 100, 50, "worker"))
            by_agent = monitor.json_report(db, 7)["por_atividade"]["por_agente"]
            self.assertEqual(by_agent[0]["agente"], "worker")
            self.assertEqual(by_agent[0]["atividades"][0]["categoria"], "codigo")
            db.close()

class RelatorioSessaoModeloTests(unittest.TestCase):
    def linhas(self, role, model, sessao, n, entrada, client="claude"):
        return [{"client": client, "role": role, "model": model, "session_id": sessao, "input_tokens": entrada,
                 "timestamp": f"2026-11-0{1 + i % 3}T00:00:00+00:00"} for i in range(n)]

    def test_modelo_divergente_sessao_longa_e_contexto_geram_alertas(self):
        rows = self.linhas("severino", "claude-haiku-5-5", "s1", 250, 200_000) + self.linhas("severino", "claude-sonnet-5-5", "s2", 10, 50_000)
        sessoes, modelos, alertas = monitor.session_and_model_reports(rows, {("claude", "severino"): "sonnet"})
        self.assertEqual(sessoes[0]["sessoes"], 2)
        self.assertEqual(sessoes[0]["sessoes_longas"], 1)
        self.assertEqual(modelos[0]["respostas_divergentes"], 250)
        self.assertEqual(modelos[0]["ultima_divergencia"][:10], "2026-11-03")
        self.assertEqual({a["tipo"] for a in alertas}, {"contexto_medio_acima_da_meta", "sessao_longa", "modelo_diferente_do_configurado"})

    def test_modelo_conforme_e_desconhecido_nao_alertam(self):
        rows = self.linhas("neo", "claude-opus-5-5", "s1", 5, 50_000) + self.linhas("neo", "desconhecido", "s1", 2, 50_000)
        _, modelos, alertas = monitor.session_and_model_reports(rows, {("claude", "neo"): "opus"})
        self.assertEqual(modelos[0]["respostas_divergentes"], 0)
        self.assertEqual(alertas, [])

    def test_expected_models_le_adaptadores_claude_e_codex(self):
        with tempfile.TemporaryDirectory() as d:
            c, x = Path(d, "c"), Path(d, "x")
            c.mkdir(); x.mkdir()
            (c / "severino.md").write_text("---\nname: severino\nmodel: sonnet\neffort: medium\n---\n")
            (x / "patrick_jane.toml").write_text('model = "gpt-6.1-sol"\nmodel_reasoning_effort = "medium"\n')
            self.assertEqual(monitor.expected_models(c, x), {("claude", "severino"): "sonnet", ("codex", "patrick_jane"): "gpt-6.1-sol"})


class NomesCanonicosETiposDePapelTests(unittest.TestCase):
    def test_canonical_name_normaliza_prefixo_separador_e_alias(self):
        for bruto, esperado in (("fluxo:verificar-antes-de-concluir", "verificar-antes-de-concluir"),
                                ("fluxo-verificar-antes-de-concluir", "verificar-antes-de-concluir"),
                                ("Patrick_Jane", "patrick-jane"), ("mr_robot", "mr-robot"),
                                ("ultron", "spock"), ("produto", "sherlock"), ("severino", "severino")):
            self.assertEqual(monitor.canonical_name(bruto), esperado, bruto)
        self.assertIsNone(monitor.canonical_name(None))
        self.assertIsNone(monitor.canonical_name("../x"))

    def test_canonical_skill_nao_aplica_alias_de_papel(self):
        self.assertEqual(monitor.canonical_skill("fluxo:explorar-ideia"), "explorar-ideia")
        self.assertEqual(monitor.canonical_skill("designer"), "designer")

    def test_resolve_role_infere_oraculo_so_sem_papel_e_sem_pai(self):
        self.assertEqual(monitor.resolve_role({"role": None, "parent_id": None}), ("oraculo", True))
        self.assertEqual(monitor.resolve_role({"role": "ultron"}), ("spock", False))
        self.assertEqual(monitor.resolve_role({"role": None, "parent_id": "p1"}), ("desconhecido", False))

    def _banco(self, d):
        db = sqlite3.connect(Path(d) / "uso.sqlite3")
        monitor.init_db(db)
        agora = datetime.now(timezone.utc).isoformat()
        def uso(i, role, entrada, activity=None, files=0, parent=None, sess="s"):
            db.execute("INSERT INTO usage (client,event_id,timestamp,session_id,parent_id,role,input_tokens,output_tokens,activity,files_codigo) "
                       "VALUES ('claude',?,?,?,?,?,?,?,?,?)", (f"e{i}", agora, f"{sess}-{role}", parent, role, entrada, 10, activity, files))
        i = 0
        for role, n, entrada, act, files in (("ultron", 4, 50_000, "sem_escrita", 0), ("spock", 2, 50_000, "sem_escrita", 0),
                                              (None, 3, 150_000, "codigo", 1), ("neo", 3, 60_000, "sem_escrita", 0)):
            for _ in range(n):
                i += 1
                uso(i, role, entrada, act, files)
        # severino: 14 turnos sem escrita e 2 arquivos => 7 por arquivo, acima da meta 6
        for _ in range(14):
            i += 1; uso(i, "severino", 40_000, "sem_escrita")
        for _ in range(2):
            i += 1; uso(i, "severino", 40_000, "codigo", 1)
        # fork sem papel mas com pai: não vira oraculo
        i += 1; uso(i, None, 1_000, "sem_escrita", 0, parent="p", sess="fork")
        db.execute("INSERT INTO skill_events (client,session_id,event_id,skill,timestamp,status,provenance,confidence) VALUES "
                   "('claude','s','k1','fluxo:explorar-ideia',?,'desconhecido','x','alta'),('claude','s','k2','fluxo-explorar-ideia',?,'desconhecido','x','alta'),"
                   "('claude','s','k3','explorar-ideia',?,'desconhecido','x','alta')", (agora, agora, agora))
        db.commit()
        return db

    def test_relatorio_unifica_papeis_skills_e_atribui_oraculo_inferido(self):
        with tempfile.TemporaryDirectory() as d:
            rel = monitor.json_report(self._banco(d), 7)
        agentes = {a["agente"]: a for a in rel["por_agente"]}
        self.assertEqual(agentes["spock"]["respostas"], 6)  # ultron + spock
        self.assertNotIn("ultron", agentes)
        self.assertEqual(agentes["oraculo"]["metodo"], "inferido: sessão principal")
        self.assertEqual(agentes["oraculo"]["respostas_inferidas"], 3)
        self.assertIn("desconhecido", agentes)  # fork com pai segue desconhecido
        self.assertEqual(agentes["desconhecido"]["respostas"], 1)
        skills = [s for s in rel["por_skill"] if s["skill"] == "explorar-ideia"]
        self.assertEqual(len(skills), 1)
        self.assertEqual(skills[0]["invocacoes"], 3)
        self.assertFalse([s for s in rel["por_skill"] if "fluxo" in s["skill"]])

    def test_metas_por_tipo_de_papel_e_alertas(self):
        with tempfile.TemporaryDirectory() as d:
            rel = monitor.json_report(self._banco(d), 7)
        por = {p["papel"]: p for p in rel["por_sessao"]}
        self.assertEqual(por["severino"]["tipo_papel"], "executa")
        self.assertEqual(por["severino"]["turnos_sem_escrita_por_arquivo_escrito"], 7.0)
        self.assertEqual(por["neo"]["tipo_papel"], "revisa")
        self.assertNotIn("turnos_sem_escrita_por_arquivo_escrito", por["neo"])
        self.assertEqual(por["neo"]["metas"]["turnos_sem_escrita_por_arquivo_escrito"], "não se aplica")
        alertas = {(a["tipo"], a["papel"]) for a in rel["alertas"]}
        self.assertIn(("turnos_sem_escrita_acima_da_meta", "severino"), alertas)
        self.assertNotIn(("turnos_sem_escrita_acima_da_meta", "neo"), alertas)
        self.assertNotIn(("turnos_sem_escrita_acima_da_meta", "spock"), alertas)  # executa, mas ratio n/d (0 arquivos)
        self.assertIn(("contexto_medio_acima_da_meta", "oraculo"), alertas)
        self.assertEqual(por["oraculo"]["inferido"], 3)

    def test_revisor_respostas_por_revisao_usa_amostras_com_revisao_informada(self):
        rows = [{"client": "claude", "role": "neo", "session_id": "s", "input_tokens": 1} for _ in range(10)]
        sess, _, _ = monitor.session_and_model_reports(rows, {}, {("claude", "neo"): 2})
        self.assertEqual(sess[0]["respostas_por_revisao"], 5.0)
        sess, _, _ = monitor.session_and_model_reports(rows, {})
        self.assertIsNone(sess[0]["respostas_por_revisao"])

    def test_resumo_textual_usa_nome_canonico(self):
        with tempfile.TemporaryDirectory() as d:
            texto = monitor.summarize(self._banco(d), 7)
        self.assertIn("papel spock |", texto)
        self.assertNotIn("papel ultron", texto)
        self.assertIn("papel oraculo (inferido: sessão principal)", texto)


class OrcamentoMedicaoBackupTests(unittest.TestCase):
    """E3 (overhead), E4 (fase conhecida, skill por resposta, duração) e E5 (backup verificável)."""

    def _db(self, tmp):
        db = sqlite3.connect(Path(tmp) / "usage.sqlite3")
        monitor.init_db(db)
        return db

    def _usage(self, db, event_id, ts, inp, out, session="s1", task="v1.5.0"):
        db.execute("INSERT INTO usage (client,event_id,timestamp,session_id,role,model,input_tokens,output_tokens,task_id) VALUES ('claude',?,?,?,?,?,?,?,?)",
                   (event_id, ts.isoformat(), session, "severino", "m", inp, out, task))

    def _flow(self, db, phase, start, end, category=None, task="v1.5.0", session="s1"):
        db.execute("INSERT INTO flow_events (client,session_id,task_id,phase,start_at,end_at,evidence_hash,created_at,category) VALUES ('claude',?,?,?,?,?,?,?,?)",
                   (session, task, phase, start.isoformat(), end.isoformat(), f"{phase}{start}", datetime.now(timezone.utc).isoformat(), category))

    def test_overhead_separado_da_implementacao_e_alerta_acima_de_40pct(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = self._db(tmp)
            t0 = datetime.now(timezone.utc) - timedelta(hours=3)
            self._flow(db, "implementacao", t0, t0 + timedelta(hours=1))
            self._flow(db, "overhead", t0 + timedelta(hours=1), t0 + timedelta(hours=2), "gates")
            self._usage(db, "a", t0 + timedelta(minutes=10), 600, 0)
            self._usage(db, "b", t0 + timedelta(hours=1, minutes=10), 300, 100)
            db.commit()
            rel = monitor.json_report(db, 7)
            ver = rel["overhead"]["por_tarefa"][0]
            self.assertEqual((ver["tokens_total"], ver["tokens_overhead"], ver["tokens_implementacao_e_demais"]), (1000, 400, 600))
            self.assertEqual(ver["por_categoria"], {"gates": 400})
            self.assertFalse(ver["acima_do_limite"])
            self._usage(db, "c", t0 + timedelta(hours=1, minutes=20), 500, 0)
            db.commit()
            rel = monitor.json_report(db, 7)
            self.assertTrue(rel["overhead"]["por_tarefa"][0]["acima_do_limite"])
            self.assertIn("overhead_acima_de_40pct_da_tarefa", [a["tipo"] for a in rel["alertas"]])

    def test_fase_conhecida_meta_90_com_alerta(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = self._db(tmp)
            t0 = datetime.now(timezone.utc) - timedelta(hours=3)
            self._flow(db, "implementacao", t0, t0 + timedelta(hours=1))
            for i in range(9):
                self._usage(db, f"k{i}", t0 + timedelta(minutes=i + 1), 10, 1)
            self._usage(db, "fora", t0 + timedelta(hours=2), 10, 1)
            db.commit()
            rel = monitor.json_report(db, 7)
            self.assertEqual(rel["fase_conhecida"]["fracao"], 0.9)
            self.assertFalse(rel["fase_conhecida"]["abaixo_da_meta"])
            self._usage(db, "fora2", t0 + timedelta(hours=2, minutes=1), 10, 1)
            db.commit()
            rel = monitor.json_report(db, 7)
            self.assertTrue(rel["fase_conhecida"]["abaixo_da_meta"])
            self.assertIn("fase_conhecida_abaixo_da_meta", [a["tipo"] for a in rel["alertas"]])

    def test_entrega_padrao_nao_conta_como_fase_conhecida(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = self._db(tmp)
            t0 = datetime.now(timezone.utc) - timedelta(hours=3)
            self._flow(db, "entrega", t0, t0 + timedelta(hours=1))
            self._usage(db, "x", t0 + timedelta(minutes=5), 10, 1)
            db.commit()
            self.assertEqual(monitor.json_report(db, 7)["fase_conhecida"]["com_fase_conhecida"], 0)

    def test_skill_por_resposta_normalizada_e_tokens_da_resposta(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "claude"
            root.mkdir()
            db = self._db(tmp)
            now = datetime.now(timezone.utc).isoformat()
            rec = {"type": "assistant", "timestamp": now, "sessionId": "sess-a", "message": {"id": "msg_1", "model": "m", "content": [
                {"type": "tool_use", "id": "tu1", "name": "Skill", "input": {"skill": "fluxo:Verificar_Antes"}}], "usage": {"input_tokens": 50, "output_tokens": 7}}}
            (root / "s.jsonl").write_bytes(line(rec))
            monitor.ingest(db, "claude", root)
            monitor.ingest(db, "claude", root, reprocess=True)
            item = monitor.json_report(db, 7)["por_skill"][0]
            self.assertEqual(item["skill"], "verificar-antes")
            self.assertEqual(item["invocacoes"], 1)
            self.assertEqual(item["respostas_da_invocacao"], 1)
            self.assertEqual(item["tokens_respostas_da_invocacao"]["saida"], 7)

    def test_resultados_explicitos_por_skill_associam_cliente_sessao_e_janela_sem_multiplicar_invocacoes(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = self._db(tmp)
            now = datetime.now(timezone.utc)
            recent = now.isoformat()
            old = (now - timedelta(days=10)).isoformat()
            db.executemany(
                "INSERT INTO skill_events (client,session_id,event_id,skill,timestamp,status,provenance,confidence) VALUES (?,?,?,?,?,?,?,?)",
                [("claude", "shared", "inv-1", "skill-a", recent, "desconhecido", "session", "media"),
                 ("claude", "shared", "inv-2", "skill-a", recent, "desconhecido", "session", "media"),
                 ("claude", "shared", "inv-3", "skill-b", recent, "desconhecido", "session", "media"),
                 ("codex", "shared", "inv-4", "skill-a", recent, "desconhecido", "session", "media"),
                 ("claude", "old-session", "inv-5", "skill-old", old, "desconhecido", "session", "media")])
            db.executemany(
                "INSERT INTO quality_events (client,session_id,task_id,result,evidence_hash,agent,tests_passed,tests_failed,review,timestamp) VALUES (?,?,?,?,?,?,?,?,?,?)",
                [("claude", "shared", "T1", "aceito", "h1", "severino", None, None, "nao-informada", recent),
                 ("claude", "shared", "T2", "retrabalho", "h2", "severino", None, None, "nao-informada", recent),
                 ("claude", "other", "T3", "bloqueado", "h3", "severino", None, None, "nao-informada", recent),
                 ("codex", "shared", "T4", "bloqueado", "h4", "severino", None, None, "nao-informada", recent),
                 ("claude", "shared", "T5", "bloqueado", "h5", "severino", None, None, "nao-informada", old)])
            db.commit()
            rows = {(row["cliente"], row["skill"]): row for row in monitor.json_report(db, 7)["por_skill"]}
            expected = {"amostras": 2, "aceito": 1, "retrabalho": 1, "bloqueado": 0,
                        "sessoes_com_resultado": 1, "sessoes_sem_resultado": 0}
            self.assertEqual(rows[("claude", "skill-a")]["qualidade_sessoes_associadas"], expected)
            self.assertEqual(rows[("claude", "skill-b")]["qualidade_sessoes_associadas"], expected)
            self.assertEqual(rows[("codex", "skill-a")]["qualidade_sessoes_associadas"],
                             {"amostras": 1, "aceito": 0, "retrabalho": 0, "bloqueado": 1,
                              "sessoes_com_resultado": 1, "sessoes_sem_resultado": 0})
            self.assertNotIn(("claude", "skill-old"), rows)

    def test_skill_sem_sessao_com_resultado_distingue_ausencia_de_contagens_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = self._db(tmp)
            now = datetime.now(timezone.utc).isoformat()
            db.execute("INSERT INTO skill_events (client,session_id,event_id,skill,timestamp,status,provenance,confidence) VALUES ('claude','sem-resultado','i1','skill-a',?,'desconhecido','session','media')", (now,))
            db.execute("INSERT INTO skill_events (client,session_id,event_id,skill,timestamp,status,provenance,confidence) VALUES ('claude','sessao-b','i2','skill-b',?,'desconhecido','session','media')", (now,))
            db.execute("INSERT INTO quality_events (client,session_id,task_id,result,evidence_hash,review,timestamp) VALUES ('claude','','T1','aceito','h','nao-informada',?)", (now,))
            db.commit()
            rows = {row["skill"]: row["qualidade_sessoes_associadas"] for row in monitor.json_report(db, 7)["por_skill"]}
            self.assertEqual(rows["skill-a"], {"amostras": 0, "aceito": None, "retrabalho": None,
                "bloqueado": None, "sessoes_com_resultado": 0, "sessoes_sem_resultado": 1})
            self.assertEqual(rows["skill-b"]["amostras"], 0)
            self.assertEqual(rows["skill-b"]["aceito"], None)

    def test_registrar_fluxo_overhead_valida_categoria_e_duracao(self):
        with tempfile.TemporaryDirectory() as tmp:
            dbp = Path(tmp) / "u.sqlite3"
            base = ["--db", str(dbp), "--registrar-fluxo", "--cliente", "claude", "--sessao", "s1", "--tarefa", "T-1"]
            ini, fim = "2026-01-01T00:00:00Z", "2026-01-01T00:10:00Z"
            for extra in (["--fase", "overhead", "--inicio", ini, "--fim", fim],
                          ["--fase", "revisao", "--categoria", "gates", "--inicio", ini, "--fim", fim],
                          ["--fase", "implementacao", "--inicio", ini, "--fim", fim, "--duracao-segundos", "5"]):
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                    monitor.main(base + extra)
            with contextlib.redirect_stdout(io.StringIO()):
                monitor.main(base + ["--fase", "overhead", "--categoria", "coordenacao", "--inicio", ini, "--fim", fim, "--duracao-segundos", "600"])
            self.assertEqual(sqlite3.connect(dbp).execute("SELECT phase,category,duration_seconds FROM flow_events").fetchall(), [("overhead", "coordenacao", 600)])

    def test_backup_verificavel_e_restauracao(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = self._db(tmp)
            t0 = datetime.now(timezone.utc)
            self._usage(db, "r1", t0, 10, 2)
            db.commit()
            src = Path(tmp) / "usage.sqlite3"
            destino = Path(tmp) / "bk"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(monitor.main(["--db", str(src), "--backup", str(destino)]), 0)
            arquivos = [f for f in destino.iterdir() if f.suffix == ".sqlite3"]
            self.assertEqual(len(arquivos), 1)
            copia = arquivos[0]
            self.assertEqual(oct(copia.stat().st_mode & 0o777), "0o600")
            self.assertEqual(oct(Path(str(copia) + ".sha256").stat().st_mode & 0o777), "0o600")
            self.assertEqual(oct(destino.stat().st_mode & 0o777), "0o700")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(monitor.main(["--verificar-backup", str(copia)]), 0)
            # restauração: a cópia, relida como banco, tem os mesmos dados
            restaurado = Path(tmp) / "restaurado.sqlite3"
            shutil.copy(copia, restaurado)
            self.assertEqual(sqlite3.connect(restaurado).execute("SELECT event_id,input_tokens FROM usage").fetchall(), [("r1", 10)])
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(monitor.main(["--db", str(restaurado), "--somente-relatorio", "--json"]), 0)

    def test_verificar_backup_detecta_adulteracao_e_falta_de_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._db(tmp).close()
            with contextlib.redirect_stdout(io.StringIO()):
                monitor.main(["--db", str(Path(tmp) / "usage.sqlite3"), "--backup", str(Path(tmp) / "bk")])
            copia = next(f for f in (Path(tmp) / "bk").iterdir() if f.suffix == ".sqlite3")
            with open(copia, "ab") as stream:
                stream.write(b"x")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(monitor.main(["--verificar-backup", str(copia)]), 1)
                Path(str(copia) + ".sha256").unlink()
                self.assertEqual(monitor.main(["--verificar-backup", str(copia)]), 1)

    def test_verificar_backup_detecta_banco_corrompido_com_hash_valido(self):
        with tempfile.TemporaryDirectory() as tmp:
            falso = Path(tmp) / "falso.sqlite3"
            falso.write_bytes(b"isto nao e sqlite" * 100)
            Path(str(falso) + ".sha256").write_text(f"{monitor.sha256_file(falso)}  falso.sqlite3\n")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(monitor.main(["--verificar-backup", str(falso)]), 1)

    def test_backup_sem_banco_falha_e_nao_combina_com_coleta(self):
        with tempfile.TemporaryDirectory() as tmp:
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(monitor.main(["--db", str(Path(tmp) / "nao.sqlite3"), "--backup", str(Path(tmp) / "bk")]), 1)
                with self.assertRaises(SystemExit):
                    monitor.main(["--backup", str(Path(tmp) / "bk"), "--somente-relatorio"])


CAMPOS_TRACE = ("versao_esquema", "seq", "ts", "task_id", "card_id", "fluxo", "etapa", "evento", "papel", "cliente",
                "modelo", "esforco", "skills", "arquivos", "tokens_in", "tokens_out", "gate", "gate_resultado", "head")


def ts(dt):
    return dt.replace(microsecond=0).isoformat()


def trace_bytes(task, eventos):
    linhas = []
    for seq, (quando, evento, etapa) in enumerate(eventos, 1):
        ev = dict.fromkeys(CAMPOS_TRACE)
        ev.update(versao_esquema=1, seq=seq, ts=ts(quando), task_id=task, fluxo="desenvolvimento", etapa=etapa, evento=evento)
        if evento == "gate":
            ev.update(gate="ci-rapida", gate_resultado="ok")
        linhas.append(json.dumps(ev) + "\n")
    return "".join(linhas).encode()


class FasePorTraceTests(unittest.TestCase):
    """RF07 sem hook: fase do turno derivada do trace do fluxo (INC-01) pelo task_id e horário."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "repo"
        self.pasta = self.repo / ".puck" / "traces"
        self.pasta.mkdir(parents=True)
        self.db = sqlite3.connect(Path(self.tmp.name) / "usage.sqlite3")
        self.addCleanup(self.db.close)
        monitor.init_db(self.db)
        self.t0 = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=5)

    def h(self, horas):
        return self.t0 + timedelta(hours=horas)

    def escrever(self, task, eventos, nome=None):
        (self.pasta / (nome or f"{task}.jsonl")).write_bytes(trace_bytes(task, eventos))

    def fluxo_completo(self, task="T-9"):
        self.escrever(task, [(self.h(0), "iniciar", "refinar"), (self.h(0.5), "gate", "refinar"),
                             (self.h(1), "avancar", "refinar"), (self.h(2), "avancar", "testes"),
                             (self.h(3), "avancar", "implementar"), (self.h(4), "concluir", "integrar")])

    def usage(self, event_id, quando, task="T-9", session="s1", inp=10, out=2):
        self.db.execute("INSERT INTO usage (client,event_id,timestamp,session_id,role,model,input_tokens,output_tokens,task_id) VALUES ('claude',?,?,?,?,?,?,?,?)",
                        (event_id, quando.isoformat(), session, "severino", "m", inp, out, task))
        self.db.commit()

    def test_janelas_por_etapa_sem_integrar(self):
        self.fluxo_completo()
        self.assertEqual(monitor.ingest_traces(self.db, self.repo), (3, 0))
        linhas = self.db.execute("SELECT etapa,phase,start_at,end_at FROM trace_windows ORDER BY start_at").fetchall()
        self.assertEqual(linhas, [("refinar", "refinamento", ts(self.h(0)), ts(self.h(1))),
                                  ("testes", "implementacao", ts(self.h(1)), ts(self.h(2))),
                                  ("implementar", "implementacao", ts(self.h(2)), ts(self.h(3)))])

    def test_reingestao_idempotente(self):
        self.fluxo_completo()
        monitor.ingest_traces(self.db, self.repo)
        self.assertEqual(monitor.ingest_traces(self.db, self.repo), (0, 0))

    def test_tarefa_sem_iniciar_nao_inventa_inicio(self):
        self.escrever("T-8", [(self.h(1), "avancar", "refinar"), (self.h(2), "avancar", "testes")])
        monitor.ingest_traces(self.db, self.repo)
        self.assertEqual(self.db.execute("SELECT etapa FROM trace_windows").fetchall(), [("testes",)])

    def test_atribui_so_mesma_tarefa_e_explicita_prevalece(self):
        self.fluxo_completo()
        monitor.ingest_traces(self.db, self.repo)
        self.usage("dentro", self.h(2.5), inp=100, out=5)
        self.usage("outra-tarefa", self.h(2.5), task="T-7")
        self.usage("sem-tarefa", self.h(2.5), task=None)
        self.usage("depois", self.h(4.5))
        self.usage("explicita", self.h(0.2))
        self.db.execute("INSERT INTO flow_events (client,session_id,task_id,phase,start_at,end_at,evidence_hash,created_at) VALUES ('claude','s1','T-9','revisao',?,?,'e',?)",
                        (self.h(0.1).isoformat(), self.h(0.3).isoformat(), datetime.now(timezone.utc).isoformat()))
        self.db.commit()
        rel = monitor.json_report(self.db, 7)
        fase = rel["fase_conhecida"]
        self.assertEqual((fase["respostas"], fase["com_fase_explicita"], fase["com_fase_trace"], fase["com_fase_conhecida"]), (5, 1, 1, 2))
        por_fase = {item["fase"]: item for item in rel["fase_por_trace"]["por_fase"]}
        self.assertEqual(por_fase["implementacao"], {"fase": "implementacao", "respostas": 1, "tokens": 105,
                                                    "por_atividade": {"n/d": {"respostas": 1, "tokens": 105}}})
        self.assertEqual(por_fase["refinamento"]["respostas"], 0)
        self.assertEqual(rel["fase_por_trace"]["janelas"], 3)

    def test_fronteira_vale_a_etapa_que_comeca(self):
        self.fluxo_completo()
        monitor.ingest_traces(self.db, self.repo)
        self.usage("borda", self.h(1))
        por_fase = {item["fase"]: item["respostas"] for item in monitor.json_report(self.db, 7)["fase_por_trace"]["por_fase"]}
        self.assertEqual((por_fase["refinamento"], por_fase["implementacao"]), (0, 1))

    def test_arquivos_invalidos_sao_ignorados_inteiros(self):
        self.fluxo_completo()
        (self.pasta / "T-1.jsonl").write_bytes(b"{nao json}\n")
        self.escrever("T-2", [(self.h(0), "iniciar", "refinar"), (self.h(1), "avancar", "refinar")], nome="T-3.jsonl")
        (self.pasta / "fora do padrao.jsonl").write_bytes(b"")
        alvo = Path(self.tmp.name) / "alvo.jsonl"
        alvo.write_bytes(trace_bytes("T-4", [(self.h(0), "iniciar", "refinar"), (self.h(1), "avancar", "refinar")]))
        (self.pasta / "T-4.jsonl").symlink_to(alvo)
        self.assertEqual(monitor.ingest_traces(self.db, self.repo), (3, 4))
        self.assertEqual({r[0] for r in self.db.execute("SELECT task_id FROM trace_windows")}, {"T-9"})

    def test_pasta_traces_por_symlink_e_recusada(self):
        real = Path(self.tmp.name) / "real"
        real.mkdir()
        shutil.rmtree(self.pasta)
        self.pasta.symlink_to(real)
        self.assertEqual(monitor.ingest_traces(self.db, self.repo), (0, 1))

    def test_puck_por_symlink_e_recusado(self):
        real = Path(self.tmp.name) / "puck-real"
        shutil.move(str(self.repo / ".puck"), real)
        (self.repo / ".puck").symlink_to(real)
        self.fluxo_completo()
        self.assertEqual(monitor.ingest_traces(self.db, self.repo), (0, 1))

    def test_decidir_e_abandono_nao_fecham_janela(self):
        self.escrever("T-6", [(self.h(0), "iniciar", "refinar"), (self.h(1), "avancar", "refinar"),
                              (self.h(2), "decidir", "testes")])
        monitor.ingest_traces(self.db, self.repo)
        self.assertEqual(self.db.execute("SELECT etapa FROM trace_windows").fetchall(), [("refinar",)])

    def test_concluir_em_etapa_mapeada_fecha_janela(self):
        self.escrever("T-5", [(self.h(0), "iniciar", "desenhar"), (self.h(1), "avancar", "desenhar"),
                              (self.h(2), "concluir", "aceitar")])
        monitor.ingest_traces(self.db, self.repo)
        self.assertEqual(self.db.execute("SELECT etapa,phase FROM trace_windows ORDER BY start_at").fetchall(),
                         [("desenhar", "planejamento"), ("aceitar", "revisao")])

    def test_janela_explicita_de_entrega_cai_para_o_trace(self):
        self.fluxo_completo()
        monitor.ingest_traces(self.db, self.repo)
        self.db.execute("INSERT INTO flow_events (client,session_id,task_id,phase,start_at,end_at,evidence_hash,created_at) VALUES ('claude','s1','T-9','entrega',?,?,'e',?)",
                        (self.h(0).isoformat(), self.h(4).isoformat(), datetime.now(timezone.utc).isoformat()))
        self.usage("x", self.h(2.5))
        fase = monitor.json_report(self.db, 7)["fase_conhecida"]
        self.assertEqual((fase["com_fase_explicita"], fase["com_fase_trace"]), (0, 1))

    def test_janela_fora_do_periodo_nao_conta(self):
        self.t0 = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(days=10)
        self.fluxo_completo()
        monitor.ingest_traces(self.db, self.repo)
        self.assertEqual(monitor.json_report(self.db, 7)["fase_por_trace"]["janelas"], 0)

    def test_entrada_diretorio_recusada_sem_vazar_descritor(self):
        self.fluxo_completo()
        (self.pasta / "T-3.jsonl").mkdir()
        antes = len(os.listdir("/proc/self/fd"))
        self.assertEqual(monitor.ingest_traces(self.db, self.repo), (3, 1))
        self.assertEqual(len(os.listdir("/proc/self/fd")), antes)

    def test_hardlink_e_arquivo_grande_recusados(self):
        self.fluxo_completo()
        alvo = self.pasta / "T-9.jsonl"
        os.link(alvo, Path(self.tmp.name) / "vinculo")
        modulo = monitor.load_trace_module()
        (self.pasta / "T-2.jsonl").write_bytes(b"x" * (modulo.LIMITE_ARQUIVO + 1))
        self.assertEqual(monitor.ingest_traces(self.db, self.repo, modulo), (0, 2))

    def test_limite_de_arquivos_le_os_menores_nomes(self):
        for task in ("T-3", "T-1", "T-2"):
            self.escrever(task, [(self.h(0), "iniciar", "refinar"), (self.h(1), "avancar", "refinar")])
        with unittest.mock.patch.object(monitor, "LIMITE_ARQUIVOS_TRACE", 2):
            self.assertEqual(monitor.ingest_traces(self.db, self.repo), (2, 1))
        self.assertEqual({r[0] for r in self.db.execute("SELECT task_id FROM trace_windows")}, {"T-1", "T-2"})

    def test_turno_com_offset_ou_sem_fuso(self):
        self.fluxo_completo()
        monitor.ingest_traces(self.db, self.repo)
        quando = self.h(2.5)
        formatos = {"offset": quando.astimezone(timezone(timedelta(hours=-3))).isoformat(),
                    "naive": quando.replace(tzinfo=None).isoformat()}
        for nome, valor in formatos.items():
            self.db.execute("INSERT INTO usage (client,event_id,timestamp,session_id,role,model,input_tokens,output_tokens,task_id) VALUES ('claude',?,?,'s1','severino','m',1,1,'T-9')",
                            (nome, valor))
        self.db.commit()
        self.assertEqual(monitor.json_report(self.db, 7)["fase_conhecida"]["com_fase_trace"], 2)

    def test_turno_com_horario_em_z(self):
        self.fluxo_completo()
        monitor.ingest_traces(self.db, self.repo)
        self.db.execute("INSERT INTO usage (client,event_id,timestamp,session_id,role,model,input_tokens,output_tokens,task_id) VALUES ('claude','z',?,'s1','severino','m',1,1,'T-9')",
                        (self.h(2.5).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),))
        self.db.commit()
        self.assertEqual(monitor.json_report(self.db, 7)["fase_conhecida"]["com_fase_trace"], 1)

    def test_banco_antigo_sem_tabela_e_relatorio_vazio(self):
        self.db.execute("DROP TABLE trace_windows")
        self.usage("x", self.h(2.5))
        rel = monitor.json_report(self.db, 7)
        self.assertEqual((rel["fase_conhecida"]["com_fase_trace"], rel["fase_por_trace"]["janelas"]), (0, 0))
        vazio = monitor.empty_json_report(7, False)
        self.assertEqual(vazio["fase_por_trace"]["janelas"], 0)
        self.assertEqual(vazio["fase_conhecida"]["com_fase_trace"], 0)

    def test_repo_sem_traces_nao_e_erro(self):
        self.assertEqual(monitor.ingest_traces(self.db, Path(self.tmp.name) / "vazio"), (0, 0))

    def test_traces_repo_so_na_coleta(self):
        for extra in (["--somente-relatorio"], ["--registrar-fluxo"], ["--registrar-resultado"]):
            with self.subTest(extra=extra), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                monitor.main(["--traces-repo", str(self.repo), *extra])

    def test_coleta_pela_cli_grava_janelas(self):
        self.fluxo_completo()
        vazio = Path(self.tmp.name) / "logs"
        vazio.mkdir()
        db = Path(self.tmp.name) / "cli.sqlite3"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            monitor.main(["--db", str(db), "--codex-dir", str(vazio), "--claude-dir", str(vazio), "--traces-repo", str(self.repo)])
        self.assertIn("traces: 3 janelas novas, 0 arquivos ignorados", err.getvalue())
        with contextlib.closing(sqlite3.connect(db)) as con:
            self.assertEqual(con.execute("SELECT count(*) FROM trace_windows").fetchone()[0], 3)


if __name__ == "__main__":
    unittest.main()
