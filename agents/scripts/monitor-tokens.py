#!/usr/bin/env python3
"""Coletor local de metadados de uso, sem conteúdo de conversa ou rede."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable


FIELDS = ("input_tokens", "cache_read_tokens", "cache_write_tokens", "output_tokens", "reasoning_tokens")


def number(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def iso_timestamp(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc).isoformat()
    except ValueError:
        return None


def init_db(db: sqlite3.Connection) -> None:
    db.execute("""CREATE TABLE IF NOT EXISTS usage (
      client TEXT NOT NULL, event_id TEXT NOT NULL, timestamp TEXT, session_id TEXT,
      parent_id TEXT, role TEXT, model TEXT, effort TEXT,
      input_tokens INTEGER, cache_read_tokens INTEGER, cache_write_tokens INTEGER,
      output_tokens INTEGER, reasoning_tokens INTEGER,
      PRIMARY KEY(client, event_id))""")
    db.execute("CREATE TABLE IF NOT EXISTS cursors (file_key TEXT PRIMARY KEY, offset INTEGER NOT NULL, prefix_sig TEXT)")
    cursor_columns = {row[1] for row in db.execute("PRAGMA table_info(cursors)")}
    if "prefix_sig" not in cursor_columns:
        db.execute("ALTER TABLE cursors ADD COLUMN prefix_sig TEXT")
    db.execute("CREATE TABLE IF NOT EXISTS file_meta (file_key TEXT PRIMARY KEY, thread_id TEXT)")
    db.execute("""CREATE TABLE IF NOT EXISTS turn_meta (
      file_key TEXT NOT NULL, turn_id TEXT NOT NULL, model TEXT, effort TEXT, role TEXT, parent_agent TEXT,
      PRIMARY KEY(file_key,turn_id))""")


def event(client: str, record: dict[str, Any], codex_thread: str | None = None,
          turn_context: dict[str, dict[str, Any]] | None = None) -> dict[str, Any] | None:
    if client == "codex":
        if record.get("type") != "token_usage_record" or not isinstance(record.get("payload"), dict):
            return None
        payload = record["payload"]
        thread = payload.get("thread_id")
        usage = payload.get("usage")
        if not codex_thread or thread != codex_thread or not isinstance(usage, dict):
            return None
        total_in = number(usage.get("input_tokens"))
        # Codex cache-read is included in input_tokens. Keep it as a breakdown.
        vals = dict(input_tokens=total_in,
                    cache_read_tokens=number(usage.get("cached_input_tokens")),
                    cache_write_tokens=number(usage.get("cache_write_input_tokens")),
                    output_tokens=number(usage.get("output_tokens")),
                    reasoning_tokens=number(usage.get("reasoning_output_tokens")))
        ident = payload.get("response_id") or payload.get("id") or payload.get("request_id")
        if not isinstance(ident, str):
            # Old records may have no response identifier; stable usage-record identity only.
            ident = str(record.get("id") or "")
        if not ident:
            return None
        turn_id = payload.get("turn_id")
        ctx = (turn_context or {}).get(turn_id, {}) if isinstance(turn_id, str) else {}
        return dict(client=client, event_id=thread + ":" + ident, timestamp=iso_timestamp(record.get("timestamp") or payload.get("timestamp")),
                    session_id=thread, parent_id=ctx.get("parent_agent") if isinstance(ctx.get("parent_agent"), str) else None,
                    role=ctx.get("agent_role") if isinstance(ctx.get("agent_role"), str) else (ctx.get("role") if isinstance(ctx.get("role"), str) else None),
                    model=ctx.get("model") if isinstance(ctx.get("model"), str) else None,
                    effort=ctx.get("effort") if isinstance(ctx.get("effort"), str) else None, **vals)

    # Claude emits assistant records repeatedly while streaming; use message.id and
    # retain component-wise maxima so partial snapshots cannot inflate totals.
    if record.get("type") != "assistant" or not isinstance(record.get("message"), dict):
        return None
    msg = record["message"]
    usage = msg.get("usage")
    ident = msg.get("id")
    if not isinstance(usage, dict) or not isinstance(ident, str):
        return None
    fresh = number(usage.get("input_tokens"))
    cache_create = number(usage.get("cache_creation_input_tokens"))
    cache_read = number(usage.get("cache_read_input_tokens"))
    input_total = sum(n or 0 for n in (fresh, cache_create, cache_read)) if any(n is not None for n in (fresh, cache_create, cache_read)) else None
    return dict(client="claude", event_id=ident, timestamp=iso_timestamp(record.get("timestamp")),
                session_id=record.get("sessionId") if isinstance(record.get("sessionId"), str) else None,
                parent_id=None,
                role=next((record.get(k) for k in ("attributionAgent", "agentRole") if isinstance(record.get(k), str)), None),
                model=msg.get("model") if isinstance(msg.get("model"), str) else None,
                effort=record.get("effort") if isinstance(record.get("effort"), str) else None,
                input_tokens=input_total, cache_read_tokens=cache_read, cache_write_tokens=cache_create,
                output_tokens=number(usage.get("output_tokens")), reasoning_tokens=None)


def put(db: sqlite3.Connection, row: dict[str, Any]) -> None:
    cols = ("client", "event_id", "timestamp", "session_id", "parent_id", "role", "model", "effort", *FIELDS)
    old = db.execute("SELECT " + ",".join(cols[2:]) + " FROM usage WHERE client=? AND event_id=?", (row["client"], row["event_id"])).fetchone()
    if old and row["client"] == "claude":
        # Prefer latest available metadata; counters are cumulative snapshots.
        row = row.copy()
        for i, field in enumerate(cols[2:]):
            if field.endswith("_tokens"):
                row[field] = max(n for n in (old[i], row.get(field)) if n is not None) if old[i] is not None or row.get(field) is not None else None
            elif row.get(field) is None:
                row[field] = old[i]
    placeholders = ",".join("?" for _ in cols)
    db.execute(f"INSERT INTO usage ({','.join(cols)}) VALUES ({placeholders}) ON CONFLICT(client,event_id) DO UPDATE SET " + ",".join(f"{c}=excluded.{c}" for c in cols[2:]), tuple(row.get(c) for c in cols))


def files_under(root: Path) -> Iterable[Path]:
    if root.is_file():
        yield root
    elif root.exists():
        yield from root.rglob("*.jsonl")


def ingest(db: sqlite3.Connection, client: str, root: Path, days: int | None = None) -> tuple[int, int]:
    rows = errors = 0
    for path in files_under(root):
        try:
            key = hashlib.sha256(str(path.resolve()).encode()).hexdigest()
            db.execute("BEGIN IMMEDIATE")
            offset_row = db.execute("SELECT offset, prefix_sig FROM cursors WHERE file_key=?", (key,)).fetchone()
            if not offset_row and days is not None and datetime.fromtimestamp(path.stat().st_mtime, timezone.utc) < datetime.now(timezone.utc) - timedelta(days=days):
                db.rollback()
                continue
            offset = offset_row[0] if offset_row else 0
            with path.open("rb") as prefix_stream:
                prefix_sig = hashlib.sha256(prefix_stream.read(4096)).hexdigest()
            if offset_row and offset_row[1] and offset_row[1] != prefix_sig:
                offset = 0
                file_thread = None
            meta_row = db.execute("SELECT thread_id FROM file_meta WHERE file_key=?", (key,)).fetchone()
            file_thread = meta_row[0] if meta_row else None
            contexts = {row[0]: {"model": row[1], "effort": row[2], "agent_role": row[3], "parent_agent": row[4]}
                        for row in db.execute("SELECT turn_id,model,effort,role,parent_agent FROM turn_meta WHERE file_key=?", (key,))}
            session_uuid_match = re.search(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", path.name)
            session_uuid = session_uuid_match.group(0) if session_uuid_match else None
            if path.stat().st_size < offset:
                offset, file_thread = 0, None
            if offset == 0:
                file_thread = None
                contexts.clear()
                db.execute("DELETE FROM turn_meta WHERE file_key=?", (key,))
            with path.open("rb") as stream:
                stream.seek(offset)
                end = offset
                for raw in stream:
                    start = end
                    try:
                        record = json.loads(raw)
                        if not isinstance(record, dict):
                            end += len(raw)
                            continue
                        payload = record.get("payload") if isinstance(record.get("payload"), dict) else {}
                        if client == "codex":
                            # Session metadata inherited from a fork is not authoritative;
                            # accept only the UUID carried by this history file's name.
                            if record.get("type") == "session_meta" and payload.get("id") == session_uuid:
                                file_thread = session_uuid
                            if record.get("type") == "turn_context":
                                tid = payload.get("turn_id")
                                if isinstance(tid, str):
                                    contexts[tid] = {"model": payload.get("model") if isinstance(payload.get("model"), str) else None,
                                                     "effort": payload.get("effort") if isinstance(payload.get("effort"), str) else None,
                                                     "agent_role": payload.get("agent_role") if isinstance(payload.get("agent_role"), str) else None,
                                                     "parent_agent": payload.get("parent_agent") if isinstance(payload.get("parent_agent"), str) else None}
                                    db.execute("INSERT INTO turn_meta VALUES (?,?,?,?,?,?) ON CONFLICT(file_key,turn_id) DO UPDATE SET model=excluded.model,effort=excluded.effort,role=excluded.role,parent_agent=excluded.parent_agent", (key, tid, contexts[tid]["model"], contexts[tid]["effort"], contexts[tid]["agent_role"], contexts[tid]["parent_agent"]))
                        row = event(client, record, file_thread, contexts) if client != "codex" or file_thread else None
                        if row:
                            put(db, row)
                            rows += 1
                        end += len(raw)
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        if not raw.endswith(b"\n"):
                            end = start  # preserve an incomplete final line for the next run
                            break
                        errors += 1
                        end += len(raw)
                db.execute("INSERT INTO cursors (file_key,offset,prefix_sig) VALUES (?,?,?) ON CONFLICT(file_key) DO UPDATE SET offset=excluded.offset,prefix_sig=excluded.prefix_sig", (key, end, prefix_sig))
                db.execute("INSERT INTO file_meta VALUES (?,?) ON CONFLICT(file_key) DO UPDATE SET thread_id=excluded.thread_id", (key, file_thread))
            db.commit()
        except (OSError, sqlite3.Error):
            db.rollback()
            errors += 1
    return rows, errors


def summarize(db: sqlite3.Connection, days: int) -> str:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    groups = db.execute("""SELECT client, COALESCE(model,'desconhecido'), COALESCE(effort,'desconhecido'),
      COALESCE(role,'desconhecido'), COUNT(*), SUM(input_tokens), SUM(cache_read_tokens),
      SUM(cache_write_tokens), SUM(output_tokens), SUM(reasoning_tokens)
      FROM usage WHERE timestamp IS NOT NULL AND timestamp>=? GROUP BY 1,2,3,4 ORDER BY 1,2,3,4""", (cutoff,)).fetchall()
    lines = [f"Uso observado nos últimos {days} dias (metadados disponíveis; sem estimativa de custo)."]
    lines.append("Na primeira coleta, arquivos com mtime anterior à janela são ignorados; uso recente em arquivo antigo pode não aparecer.")
    if not groups:
        lines.append("Nenhum registro com timestamp no período; isso não prova ausência de uso.")
    for row in groups:
        client, model, effort, role, count, inp, read, write, out, reasoning = row
        fmt = lambda n: str(n) if n is not None else "n/d"
        lines.append(f"{client} | {model} | esforço {effort} | papel {role} | {count} respostas | entrada {fmt(inp)} (cache lido {fmt(read)}, escrito {fmt(write)}) | saída {fmt(out)} | raciocínio {fmt(reasoning)}")
    lines.append("Cache é detalhamento de entrada; raciocínio é detalhamento de saída quando a fonte assim o define. Valores desconhecidos não são inferidos.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    state = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "config-ia/tokens"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex-dir", type=Path, default=Path.home() / ".codex/sessions")
    parser.add_argument("--claude-dir", type=Path, default=Path.home() / ".claude/projects")
    parser.add_argument("--db", type=Path, default=state / "usage.sqlite3")
    parser.add_argument("--dias", type=int, default=7)
    parser.add_argument("--somente-relatorio", action="store_true")
    args = parser.parse_args(argv)
    if args.dias < 1:
        parser.error("--dias deve ser positivo")
    if args.somente_relatorio:
        if not args.db.exists():
            print("Nenhum dado disponível; o banco local ainda não existe.")
            return 0
        db = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True, timeout=30)
    else:
        args.db.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.umask(0o077)
        db = sqlite3.connect(args.db, timeout=30)
        os.chmod(args.db, 0o600)
    try:
        db.execute("PRAGMA busy_timeout=30000")
        if not args.somente_relatorio:
            init_db(db)
            db.commit()
        stats = []
        if not args.somente_relatorio:
            for client, root in (("codex", args.codex_dir), ("claude", args.claude_dir)):
                count, errors = ingest(db, client, root, args.dias)
                stats.append(f"{client}: {count} registros processados, {errors} linhas inválidas")
        if stats:
            print("Coleta: " + "; ".join(stats), file=sys.stderr)
        try:
            print(summarize(db, args.dias))
        except sqlite3.Error:
            print("Nenhum dado disponível no banco local.")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
