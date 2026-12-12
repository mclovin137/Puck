"""v1.14.0 fatia 4 (rascunho, não verificado com Gemini real): coleta das sessões do Gemini CLI.

Formato conforme `chatRecordingTypes.ts` do gemini-cli: mensagens `type: gemini` com `tokens`
{input, output, cached, thoughts, tool, total}, `model` e `toolCalls`; arquivos em
`~/.gemini/tmp/<projeto>/chats/session-*.jsonl` (legado `.json` com `messages`).
"""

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
AGORA = datetime.now(timezone.utc).isoformat()


def msg(ident, tokens=None, tipo="gemini", tool_calls=None, model="gemini-2.5-pro"):
    item = {"id": ident, "timestamp": AGORA, "type": tipo, "content": "PRIVATE_CONTENT"}
    if tipo == "gemini":
        item.update(model=model, tokens=tokens, toolCalls=tool_calls or [])
    return item


def escrita(caminho):
    return {"id": "c1", "name": "write_file", "args": {"file_path": f"/home/PRIVATE_USER/{caminho}", "content": "PRIVATE"}}


class ColetaGemini(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp.name) / "gemini"
        self.chats = self.raiz / "PRIVATEHASH" / "chats"
        self.chats.mkdir(parents=True)
        self.db = sqlite3.connect(Path(self._tmp.name) / "u.sqlite3")
        monitor.init_db(self.db)

    def tearDown(self):
        self.db.close()
        self._tmp.cleanup()

    def jsonl(self, nome, linhas):
        caminho = self.chats / nome
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text("".join(json.dumps(l) + "\n" for l in linhas), encoding="utf-8")

    def linhas(self):
        return {e.split(":", 1)[1]: r for e, *r in self.db.execute(
            "SELECT event_id,model,input_tokens,cache_read_tokens,output_tokens,reasoning_tokens,activity FROM usage "
            "WHERE client='gemini'")}

    def test_mensagens_com_tokens_viram_eventos(self):
        self.jsonl("session-2026-12-12T10-00-abcd1234.jsonl", [
            {"sessionId": "abcd1234-0000-4000-8000-000000000000", "projectHash": "PRIVATEHASH"},
            msg("u1", tipo="user"),
            msg("g1", {"input": 1000, "output": 50, "cached": 800, "thoughts": 20, "tool": 0, "total": 1070}),
            msg("g2", {"input": 1200, "output": 70, "cached": 900, "total": 1270}, tool_calls=[escrita("src/a.py")]),
        ])
        contagem, erros = monitor.ingest_gemini(self.db, self.raiz)
        self.assertEqual((contagem, erros), (2, 0))
        got = self.linhas()
        self.assertEqual(got["g1"], ["gemini-2.5-pro", 1000, 800, 50, 20, "sem_escrita"])
        self.assertEqual(got["g2"], ["gemini-2.5-pro", 1200, 900, 70, None, "codigo"])  # ausente ≠ zero

    def test_idempotente_e_sem_conteudo_guardado(self):
        self.jsonl("session-a.jsonl", [{"sessionId": "s-1"},
                                       msg("g1", {"input": 10, "output": 1, "cached": 0, "total": 11})])
        monitor.ingest_gemini(self.db, self.raiz)
        monitor.ingest_gemini(self.db, self.raiz)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM usage WHERE client='gemini'").fetchone(), (1,))
        dump = repr(self.db.execute("SELECT * FROM usage").fetchall())
        for segredo in ("PRIVATE", "src/a.py"):
            self.assertNotIn(segredo, dump)

    def test_tokens_ausentes_ou_invalidos(self):
        self.jsonl("session-b.jsonl", [{"sessionId": "s-2"}, msg("g1", None), msg("g2", {"input": "muitos"}),
                                       "não é objeto"])
        (self.chats / "session-c.jsonl").write_text("{quebrado\n", encoding="utf-8")
        contagem, erros = monitor.ingest_gemini(self.db, self.raiz)
        self.assertEqual(contagem, 1)
        self.assertGreaterEqual(erros, 1)
        self.assertEqual(self.linhas()["g2"][1:5], [None, None, None, None])

    def test_formato_legado_json_e_subagente(self):
        (self.chats / "session-legado.json").write_text(json.dumps({
            "sessionId": "s-3", "messages": [msg("g1", {"input": 5, "output": 1, "cached": 0, "total": 6})]}),
            encoding="utf-8")
        self.jsonl("s-3/sub-1.jsonl", [{"sessionId": "sub-1"}, msg("g9", {"input": 7, "output": 2, "cached": 0, "total": 9})])
        monitor.ingest_gemini(self.db, self.raiz)
        pais = dict(self.db.execute("SELECT event_id,parent_id FROM usage WHERE client='gemini'").fetchall())
        self.assertEqual(pais, {"s-3:g1": None, "sub-1:g9": "s-3"})

    def test_relatorio_inclui_gemini(self):
        self.jsonl("session-d.jsonl", [{"sessionId": "s-4"}, msg("g1", {"input": 10, "output": 2, "cached": 0, "total": 12})])
        monitor.ingest_gemini(self.db, self.raiz)
        report = monitor.json_report(self.db, 7)
        self.assertIn("gemini", {r["cliente"] for r in report["por_atividade"]["por_cliente"]})


class AuditoriaSemanalAceitaGemini(unittest.TestCase):
    def test_rotina_semanal_nao_recusa_linhas_do_gemini(self):
        import importlib.util
        raiz = Path(__file__).resolve().parents[3]
        spec = importlib.util.spec_from_file_location("auditar_gemini", raiz / "agents/scripts/auditar-tokens-semanal.py")
        auditar = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(auditar)
        self.assertIn("gemini", auditar.CLIENTS)
        saida = auditar.safe_activity({"por_cliente": [{"cliente": "gemini", "resumo": {}, "atividades": []}],
                                       "por_agente": []})
        self.assertEqual(saida["por_cliente"][0]["cliente"], "gemini")


if __name__ == "__main__":
    unittest.main()
