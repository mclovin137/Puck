"""v1.14.0 fatia 3: `sem_escrita` separado em análise (leitura) e conversa, só por nome de ferramenta."""

import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_monitor_tokens as base  # noqa: E402

monitor = base.monitor
TID = "44444444-4444-4444-8444-444444444444"


def bash(command, tid):
    return {"type": "tool_use", "id": tid, "name": "Bash", "input": {"command": command}}


def leitura(name, tid):
    return {"type": "tool_use", "id": tid, "name": name, "input": {"pattern": "PRIVATE_PATTERN"}}


class Separacao(unittest.TestCase):
    def ingerir_claude(self, mensagens):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "claude"
        root.mkdir()
        (root / "s.jsonl").write_bytes(b"".join(base.claude_msg(i, blocos) for i, blocos in mensagens))
        db = sqlite3.connect(Path(tmp.name) / "u.sqlite3")
        self.addCleanup(db.close)
        monitor.init_db(db)
        monitor.ingest(db, "claude", root)
        monitor.ingest(db, "claude", root, reprocess=True)  # idempotente
        return db

    def test_ferramentas_de_leitura_contam_como_analise(self):
        db = self.ingerir_claude([
            ("m-read", [leitura("Read", "t1")]), ("m-grep", [leitura("Grep", "t2"), leitura("Glob", "t3")]),
            ("m-rg", [bash("rg -n PRIVATE_PATTERN src", "t4")]), ("m-git", [bash("git diff --stat origin/dev..HEAD", "t5")]),
            ("m-gh", [bash("gh pr view 12 --json state", "t6")]), ("m-sed", [bash("sed -n 1,20p a.py", "t7")]),
            ("m-text", [{"type": "text", "text": "PRIVATE_OUTPUT"}]), ("m-echo", [bash("echo oi", "t8")]),
        ])
        got = dict(db.execute("SELECT event_id, reads FROM usage").fetchall())
        self.assertEqual(got, {"m-read": 1, "m-grep": 2, "m-rg": 1, "m-git": 1, "m-gh": 1, "m-sed": 1,
                               "m-text": 0, "m-echo": 0})
        self.assertEqual({a for (a,) in db.execute("SELECT DISTINCT activity FROM usage")}, {"sem_escrita"})
        dump = repr(db.execute("SELECT * FROM usage").fetchall())
        self.assertNotIn("PRIVATE", dump)

    def test_sed_in_place_e_escrita_nao_contam_como_leitura(self):
        db = self.ingerir_claude([("m-sedi", [bash("sed -i s/a/b/ a.py", "t1")]),
                                  ("m-write", [base.tool("Write", "src/a.py", "t2")])])
        got = {e: (a, r) for e, a, r in db.execute("SELECT event_id, activity, reads FROM usage")}
        self.assertEqual(got, {"m-sedi": ("codigo", 0), "m-write": ("codigo", 0)})

    def test_relatorio_separa_analise_e_conversa(self):
        db = self.ingerir_claude([("m-read", [leitura("Read", "t1")]), ("m-read2", [leitura("Grep", "t2")]),
                                  ("m-text", [{"type": "text", "text": "x"}])])
        report = monitor.json_report(db, 7)
        rows = {a["categoria"]: a for a in report["por_atividade"]["por_cliente"][0]["atividades"]}
        sub = rows["sem_escrita"]["subcategorias"]
        self.assertEqual((sub["analise"]["respostas"], sub["conversa"]["respostas"]), (2, 1))
        self.assertEqual(sub["analise"]["tokens"]["saida"], 100)
        self.assertNotIn("n/d", sub)
        self.assertNotIn("subcategorias", rows.get("codigo", {}))
        self.assertIn("análise", monitor.summarize(db, 7))

    def test_codex_leitura_por_shell(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "codex"
            root.mkdir()
            now = datetime.now(timezone.utc).isoformat()
            usage = lambda rid: base.line({"type": "token_usage_record", "timestamp": now, "payload": {
                "thread_id": TID, "turn_id": "t", "id": rid, "usage": {"input_tokens": 100, "output_tokens": 20}}})
            cmd = lambda cid, c: base.line({"type": "response_item", "payload": {
                "type": "function_call", "name": "exec_command", "call_id": cid, "arguments": json.dumps({"cmd": c})}})
            (root / f"rollout-{TID}.jsonl").write_bytes(b"".join([
                base.line({"type": "session_meta", "payload": {"id": TID}}),
                base.line({"type": "turn_context", "payload": {"turn_id": "t", "model": "gpt-test"}}),
                cmd("c1", "cat src/a.py"), usage("r-read"), usage("r-talk")]))
            db = sqlite3.connect(Path(tmp) / "u.sqlite3")
            monitor.init_db(db)
            monitor.ingest(db, "codex", root)
            got = {k.split(":", 1)[1]: r for k, r in db.execute("SELECT event_id, reads FROM usage")}
            self.assertEqual(got, {"r-read": 1, "r-talk": 0})
            db.close()

    def test_shell_multiline_e_flags_com_argumento(self):
        self.assertTrue(monitor.shell_is_read("set -e\n# comentario\ngit -C /tmp/repo diff --stat"))
        self.assertTrue(monitor.shell_is_read("gh -R dono/repo pr view 10 --json state"))
        self.assertFalse(monitor.shell_is_read("echo ok\npython3 - <<EOF\nrg fake\nEOF"))

    def test_banco_antigo_sem_coluna_fica_nd(self):
        rows = [{"activity": "sem_escrita", "input_tokens": 1, "output_tokens": 2, "reads": None}]
        sub = monitor.activity_rows(rows)[0]["subcategorias"]
        self.assertEqual(list(sub), ["n/d"])


if __name__ == "__main__":
    unittest.main()
