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
from datetime import datetime, timezone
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
                line({"type": "token_usage_record", "payload": {"thread_id": "11111111-1111-4111-8111-111111111111", "turn_id": "parent-turn", "id": "parent-response", "usage": {"input_tokens": 900}}}),
                line({"type": "session_meta", "payload": {"id": child_id}}),
                line({"type": "turn_context", "payload": {"turn_id": "child-turn", "model": "gpt-test", "effort": "medium", "agent_role": "worker"}}),
                line({"type": "token_usage_record", "timestamp": now, "payload": {"thread_id": child_id, "turn_id": "child-turn", "id": "response-1", "usage": {"input_tokens": 120, "cached_input_tokens": 30, "cache_write_input_tokens": 9, "output_tokens": 40, "reasoning_output_tokens": 10}}}),
            ]))
            self.assertEqual(monitor.ingest(db, "codex", root), (1, 0))
            self.assertEqual(monitor.ingest(db, "codex", root), (0, 0))
            self.assertEqual(db.execute("SELECT COUNT(*), SUM(input_tokens), SUM(cache_read_tokens), SUM(cache_write_tokens), model, effort, role FROM usage").fetchone(), (1, 120, 30, 9, "gpt-test", "medium", "worker"))
            db.close()

    def test_sync_scripts_collect_on_feature_branch_without_export_or_push(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = tmp / "repo"
            (repo / "scripts").mkdir(parents=True)
            (repo / "agents/scripts").mkdir(parents=True)
            (repo / "agents/hooks").mkdir(parents=True)
            marker = tmp / "collected"
            (repo / "agents/scripts/monitor-tokens.py").write_text(
                "from pathlib import Path\nPath(" + repr(str(marker)) + ").write_text('ok')\n")
            export_marker = tmp / "exported"
            (repo / "scripts/exportar.sh").write_text("#!/bin/sh\ntouch " + str(export_marker) + "\n")
            (repo / "scripts/exportar.sh").chmod(0o755)
            shutil.copy(Path(__file__).parents[3] / "scripts/sincronizar-diario.sh", repo / "scripts/sincronizar-diario.sh")
            shutil.copy(Path(__file__).parents[2] / "hooks/sincronizar-config.sh", repo / "agents/hooks/sincronizar-config.sh")
            fakebin = tmp / "bin"
            fakebin.mkdir()
            git_calls = tmp / "git-calls"
            fake_git = fakebin / "git"
            fake_git.write_text("#!/bin/sh\necho \"$*\" >> \"$GIT_CALLS\"\nif [ \"$1\" = branch ]; then echo feature/test; fi\n")
            fake_git.chmod(0o755)
            home = tmp / "home"
            (home / ".agents").mkdir(parents=True)
            (home / ".agents/.config-ia-repo").write_text(str(repo))
            env = os.environ.copy()
            env.update(HOME=str(home), PATH=str(fakebin) + os.pathsep + env["PATH"], GIT_CALLS=str(git_calls), XDG_STATE_HOME=str(home / ".local/state"))
            subprocess.run(["bash", str(repo / "scripts/sincronizar-diario.sh")], env=env, check=True, timeout=10)
            self.assertTrue(marker.exists())
            self.assertFalse(export_marker.exists())
            self.assertNotIn("push", git_calls.read_text())
            marker.unlink()
            subprocess.run(["bash", str(repo / "agents/hooks/sincronizar-config.sh")], input="{}", text=True, env=env, check=True, timeout=10)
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

    def test_database_and_report_do_not_contain_conversation_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "claude"
            root.mkdir()
            db_path = Path(tmp) / "usage.sqlite3"
            db = sqlite3.connect(db_path)
            monitor.init_db(db)
            now = datetime.now(timezone.utc).isoformat()
            record = {"type": "assistant", "timestamp": now, "prompt": "PRIVATE_PROMPT", "message": {"id": "m", "model": "model-x", "content": "PRIVATE_OUTPUT", "usage": {"input_tokens": 4, "output_tokens": 2}}}
            (root / "session.jsonl").write_bytes(line(record))
            monitor.ingest(db, "claude", root)
            report = monitor.summarize(db, 7)
            stored = repr(db.execute("SELECT * FROM usage").fetchall())
            self.assertNotIn("PRIVATE_PROMPT", report + stored)
            self.assertNotIn("PRIVATE_OUTPUT", report + stored)
            db.close()


if __name__ == "__main__":
    unittest.main()
