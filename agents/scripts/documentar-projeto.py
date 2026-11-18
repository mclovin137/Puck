#!/usr/bin/env python3
"""Solicita à sessão principal a skill documentar-projeto, sem executar modelos."""

import argparse
import json
import os
from pathlib import Path
import re
import sys

from docflow import (atomic_json, json_sem_duplicatas, lock_path, parse_config,
                     project_root, read_record, sha, iter_state_paths)

MAX_INPUT = 16 * 1024
TASK_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")
SESSION_RE = re.compile(r"(?:[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}|thread_[A-Za-z0-9_-]{1,121})\Z")
REVISION_RE = re.compile(r"[0-9a-f]{64}\Z")
REASON = "Execute a skill documentar-projeto para o contexto fechado indicado no caminho validado."


def nothing():
    print("{}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--cliente", choices=("claude", "codex"), required=True)
    args = parser.parse_args(argv)
    try:
        raw = sys.stdin.buffer.read(MAX_INPUT + 1)
        if len(raw) > MAX_INPUT:
            return nothing()
        payload = json_sem_duplicatas(raw.decode("utf-8"))
        if type(payload) is not dict or payload.get("hook_event_name") != "Stop":
            return nothing()
        if payload.get("stop_hook_active") is True:
            return nothing()
        # Ambos os clientes documentam session_id no payload de hooks; nunca usar env herdado.
        session = payload.get("session_id")
        if not isinstance(session, str) or not SESSION_RE.fullmatch(session):
            return nothing()
        session_env = os.environ.get("CLAUDE_CODE_SESSION_ID" if args.cliente == "claude" else "CODEX_THREAD_ID")
        if session_env is not None and session_env != session:
            return nothing()
        if ("stop_hook_active" in payload and type(payload["stop_hook_active"]) is not bool):
            return nothing()
        if any(k in payload for k in ("agent_id", "parent_session_id", "subagent_id", "agent_type",
                                      "subagent_thread_id", "is_subagent", "agent_transcript_path")):
            return nothing()
        cwd = payload.get("cwd")
        if not isinstance(cwd, str) or not cwd or len(cwd) > 4096:
            return nothing()
        root = project_root(cwd)
        if not root or not parse_config(root):
            return nothing()
        prefix = sha(str(root))[:32] + "-" + args.cliente + "-" + sha(session)[:32] + "-"
        candidates = []
        for path in iter_state_paths(root, prefix + "*.json"):
            record = read_record(path)
            projection = record.get("projection", "") if record else ""
            parts = path.stem.split("-")
            if (record and record.get("status") == "fechado" and TASK_RE.fullmatch(record["task"])
                    and projection and record.get("context_hash") == sha(projection)
                    and record.get("session_hash") == sha(session) and len(parts) == 5
                    and parts[0] == sha(str(root))[:32] and parts[1] == args.cliente
                    and parts[2] == sha(session)[:32] and parts[3] == sha(record["task"])[:24]
                    and REVISION_RE.fullmatch(record["context_hash"])
                    and parts[4] == record["context_hash"][:32]):
                candidates.append((path, record))
        if len(candidates) != 1:
            return nothing()
        path, record = candidates[0]
        # O hook e o helper são instalados lado a lado em ~/.agents/scripts; não se lê código do projeto.
        helper = Path(__file__).with_name("contexto-tarefa.py")
        if helper.is_symlink() or not helper.is_file():
            return nothing()
        fd = lock_path(path)
        try:
            current = read_record(path)
            if (not current or current.get("status") != "fechado" or current.get("task") != record["task"]
                    or current.get("client") != args.cliente or current.get("session_hash") != sha(session)
                    or current.get("context_hash") != record.get("context_hash")
                    or current.get("context_hash") != sha(current.get("projection", ""))
                    or path.name != (f"{sha(str(root))[:32]}-{args.cliente}-{sha(session)[:32]}-"
                                     f"{sha(record['task'])[:24]}-{record['context_hash'][:32]}.json")):
                return nothing()
            projection = current.get("projection", "")
            if not isinstance(projection, str) or not projection or len(projection.encode()) > 12_000:
                return nothing()
            current.update(status="solicitado")
            atomic_json(path, current)
        finally:
            os.close(fd)
        reason = (f"{REASON} python3 ~/.agents/scripts/contexto-tarefa.py documentacao-contexto "
                  f"{record['task']} --cliente {args.cliente} --sessao {session} "
                  f"--revisao {record['context_hash']}")
        print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))
        return 0
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError, TypeError):
        return nothing()


if __name__ == "__main__":
    raise SystemExit(main())
