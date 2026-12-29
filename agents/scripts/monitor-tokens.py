#!/usr/bin/env python3
"""Coletor local de metadados de uso, sem conteúdo de conversa ou rede.

Backup verificável do banco: --backup DIR (cópia consistente, 0600, sha256) e --verificar-backup ARQUIVO."""
from __future__ import annotations

import argparse
import hashlib
import heapq
import json
import os
import re
import shlex
import sqlite3
import stat
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable


FIELDS = ("input_tokens", "cache_read_tokens", "cache_write_tokens", "output_tokens", "reasoning_tokens")
SAFE_ID = re.compile(r"(?:T-\d+|[A-Za-z0-9][A-Za-z0-9._:-]{0,63})\Z")
SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}\Z")
WRITE_CATEGORIES = ("codigo", "teste", "documentacao", "configuracao")
FILE_FIELDS = tuple(f"files_{c}" for c in WRITE_CATEGORIES)
MAX_ARGUMENTS_CHARS = 1_000_000  # limite de `arguments` antes de json.loads
SHELL_FIELD = "files_shell"  # subconjunto dos arquivos acima escrito via shell; só contagem
READ_FIELD = "reads"  # v1.14.0 fatia 3: chamadas de leitura/análise na resposta; só contagem, sem alvo
CLAUDE_READ_TOOLS = {"Read", "Grep", "Glob", "LS", "NotebookRead"}
READ_COMMANDS = {"cat", "head", "tail", "less", "more", "rg", "grep", "egrep", "fgrep", "ls", "find", "wc", "tree",
                 "stat", "file", "diff", "jq"}
GIT_READ = {"diff", "log", "show", "status", "blame", "ls-files", "ls-tree", "rev-parse", "grep", "describe", "cat-file"}
GH_READ = {("pr", "view"), ("pr", "diff"), ("pr", "checks"), ("pr", "list"), ("run", "view"), ("run", "list"),
           ("issue", "view"), ("issue", "list")}
SHELL_SEPARATORS = {";", ";;", "&&", "||", "|", "|&", "&", "(", ")"}
SHELL_REDIRECTS = {">", ">>", ">|", "&>", "&>>"}
HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")
IGNORED_TARGET_PREFIXES = ("/dev/", "/tmp/", "/var/tmp/")
ACTIVITIES = (*WRITE_CATEGORIES, "mista", "sem_escrita", "n/d")
CLAUDE_WRITE_TOOLS = {"Write": "file_path", "Edit": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}
PATCH_FILE = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+?)\s*$", re.MULTILINE)
DOC_EXT = {".md", ".mdx", ".rst", ".adoc", ".txt", ".puml"}
CONFIG_EXT = {".json", ".toml", ".yml", ".yaml", ".ini", ".cfg", ".env"}
CONFIG_NAMES = {".gitignore", ".gitattributes", ".editorconfig", ".env.example"}
ROLE_ALIASES = {"ultron": "spock", "produto": "sherlock", "designer": "zima-blue", "main": "oraculo"}
MAIN_SESSION_ROLE = "oraculo"
MAIN_SESSION_METHOD = "inferido: sessão principal"
# Tipo de papel define quais metas se aplicam (rules.md#economia-de-contexto).
ROLE_TYPES = {"severino": "executa", "jarvis": "executa", "mr-robot": "executa", "tyrion": "executa", "spock": "executa",
              "neo": "revisa", "patrick-jane": "revisa", "mcqueen": "revisa", "atlas": "revisa", "horus": "revisa",
              "sherlock": "decide", "yoda": "decide", "zima-blue": "decide", "oraculo": "decide"}
LIMITE_TURNOS_SEM_ESCRITA_POR_ARQUIVO = 6
PHASES = ("refinamento", "planejamento", "implementacao", "validacao", "revisao", "overhead", "entrega")
# Overhead = trabalho que não entrega a mudança: infraestrutura, gates, avaliação e coordenação.
OVERHEAD_CATEGORIES = ("infra", "gates", "avaliacao", "coordenacao")
LIMITE_OVERHEAD = 0.40  # fração de tokens da versão; acima disso vira alerta
META_FASE_CONHECIDA = 0.90  # fração mínima de respostas com fase conhecida
MAX_DURATION_SKEW = 1  # segundos de tolerância entre --duracao-segundos e fim-inicio
# RF07 sem hook: etapa do trace do fluxo (INC-01) -> fase. Etapa fora do mapa (integrar) não vira janela.
ETAPA_FASE = {"refinar": "refinamento", "perguntar": "refinamento", "reproduzir": "refinamento",
              "planejar": "planejamento", "desenhar": "planejamento", "redigir": "planejamento",
              "testes": "implementacao", "implementar": "implementacao", "corrigir": "implementacao",
              "entregar": "validacao", "revisar": "revisao", "aceitar": "revisao"}
LIMITE_ARQUIVOS_TRACE = 2000  # por repositório; acima disso o restante é ignorado e contado como erro


MAX_SQLITE_INT = (1 << 63) - 1


def number(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= MAX_SQLITE_INT else None


def canonical_name(value: Any) -> str | None:
    """Nome único para papel ou skill: minúsculas, sem prefixo de plugin `fluxo:`/`fluxo-`, `_` vira `-` e aliases históricos."""
    name = safe_name(value)
    if not name:
        return None
    name = name.lower().replace("_", "-")
    for prefix in ("fluxo:", "fluxo-"):
        if name.startswith(prefix) and len(name) > len(prefix):
            name = name[len(prefix):]
    return ROLE_ALIASES.get(name, name)


def canonical_skill(value: Any) -> str | None:
    """Como canonical_name, mas sem aliases de papel (um alias de papel não renomeia skill)."""
    name = safe_name(value)
    if not name:
        return None
    name = name.lower().replace("_", "-")
    for prefix in ("fluxo:", "fluxo-"):
        if name.startswith(prefix) and len(name) > len(prefix):
            name = name[len(prefix):]
    return name


def resolve_role(row: dict[str, Any]) -> tuple[str, bool]:
    """(papel canônico, inferido). Sem papel nem pai, a resposta é da sessão principal: Oráculo, marcado como inferido."""
    role = canonical_name(row.get("role"))
    if role and role != "desconhecido":
        return role, False
    if not row.get("parent_id"):
        return MAIN_SESSION_ROLE, True
    return "desconhecido", False


def role_type(role: str) -> str:
    return ROLE_TYPES.get(role, "n/d")


def safe_id(value: Any) -> str | None:
    return value if isinstance(value, str) and SAFE_ID.fullmatch(value) else None


def safe_name(value: Any) -> str | None:
    return value if isinstance(value, str) and SAFE_NAME.fullmatch(value) else None


def iso_timestamp(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc).isoformat()
    except ValueError:
        return None


def classify_path(path: str) -> str:
    """Categoria de um caminho de escrita. O caminho é examinado em memória e nunca retornado.

    Ordem: documentação por extensão > teste > documentação por local/nome > configuração > código.
    Scripts e fontes (.py, .sh, .ts, .sql...) são código; JSON/TOML/YAML/INI/.env/Dockerfile/workflows são configuração.
    """
    norm = path.replace("\\", "/").lower()
    parts = [p for p in norm.split("/") if p]
    name = parts[-1] if parts else ""
    dirs = parts[:-1]
    stem, dot, ext = name.rpartition(".")
    ext = "." + ext if dot else ""
    if ext in DOC_EXT:
        return "documentacao"
    base = stem if dot else name
    if (any(d in ("test", "tests", "spec", "specs", "__tests__") for d in dirs)
            or base.endswith(("_test", ".test", "_spec", ".spec")) or base.startswith("test_")):
        return "teste"
    if (any(d in ("docs", "doc", "adr", "adrs") for d in dirs) or base.startswith(("readme", "changelog"))
            or re.match(r"(?:adr|prd|hld|fdd|lld)(?:[-_.\d]|$)", base)):
        return "documentacao"
    if (ext in CONFIG_EXT or name in CONFIG_NAMES or name.startswith("dockerfile")
            or ".github/workflows/" in norm + "/"):
        return "configuracao"
    return "codigo"


def activity_from_counts(counts: Iterable[int | None]) -> str:
    """Categoria dominante por número de arquivos; empate no topo vira 'mista'; sem escrita vira 'sem_escrita'."""
    values = [n or 0 for n in counts]
    top = max(values, default=0)
    if top == 0:
        return "sem_escrita"
    return WRITE_CATEGORIES[values.index(top)] if values.count(top) == 1 else "mista"


def shell_write_targets(command: str) -> list[str]:
    """Destinos de escrita reconhecidos num comando de shell; usados só em memória para classificar.

    Reconhece sed/perl -i, redirecionamento > >> (exceto /dev/*, /tmp e descritores como 2>&1), tee [-a],
    cat > arquivo <<EOF, cp/mv (último argumento). Corpos de heredoc são descartados (python3 - <<EOF não é
    analisável e fica sem_escrita). Destinos com variável/expansão são ignorados.
    """
    lines, delimiter = [], None
    for raw in command.splitlines():
        if delimiter is not None:
            if raw.strip() == delimiter:
                delimiter = None
            continue
        lines.append(raw)
        match = HEREDOC.search(raw)
        if match:
            delimiter = match.group(2)
    try:
        lexer = shlex.shlex(" ".join(lines), posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        tokens = list(lexer)
    except ValueError:
        return []
    targets: list[str] = []

    def keep(token: str) -> None:
        if token and not token.startswith(("-", "&")) and not re.search(r"[$`*?]", token) \
                and not token.startswith(IGNORED_TARGET_PREFIXES) and token not in ("/dev/null",):
            targets.append(token)

    segment: list[str] = []
    segments = []
    for index, token in enumerate(tokens):
        if token in SHELL_SEPARATORS:
            segments.append(segment)
            segment = []
            continue
        segment.append(token)
        if token in SHELL_REDIRECTS and index + 1 < len(tokens):
            keep(tokens[index + 1])
    segments.append(segment)
    for seg in segments:
        clean, it = [], iter(seg)
        for w in it:
            if w in SHELL_REDIRECTS or w in ("<<", "<", "<<<"):
                next(it, None)  # descarta o alvo do redirecionamento/heredoc
            elif not re.fullmatch(r"\d*>&?|&>>?|>&", w):
                clean.append(w)
        while clean and (re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", clean[0]) or clean[0] in ("sudo", "command", "time")):
            clean = clean[1:]
        if not clean:
            continue
        name, args = clean[0].rsplit("/", 1)[-1], clean[1:]
        if name in ("sed", "perl") and any(re.fullmatch(r"-[A-Za-z]*i\S*", a) for a in args if not a.startswith("--")):
            operands, has_script_flag, skip = [], False, False
            for a in args:
                if skip:
                    skip = False
                elif a in ("-e", "-f"):
                    has_script_flag = skip = True
                elif not a.startswith("-"):
                    operands.append(a)
            for operand in operands[0 if has_script_flag else 1:]:
                keep(operand)
        elif name == "tee":
            for operand in (a for a in args if not a.startswith("-")):
                keep(operand)
        elif name in ("cp", "mv"):
            operands = [a for a in args if not a.startswith("-")]
            if len(operands) >= 2:
                keep(operands[-1])
    return list(dict.fromkeys(targets))


def shell_command_text(name: Any, raw: Any) -> str:
    """Texto do comando em ferramentas de shell (Claude Bash; Codex exec_command/shell), ou vazio."""
    data = raw
    if isinstance(raw, str):
        if len(raw) > MAX_ARGUMENTS_CHARS:
            return ""
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):  # inclui aninhamento extremo vindo do log
            data = {"cmd": raw} if not raw.lstrip().startswith(("[", "{")) else {}
    if not isinstance(data, dict):
        return ""
    value = data.get("cmd", data.get("command"))
    if isinstance(value, list) and value and all(isinstance(v, str) for v in value):
        return value[2] if len(value) >= 3 and value[1] in ("-c", "-lc") else " ".join(value)
    return value if isinstance(value, str) else ""


GIT_FLAGS_WITH_ARG = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env"}
GH_FLAGS_WITH_ARG = {"-R", "--repo", "--hostname"}


def _positional_args(args: list[str], flags_with_arg: set[str]) -> list[str]:
    positivos: list[str] = []
    skip = False
    for a in args:
        if skip:
            skip = False
            continue
        if a in flags_with_arg:
            skip = True
            continue
        if a.startswith("-"):
            continue
        positivos.append(a)
    return positivos


def shell_is_read(command: str) -> bool:
    """Leitura/análise reconhecida só pelo nome do programa e subcomando (nunca pelo conteúdo lido)."""
    if not command or len(command) > MAX_ARGUMENTS_CHARS:
        return False
    lines, delimiter = [], None
    for raw in command.split("\n"):
        if delimiter is not None:
            if raw.strip() == delimiter:
                delimiter = None
            continue
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        lines.append(stripped)
        match = HEREDOC.search(raw)
        if match:
            delimiter = match.group(2)
    if not lines:
        return False
    try:
        lexer = shlex.shlex(" ; ".join(lines), posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        tokens = list(lexer)
    except ValueError:
        return False
    segmento: list[str] = []
    for token in [*tokens, ";"]:
        if token not in SHELL_SEPARATORS:
            segmento.append(token)
            continue
        palavras = [w for w in segmento if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", w)]
        segmento = []
        while palavras and palavras[0] in ("sudo", "command", "time"):
            palavras = palavras[1:]
        if not palavras:
            continue
        nome, args = palavras[0].rsplit("/", 1)[-1], palavras[1:]
        if nome in READ_COMMANDS:
            return True
        if nome == "sed" and "-n" in args and not any(re.fullmatch(r"-[A-Za-z]*i\S*", a) for a in args):
            return True
        if nome == "git":
            positivos = _positional_args(args, GIT_FLAGS_WITH_ARG)
            if positivos and positivos[0] in GIT_READ:
                return True
        if nome == "gh":
            positivos = _positional_args(args, GH_FLAGS_WITH_ARG)
            if tuple(positivos[:2]) in GH_READ:
                return True
    return False


def shell_reads(ident: str, command: str) -> list[tuple[str, tuple[str, str]]]:
    return [(f"{ident}:rd", ("leitura", "leitura"))] if shell_is_read(command) else []


def shell_writes(ident: str, command: str) -> list[tuple[str, tuple[str, str]]]:
    return [(f"{ident}:sh{i}", (classify_path(t), "shell")) for i, t in enumerate(shell_write_targets(command))]


def claude_write_paths(record: dict[str, Any]) -> list[tuple[str, tuple[str, str]]]:
    """(tool_use_id, categoria) das escritas do bloco; o caminho é descartado aqui."""
    message = record.get("message") if isinstance(record.get("message"), dict) else {}
    blocks = message.get("content") if isinstance(message.get("content"), list) else []
    found = []
    for index, block in enumerate(blocks):
        if not isinstance(block, dict) or block.get("type") != "tool_use":
            continue
        inp = block.get("input") if isinstance(block.get("input"), dict) else {}
        path = inp.get(CLAUDE_WRITE_TOOLS.get(block.get("name"), ""))
        if block.get("name") in CLAUDE_WRITE_TOOLS and isinstance(path, str) and path:
            ident = block.get("id") if isinstance(block.get("id"), str) else f"{message.get('id')}:{index}"
            found.append((ident, (classify_path(path), "ferramenta")))
        elif block.get("name") in CLAUDE_READ_TOOLS:
            ident = block.get("id") if isinstance(block.get("id"), str) else f"{message.get('id')}:{index}"
            found.append((ident, ("leitura", "leitura")))
        elif isinstance(block, dict) and block.get("name") == "Bash":
            ident = block.get("id") if isinstance(block.get("id"), str) else f"{message.get('id')}:{index}"
            comando = shell_command_text("Bash", inp)
            found.extend(shell_writes(ident, comando) + shell_reads(ident, comando))
    return found


def codex_write_paths(record: dict[str, Any]) -> list[tuple[str, tuple[str, str]]]:
    """Escritas via apply_patch (ferramenta própria ou patch embutido em comando); caminhos descartados."""
    payload = record.get("payload") if isinstance(record.get("payload"), dict) else {}
    if record.get("type") != "response_item" or payload.get("type") not in ("function_call", "custom_tool_call"):
        return []
    raw = payload.get("input", payload.get("arguments"))
    text = raw if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False) if isinstance(raw, (dict, list)) else ""
    call_id = payload.get("call_id") if isinstance(payload.get("call_id"), str) else str(record.get("id"))
    if "*** Begin Patch" not in text and payload.get("name") != "apply_patch":
        if payload.get("type") == "function_call" and payload.get("name") in ("exec_command", "shell", "local_shell"):
            comando = shell_command_text(payload.get("name"), raw)
            return shell_writes(call_id, comando) + shell_reads(call_id, comando)
        return []
    text = text.replace("\\n", "\n")
    return [(f"{call_id}:{i}", (classify_path(m), "ferramenta")) for i, m in enumerate(PATCH_FILE.findall(text))]


def counts_of(entries: Iterable[tuple[str, str]]) -> dict[str, int]:
    items = list(entries)
    cats = [c for c, _ in items]
    return {**{f"files_{c}": cats.count(c) for c in WRITE_CATEGORIES}, SHELL_FIELD: sum(o == "shell" for _, o in items),
            READ_FIELD: sum(o == "leitura" for _, o in items)}


def apply_activity(db: sqlite3.Connection, client: str, event_id: str, counts: dict[str, int], merge_max: bool) -> None:
    """Persiste só contagens por categoria e a atividade derivada. Claude funde por máximo (blocos em registros separados)."""
    fields = (*FILE_FIELDS, SHELL_FIELD, READ_FIELD)
    old = db.execute("SELECT " + ",".join(fields) + " FROM usage WHERE client=? AND event_id=?", (client, event_id)).fetchone()
    if old is None:
        return
    merged = {f: max(counts[f], old[i] or 0) if merge_max else counts[f] for i, f in enumerate(fields)}
    db.execute("UPDATE usage SET activity=?," + ",".join(f"{f}=?" for f in fields) + " WHERE client=? AND event_id=?",
               (activity_from_counts(merged[f] for f in FILE_FIELDS), *merged.values(), client, event_id))


def init_db(db: sqlite3.Connection) -> None:
    db.execute("""CREATE TABLE IF NOT EXISTS usage (
      client TEXT NOT NULL, event_id TEXT NOT NULL, timestamp TEXT, session_id TEXT,
      parent_id TEXT, role TEXT, model TEXT, effort TEXT,
      input_tokens INTEGER, cache_read_tokens INTEGER, cache_write_tokens INTEGER,
      output_tokens INTEGER, reasoning_tokens INTEGER, task_id TEXT,
      PRIMARY KEY(client, event_id))""")
    usage_columns = {row[1] for row in db.execute("PRAGMA table_info(usage)")}
    if "task_id" not in usage_columns:
        db.execute("ALTER TABLE usage ADD COLUMN task_id TEXT")
    for column, kind in (("activity", "TEXT"), *((f, "INTEGER") for f in (*FILE_FIELDS, SHELL_FIELD, READ_FIELD))):
        if column not in usage_columns:
            db.execute(f"ALTER TABLE usage ADD COLUMN {column} {kind}")
    db.execute("CREATE TABLE IF NOT EXISTS cursors (file_key TEXT PRIMARY KEY, offset INTEGER NOT NULL, prefix_sig TEXT)")
    cursor_columns = {row[1] for row in db.execute("PRAGMA table_info(cursors)")}
    if "prefix_sig" not in cursor_columns:
        db.execute("ALTER TABLE cursors ADD COLUMN prefix_sig TEXT")
    db.execute("CREATE TABLE IF NOT EXISTS file_meta (file_key TEXT PRIMARY KEY, thread_id TEXT, role TEXT, parent_id TEXT, task_id TEXT)")
    file_columns = {row[1] for row in db.execute("PRAGMA table_info(file_meta)")}
    for column in ("role", "parent_id", "task_id"):
        if column not in file_columns:
            db.execute(f"ALTER TABLE file_meta ADD COLUMN {column} TEXT")
    db.execute("""CREATE TABLE IF NOT EXISTS turn_meta (
      file_key TEXT NOT NULL, turn_id TEXT NOT NULL, model TEXT, effort TEXT, role TEXT, parent_agent TEXT, task_id TEXT, own INTEGER NOT NULL DEFAULT 0,
      PRIMARY KEY(file_key,turn_id))""")
    turn_columns = {row[1] for row in db.execute("PRAGMA table_info(turn_meta)")}
    if "task_id" not in turn_columns:
        db.execute("ALTER TABLE turn_meta ADD COLUMN task_id TEXT")
    if "own" not in turn_columns:
        db.execute("ALTER TABLE turn_meta ADD COLUMN own INTEGER NOT NULL DEFAULT 0")
    db.execute("""CREATE TABLE IF NOT EXISTS skill_events (
      client TEXT NOT NULL, session_id TEXT NOT NULL, event_id TEXT NOT NULL, skill TEXT NOT NULL,
      timestamp TEXT, status TEXT NOT NULL DEFAULT 'desconhecido', provenance TEXT NOT NULL,
      confidence TEXT NOT NULL, UNIQUE(client,session_id,event_id,skill))""")
    if "message_id" not in {row[1] for row in db.execute("PRAGMA table_info(skill_events)")}:
        db.execute("ALTER TABLE skill_events ADD COLUMN message_id TEXT")
    db.execute("""CREATE TABLE IF NOT EXISTS quality_events (
      client TEXT NOT NULL, session_id TEXT NOT NULL, task_id TEXT NOT NULL, result TEXT NOT NULL,
      evidence_hash TEXT NOT NULL, agent TEXT, tests_passed INTEGER, tests_failed INTEGER,
      review TEXT NOT NULL, timestamp TEXT NOT NULL,
      UNIQUE(client,session_id,task_id,result,evidence_hash))""")
    db.execute("""CREATE TABLE IF NOT EXISTS collection_runs (
      client TEXT NOT NULL, timestamp TEXT NOT NULL, processed INTEGER NOT NULL, errors INTEGER NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS flow_events (
      client TEXT NOT NULL, session_id TEXT NOT NULL, task_id TEXT NOT NULL, phase TEXT NOT NULL,
      start_at TEXT, end_at TEXT, review_rounds INTEGER, rework_count INTEGER,
      evidence_hash TEXT NOT NULL, created_at TEXT NOT NULL,
      UNIQUE(client,session_id,task_id,phase,evidence_hash))""")
    flow_columns = {row[1] for row in db.execute("PRAGMA table_info(flow_events)")}
    for column, kind in (("category", "TEXT"), ("duration_seconds", "INTEGER")):
        if column not in flow_columns:
            db.execute(f"ALTER TABLE flow_events ADD COLUMN {column} {kind}")
    db.execute("""CREATE TABLE IF NOT EXISTS trace_windows (
      task_id TEXT NOT NULL, etapa TEXT NOT NULL, phase TEXT NOT NULL, start_at TEXT NOT NULL, end_at TEXT NOT NULL,
      created_at TEXT NOT NULL, UNIQUE(task_id,etapa,start_at,end_at))""")


def event(client: str, record: dict[str, Any], codex_thread: str | None = None,
          turn_context: dict[str, dict[str, Any]] | None = None,
          session_role: str | None = None, session_parent: str | None = None,
          session_task: str | None = None) -> dict[str, Any] | None:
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
                    session_id=thread, parent_id=session_parent,
                    role=session_role,
                    model=safe_name(ctx.get("model")),
                    effort=safe_name(ctx.get("effort")),
                    task_id=safe_id(payload.get("task_id")) or ctx.get("task_id") or session_task, **vals)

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
                session_id=safe_id(record.get("sessionId")),
                parent_id=None,
                role=next((role for k in ("attributionAgent", "agentRole") if (role := safe_name(record.get(k)))), None),
                model=safe_name(msg.get("model")),
                effort=safe_name(record.get("effort")),
                task_id=safe_id(record.get("task_id") or record.get("taskId") or msg.get("task_id")),
                input_tokens=input_total, cache_read_tokens=cache_read, cache_write_tokens=cache_create,
                output_tokens=number(usage.get("output_tokens")), reasoning_tokens=None)


def skill_candidates(client: str, record: dict[str, Any], session_id: str) -> list[dict[str, Any]]:
    """Extract only a validated skill slug and provenance, never tool input content."""
    candidates: list[dict[str, Any]] = []
    if client == "claude":
        message = record.get("message") if isinstance(record.get("message"), dict) else {}
        blocks = message.get("content") if isinstance(message.get("content"), list) else []
        for index, block in enumerate(blocks):
            if not isinstance(block, dict) or block.get("type") != "tool_use" or block.get("name") != "Skill":
                continue
            inp = block.get("input") if isinstance(block.get("input"), dict) else {}
            name = safe_name(inp.get("skill"))
            if name:
                ident = block.get("id") if isinstance(block.get("id"), str) else f"{message.get('id','message')}:{index}"
                candidates.append(dict(client=client, session_id=session_id, event_id=ident, skill=name,
                                       message_id=safe_id(message.get("id")),
                                       timestamp=iso_timestamp(record.get("timestamp")), status="desconhecido",
                                       provenance="claude_tool_use_Skill", confidence="alta"))
        return candidates

    payload = record.get("payload") if isinstance(record.get("payload"), dict) else {}
    if record.get("type") != "response_item" or payload.get("type") not in ("function_call", "custom_tool_call"):
        return candidates
    raw_args = payload.get("arguments", payload.get("input"))
    if isinstance(raw_args, str):
        raw_text = raw_args
    elif isinstance(raw_args, (dict, list)):
        # Values are examined transiently; only the skill slug is returned.
        raw_text = json.dumps(raw_args, ensure_ascii=False)
    else:
        return candidates
    read_tool = payload.get("name") in ("read_file", "read")
    read_command = re.search(r"\b(?:cat|head|tail|less|more|sed|awk|grep|rg|bat)\b", raw_text, re.IGNORECASE) is not None
    if not read_tool and not read_command:
        return candidates
    matches = set(re.findall(r"(?:^|[/\\])skills[/\\]([A-Za-z0-9][A-Za-z0-9._:-]{0,63})[/\\]SKILL\.md(?=$|[\s\"'])", raw_text, re.IGNORECASE))
    turn = payload.get("turn_id")
    metadata = payload.get("internal_chat_message_metadata_passthrough")
    if not isinstance(turn, str) and isinstance(metadata, dict):
        turn = metadata.get("turn_id")
    call_id = payload.get("call_id") or payload.get("id") or record.get("id")
    for name in sorted(matches):
        ident = call_id if isinstance(call_id, str) else hashlib.sha256(f"{session_id}:{turn}:{name}".encode()).hexdigest()
        confidence = "alta" if read_tool else "heuristica"
        candidates.append(dict(client=client, session_id=session_id, event_id=ident, skill=name,
                               timestamp=iso_timestamp(record.get("timestamp")), status="desconhecido",
                               provenance="codex_skill_md_path", confidence=confidence,
                               turn_id=turn, thread_id=payload.get("thread_id")))
    return candidates


def save_skill(db: sqlite3.Connection, candidate: dict[str, Any]) -> None:
    db.execute("""INSERT INTO skill_events
      (client,session_id,event_id,skill,timestamp,status,provenance,confidence,message_id)
      VALUES (?,?,?,?,?,?,?,?,?)
      ON CONFLICT(client,session_id,event_id,skill) DO UPDATE SET message_id=COALESCE(skill_events.message_id, excluded.message_id)""",
               tuple(candidate.get(k) for k in
      ("client", "session_id", "event_id", "skill", "timestamp", "status", "provenance", "confidence", "message_id")))


def put(db: sqlite3.Connection, row: dict[str, Any]) -> None:
    cols = ("client", "event_id", "timestamp", "session_id", "parent_id", "role", "model", "effort", *FIELDS, "task_id")
    old = db.execute("SELECT " + ",".join(cols[2:]) + " FROM usage WHERE client=? AND event_id=?", (row["client"], row["event_id"])).fetchone()
    if old:
        # Missing values in a refreshed source must not erase previously observed data.
        row = row.copy()
        for i, field in enumerate(cols[2:]):
            if row.get(field) is None:
                row[field] = old[i]
            elif field.endswith("_tokens") and row["client"] == "claude":
                # Claude counters are cumulative streaming snapshots.
                row[field] = max(n for n in (old[i], row.get(field)) if n is not None) if old[i] is not None or row.get(field) is not None else None
    placeholders = ",".join("?" for _ in cols)
    db.execute(f"INSERT INTO usage ({','.join(cols)}) VALUES ({placeholders}) ON CONFLICT(client,event_id) DO UPDATE SET " + ",".join(f"{c}=excluded.{c}" for c in cols[2:]), tuple(row.get(c) for c in cols))


# v1.14.0 fatia 4 (formato conforme chatRecordingTypes.ts do gemini-cli; não verificado com instalação real):
# mensagens `type: gemini` com tokens {input, output, cached, thoughts, tool, total}, model e toolCalls.
GEMINI_WRITE_TOOLS = {"write_file": "file_path", "replace": "file_path", "edit": "file_path"}
GEMINI_READ_TOOLS = {"read_file", "read_many_files", "grep", "search_file_content", "glob", "list_directory"}
GEMINI_SHELL_TOOLS = {"run_shell_command"}
GEMINI_MAX_BYTES = 64 * 1024 * 1024
GEMINI_MAX_CALLS = 500


def gemini_writes(message: dict[str, Any]) -> list[tuple[str, tuple[str, str]]]:
    """Categorias das escritas e leituras da mensagem; caminhos e argumentos ficam só em memória."""
    calls = message.get("toolCalls") if isinstance(message.get("toolCalls"), list) else []
    found = []
    for index, call in enumerate(calls[:GEMINI_MAX_CALLS]):
        if not isinstance(call, dict):
            continue
        args = call.get("args") if isinstance(call.get("args"), dict) else {}
        ident = f"{message.get('id')}:{index}"
        name = call.get("name")
        path = args.get(GEMINI_WRITE_TOOLS.get(name, ""))
        if name in GEMINI_WRITE_TOOLS and isinstance(path, str) and path:
            found.append((ident, (classify_path(path), "ferramenta")))
        elif name in GEMINI_READ_TOOLS:
            found.append((ident, ("leitura", "leitura")))
        elif name in GEMINI_SHELL_TOOLS and isinstance(args.get("command"), str):
            comando = args["command"]
            if len(comando) <= MAX_ARGUMENTS_CHARS:
                found.extend(shell_writes(ident, comando))
                if "shell_reads" in globals():
                    found.extend(globals()["shell_reads"](ident, comando))
    return found


def gemini_messages(path: Path) -> tuple[str | None, list[Any], int]:
    """(sessionId, registros, linhas inválidas) de um arquivo .jsonl ou do legado .json, sem seguir symlink nem FIFO."""
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0)
    fd = os.open(path, flags)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > GEMINI_MAX_BYTES:
            return None, [], 1
        with os.fdopen(fd, "rb") as fh:
            fd = -1
            raw_bytes = fh.read(GEMINI_MAX_BYTES + 1)
    finally:
        if fd >= 0:
            os.close(fd)
    if len(raw_bytes) > GEMINI_MAX_BYTES:
        return None, [], 1
    text = raw_bytes.decode("utf-8", errors="replace")
    if path.suffix == ".json":
        try:
            data = json.loads(text)
        except (ValueError, RecursionError):
            return None, [], 1
        if not isinstance(data, dict) or not isinstance(data.get("messages"), list):
            return None, [], 1
        return data.get("sessionId"), data["messages"], 0
    session, records, errors = None, [], 0
    for raw in text.split("\n"):
        if not raw.strip():
            continue
        try:
            record = json.loads(raw)
        except (ValueError, RecursionError):
            errors += 1
            continue
        if not isinstance(record, dict):
            errors += 1
            continue
        if "type" not in record and session is None:
            session = record.get("sessionId")
            continue
        records.append(record)
    return session, records, errors


def _gemini_chat_files(root: Path) -> list[tuple[Path, Path]]:
    """Percorre `<root>/<proj>/chats/**` sem seguir symlinks em nenhum componente; retorna (chats_dir, file_path)."""
    if not os.path.lexists(root) or root.is_symlink() or not root.is_dir():
        return []
    found: list[tuple[Path, Path]] = []
    for proj in sorted(root.iterdir()):
        if proj.is_symlink() or not proj.is_dir():
            continue
        chats = proj / "chats"
        if not os.path.lexists(chats) or chats.is_symlink() or not chats.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(chats, followlinks=False):
            current = Path(dirpath)
            dirnames[:] = sorted(d for d in dirnames if not (current / d).is_symlink())
            for fname in sorted(filenames):
                p = current / fname
                if p.suffix in (".jsonl", ".json") and not p.is_symlink():
                    found.append((chats, p))
    return found


def ingest_gemini(db: sqlite3.Connection, root: Path) -> tuple[int, int]:
    """Lê `~/.gemini/tmp/*/chats/**` e grava só contagens. Token ausente ou inválido fica NULL, nunca zero."""
    count = errors = 0
    files = _gemini_chat_files(root)
    for chats, path in files:
        relative = path.parent.relative_to(chats).parts
        parent_id = safe_id(relative[0]) if relative else None
        try:
            session, records, bad = gemini_messages(path)
        except OSError:
            errors += 1
            continue
        errors += bad
        session = safe_id(session) or safe_id(path.stem)
        for record in records:
            if not isinstance(record, dict) or record.get("type") != "gemini":
                continue
            ident = safe_id(record.get("id"))
            if not session or not ident:
                errors += 1
                continue
            tokens = record.get("tokens")
            if not isinstance(tokens, dict):
                continue  # mensagem sem contagem: nada a registrar
            event_id = f"{session}:{ident}"
            put(db, dict(client="gemini", event_id=event_id, timestamp=iso_timestamp(record.get("timestamp")),
                         session_id=session, parent_id=parent_id, role=None, model=safe_name(record.get("model")),
                         effort=None, input_tokens=number(tokens.get("input")),
                         cache_read_tokens=number(tokens.get("cached")), cache_write_tokens=None,
                         output_tokens=number(tokens.get("output")), reasoning_tokens=number(tokens.get("thoughts")),
                         task_id=None))
            apply_activity(db, "gemini", event_id, counts_of(dict(gemini_writes(record)).values()), False)
            count += 1
    db.commit()
    return count, errors


def files_under(root: Path) -> Iterable[Path]:
    if root.is_file():
        yield root
    elif root.exists():
        yield from root.rglob("*.jsonl")


def ingest(db: sqlite3.Connection, client: str, root: Path, days: int | None = None,
           reprocess: bool = False) -> tuple[int, int]:
    rows = errors = 0
    for path in files_under(root):
        try:
            key = hashlib.sha256(str(path.resolve()).encode()).hexdigest()
            db.execute("BEGIN IMMEDIATE")
            offset_row = db.execute("SELECT offset, prefix_sig FROM cursors WHERE file_key=?", (key,)).fetchone()
            if not reprocess and not offset_row and days is not None and datetime.fromtimestamp(path.stat().st_mtime, timezone.utc) < datetime.now(timezone.utc) - timedelta(days=days):
                db.rollback()
                continue
            offset = 0 if reprocess else (offset_row[0] if offset_row else 0)
            with path.open("rb") as prefix_stream:
                prefix_sig = hashlib.sha256(prefix_stream.read(4096)).hexdigest()
            if not reprocess and offset_row and offset_row[1] and offset_row[1] != prefix_sig:
                offset = 0
            meta_row = db.execute("SELECT thread_id,role,parent_id,task_id FROM file_meta WHERE file_key=?", (key,)).fetchone()
            file_thread, file_role, file_parent, file_task = meta_row if meta_row else (None, None, None, None)
            contexts = {row[0]: {"model": row[1], "effort": row[2], "agent_role": row[3], "parent_agent": row[4], "task_id": row[5]}
                        for row in db.execute("SELECT turn_id,model,effort,role,parent_agent,task_id FROM turn_meta WHERE file_key=? AND own=1", (key,))}
            session_uuid_match = re.search(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", path.name)
            session_uuid = session_uuid_match.group(0) if session_uuid_match else None
            own_meta_seen = bool(session_uuid and file_thread == session_uuid and offset > 0)
            if path.stat().st_size < offset:
                offset, file_thread, file_role, file_parent, file_task = 0, None, None, None, None
            if offset == 0:
                file_thread, file_role, file_parent, file_task = None, None, None, None
                own_meta_seen = False
                contexts.clear()
                db.execute("DELETE FROM turn_meta WHERE file_key=?", (key,))
            with path.open("rb") as stream:
                stream.seek(offset)
                end = offset
                own_turn_ids: set[str] = set(contexts)
                pending_codex_skills: list[dict[str, Any]] = []
                pending_writes: dict[str, str] = {}  # Codex: escritas desde a última resposta própria
                claude_writes: dict[str, dict[str, str]] = {}  # Claude: message.id -> {tool_use_id: categoria}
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
                            if record.get("type") == "session_meta" and session_uuid and payload.get("id") == session_uuid:
                                file_thread = session_uuid
                                own_meta_seen = True
                                source = payload.get("source") if isinstance(payload.get("source"), dict) else {}
                                subagent = source.get("subagent") if isinstance(source.get("subagent"), dict) else {}
                                spawn = subagent.get("thread_spawn") if isinstance(subagent.get("thread_spawn"), dict) else {}
                                file_role = next((role for role in (safe_name(payload.get("agent_role")), safe_name(spawn.get("agent_role"))) if role), None)
                                file_parent = next((parent for parent in (safe_id(payload.get("parent_thread_id")), safe_id(payload.get("forked_from_id"))) if parent), None)
                                file_task = safe_id(payload.get("task_id"))
                            if record.get("type") == "turn_context":
                                tid = payload.get("turn_id")
                                if isinstance(tid, str) and own_meta_seen:
                                    own_context = True
                                    if own_context:
                                        own_turn_ids.add(tid)
                                    contexts[tid] = {"model": payload.get("model") if isinstance(payload.get("model"), str) else None,
                                                     "effort": payload.get("effort") if isinstance(payload.get("effort"), str) else None,
                                                     # Role comes only from this file's own session_meta; fork-inherited
                                                     # turn_context role fields are not trusted for attribution.
                                                     "agent_role": file_role,
                                                     "parent_agent": None,
                                                     "task_id": safe_id(payload.get("task_id")) if payload.get("thread_id") == file_thread else None}
                                    db.execute("INSERT INTO turn_meta (file_key,turn_id,model,effort,role,parent_agent,task_id,own) VALUES (?,?,?,?,?,?,?,1) ON CONFLICT(file_key,turn_id) DO UPDATE SET model=excluded.model,effort=excluded.effort,role=excluded.role,parent_agent=excluded.parent_agent,task_id=excluded.task_id,own=1", (key, tid, contexts[tid]["model"], contexts[tid]["effort"], contexts[tid]["agent_role"], contexts[tid]["parent_agent"], contexts[tid]["task_id"]))
                            if record.get("type") == "token_usage_record" and payload.get("thread_id") == file_thread:
                                tid = payload.get("turn_id")
                                if isinstance(tid, str):
                                    own_turn_ids.add(tid)
                            if file_thread:
                                pending_writes.update(codex_write_paths(record))
                            if session_uuid:
                                pending_codex_skills.extend(skill_candidates(client, record, session_uuid))
                        else:
                            msg_id = record.get("message", {}).get("id") if isinstance(record.get("message"), dict) else None
                            if record.get("type") == "assistant" and isinstance(msg_id, str):
                                writes = claude_writes.setdefault(msg_id, {})
                                writes.update(claude_write_paths(record))
                            claude_session = safe_id(record.get("sessionId"))
                            if claude_session:
                                for candidate in skill_candidates(client, record, claude_session):
                                    save_skill(db, candidate)
                        row = event(client, record, file_thread, contexts, file_role, file_parent, file_task) if client != "codex" or file_thread else None
                        if row:
                            put(db, row)
                            rows += 1
                            if client == "codex":
                                apply_activity(db, "codex", row["event_id"], counts_of(pending_writes.values()), False)
                                pending_writes.clear()
                        end += len(raw)
                    except (ValueError, RecursionError):  # JSON inválido, UTF-8 inválido ou aninhamento excessivo
                        if not raw.endswith(b"\n"):
                            end = start  # preserve an incomplete final line for the next run
                            break
                        errors += 1
                        end += len(raw)
                if client == "claude":
                    for msg_id, writes in claude_writes.items():
                        apply_activity(db, "claude", msg_id, counts_of(writes.values()), True)
                if client == "codex":
                    for candidate in pending_codex_skills:
                        explicit_thread = candidate.get("thread_id")
                        turn = candidate.get("turn_id")
                        if (isinstance(explicit_thread, str) and explicit_thread == file_thread) or (not explicit_thread and isinstance(turn, str) and turn in own_turn_ids):
                            save_skill(db, candidate)
                db.execute("INSERT INTO cursors (file_key,offset,prefix_sig) VALUES (?,?,?) ON CONFLICT(file_key) DO UPDATE SET offset=excluded.offset,prefix_sig=excluded.prefix_sig", (key, end, prefix_sig))
                db.execute("INSERT INTO file_meta (file_key,thread_id,role,parent_id,task_id) VALUES (?,?,?,?,?) ON CONFLICT(file_key) DO UPDATE SET thread_id=excluded.thread_id,role=excluded.role,parent_id=excluded.parent_id,task_id=excluded.task_id", (key, file_thread, file_role, file_parent, file_task))
            db.commit()
        except (OSError, sqlite3.Error):
            db.rollback()
            errors += 1
    return rows, errors


def summarize(db: sqlite3.Connection, days: int) -> str:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    raw = db.execute("""SELECT client, COALESCE(model,'desconhecido'), COALESCE(effort,'desconhecido'),
      role, parent_id, COUNT(*), SUM(input_tokens), SUM(cache_read_tokens),
      SUM(cache_write_tokens), SUM(output_tokens), SUM(reasoning_tokens)
      FROM usage WHERE timestamp IS NOT NULL AND timestamp>=? GROUP BY 1,2,3,4,5 ORDER BY 1,2,3,4,5""", (cutoff,)).fetchall()
    merged: dict[tuple[str, str, str, str], list[Any]] = {}
    for client, model, effort, role, parent, count, *sums in raw:
        name, inferred = resolve_role({"role": role, "parent_id": parent})
        label = f"{name} ({MAIN_SESSION_METHOD})" if inferred else name
        acc = merged.setdefault((client, model, effort, label), [0, *([None] * 5)])
        acc[0] += count
        for i, v in enumerate(sums, start=1):
            if v is not None:
                acc[i] = (acc[i] or 0) + v
    groups = [(*k, *v) for k, v in sorted(merged.items())]
    lines = [f"Uso observado nos últimos {days} dias (metadados disponíveis; sem estimativa de custo)."]
    lines.append("Na primeira coleta, arquivos com mtime anterior à janela são ignorados; uso recente em arquivo antigo pode não aparecer.")
    if not groups:
        lines.append("Nenhum registro com timestamp no período; isso não prova ausência de uso.")
    for row in groups:
        client, model, effort, role, count, inp, read, write, out, reasoning = row
        fmt = lambda n: str(n) if n is not None else "n/d"
        lines.append(f"{client} | {model} | esforço {effort} | papel {role} | {count} respostas | entrada {fmt(inp)} (cache lido {fmt(read)}, escrito {fmt(write)}) | saída {fmt(out)} | raciocínio {fmt(reasoning)}")
    usage_cols = {row[1] for row in db.execute("PRAGMA table_info(usage)")}
    if "activity" in usage_cols:
        shell_col = SHELL_FIELD if SHELL_FIELD in usage_cols else f"NULL AS {SHELL_FIELD}"
        read_col = READ_FIELD if READ_FIELD in usage_cols else f"NULL AS {READ_FIELD}"
        rows = [dict(zip(("client", "activity", "input_tokens", "output_tokens", *FILE_FIELDS, SHELL_FIELD, READ_FIELD), r)) for r in db.execute(
            "SELECT client,activity,input_tokens,output_tokens," + ",".join(FILE_FIELDS) + f",{shell_col},{read_col} FROM usage WHERE timestamp IS NOT NULL AND timestamp>=?", (cutoff,))]
        for client in sorted({r["client"] for r in rows}):
            crow = [r for r in rows if r["client"] == client]
            sm, nd = activity_summary(crow), (lambda v: "n/d" if v is None else v)
            lines.append(f"Atividade ({client}), uma categoria por resposta: {sm['respostas_sem_escrita']} sem escrita / {sm['arquivos_escritos']} arquivos escritos ({sm['arquivos_via_shell']} via shell) = {nd(sm['turnos_sem_escrita_por_arquivo_escrito'])} turnos sem escrita por arquivo | contexto médio {nd(sm['contexto_medio_por_resposta'])} por resposta (n={sm['respostas_com_entrada']}), p90 {nd(sm['percentil_90_contexto'])}")
            for a in activity_rows(crow):
                fmt_pct = lambda v: f"{v}%" if v is not None else "n/d"
                lines.append(f"  {a['categoria']} | {a['respostas']} respostas | saída {a['tokens']['saida'] if a['tokens']['saida'] is not None else 'n/d'} ({fmt_pct(a['participacao_saida_pct'])}) | entrada {a['tokens']['entrada'] if a['tokens']['entrada'] is not None else 'n/d'} ({fmt_pct(a['participacao_entrada_pct'])}) | arquivos {a['arquivos_escritos'] if a['arquivos_escritos'] is not None else 'n/d'} | via shell {nd(a['arquivos_via_shell'])} | saída por arquivo {nd(a['saida_por_arquivo'])} | contexto médio {nd(a['contexto_medio_por_resposta'])} (n={a['respostas_com_entrada']})")
                rotulos = {"analise": "análise", "conversa": "conversa", "n/d": "n/d"}
                for nome, parte in (a.get("subcategorias") or {}).items():
                    lines.append(f"    {rotulos[nome]} | {parte['respostas']} respostas | saída {nd(parte['tokens']['saida'])}")
        lines.append("Atividade: categoria dominante por arquivos escritos (empate = mista); escritas por shell não são detectadas; n/d = sem dado coletado, nunca inferido; contexto de entrada não é atribuível causalmente.")
    lines.append("Cache é detalhamento de entrada; raciocínio é detalhamento de saída quando a fonte assim o define. Valores desconhecidos não são inferidos.")
    return "\n".join(lines)


TOKEN_KEYS = ("input_tokens", "cache_read_tokens", "cache_write_tokens", "output_tokens", "reasoning_tokens")


def token_summary(rows: list[dict[str, Any]]) -> dict[str, int | None]:
    out: dict[str, int | None] = {}
    for source, target in zip(TOKEN_KEYS, ("entrada", "cache_lida", "cache_escrita", "saida", "raciocinio")):
        values = [row.get(source) for row in rows if row.get(source) is not None]
        out[target] = sum(values) if values else None
    return out


ATIVIDADE_METODO = ("Atividade derivada em memória das chamadas de escrita de cada resposta (Claude: Write/Edit/MultiEdit/NotebookEdit e Bash; Codex: apply_patch e exec_command); "
                    "só a categoria e a contagem de arquivos por categoria são persistidas, nunca caminhos. "
                    "Categoria dominante por número de arquivos; empate no topo = mista; sem escrita = sem_escrita; sem dado = n/d (nunca inferido).")
ATIVIDADE_RESSALVAS = [
    "Cada resposta cai em uma única categoria, por isso somar tokens por categoria não duplica contagem (sem rateio).",
    "Tokens de entrada e cache são contexto da resposta e não são causalmente atribuíveis à atividade; saída é o indicador mais próximo de geração.",
    "Escrita via shell é detectada por sed/perl -i, redirecionamento > e >> (exceto /dev, /tmp e descritores), tee, cp e mv. Limites que ficam como sem_escrita: python3 - <<EOF, git apply e demais git, bash -c, destinos com $var ou glob. arquivos_via_shell é o subconjunto escrito por shell.",
    "contexto_medio_por_resposta = entrada total (inclui cache) / respostas com entrada; percentil_90_contexto usa nearest-rank; turnos_sem_escrita_por_arquivo_escrito = respostas sem_escrita / arquivos escritos (n/d sem arquivos).",
    "Respostas mista/dominante contam todos os arquivos da resposta em arquivos_escritos; saida_por_arquivo é média da categoria, não custo por arquivo.",
    "Dados anteriores à coleta de atividade ficam n/d até --reprocessar com o log ainda disponível."]


def percentile_90(values: list[int]) -> int | None:
    """Nearest-rank (ceil(0.9*n)) sobre valores já em memória; custo O(n log n), sem persistência extra."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[-(-9 * len(ordered) // 10) - 1]


def context_stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Contexto = input_tokens da resposta (inclui cache lido/escrito). Denominador: respostas com entrada conhecida."""
    inputs = [r["input_tokens"] for r in rows if r.get("input_tokens") is not None]
    return {"respostas_com_entrada": len(inputs), "tokens_entrada": sum(inputs) if inputs else None,
            "contexto_medio_por_resposta": round(sum(inputs) / len(inputs)) if inputs else None,
            "percentil_90_contexto": percentile_90(inputs)}


def activity_rows(rows: list[dict[str, Any]], with_files: bool = True) -> list[dict[str, Any]]:
    """Agrega por categoria de atividade (uma categoria por resposta). Participação é sobre o total do grupo, incluindo n/d."""
    total_out = sum(r["output_tokens"] or 0 for r in rows)
    total_in = sum(r["input_tokens"] or 0 for r in rows)
    out = []
    for category in ACTIVITIES:
        group = [r for r in rows if (r.get("activity") or "n/d") == category]
        if not group:
            continue
        files = {c: sum(r.get(f"files_{c}") or 0 for r in group) for c in WRITE_CATEGORIES}
        n_files = sum(files.values())
        wrote = category not in ("sem_escrita", "n/d")
        tokens = token_summary(group)
        out.append({"categoria": category, "respostas": len(group), "tokens": tokens,
                    "participacao_saida_pct": round(100 * (tokens["saida"] or 0) / total_out, 2) if total_out else None,
                    "participacao_entrada_pct": round(100 * (tokens["entrada"] or 0) / total_in, 2) if total_in else None,
                    "arquivos_escritos": n_files if wrote else None,
                    "arquivos_via_shell": sum(r.get(SHELL_FIELD) or 0 for r in group) if wrote else None,
                    "arquivos_por_categoria": files if wrote else None,
                    "saida_por_arquivo": round(tokens["saida"] / n_files, 2) if n_files and tokens["saida"] is not None else None,
                    **context_stats(group)})
        if category == "sem_escrita":
            out[-1]["subcategorias"] = sem_escrita_detalhe(group)
    return out


def sem_escrita_detalhe(group: list[dict[str, Any]]) -> dict[str, Any]:
    """v1.14.0 fatia 3: análise (houve leitura) x conversa (sem leitura/escrita reconhecida); n/d = coletado antes da coluna reads."""
    def sub(r):
        reads = r.get(READ_FIELD)
        return "n/d" if reads is None else "analise" if reads > 0 else "conversa"
    out = {}
    for nome in ("analise", "conversa", "n/d"):
        parte = [r for r in group if sub(r) == nome]
        if parte:
            out[nome] = {"respostas": len(parte), "tokens": token_summary(parte)}
    return out


def activity_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Métricas de economia de contexto do grupo; denominadores explícitos, None (n/d) quando zero."""
    known = [r for r in rows if r.get("activity")]
    no_write = sum(r["activity"] == "sem_escrita" for r in known)
    files = sum(r.get(f) or 0 for r in known for f in FILE_FIELDS)
    shell = sum(r.get(SHELL_FIELD) or 0 for r in known)
    return {"respostas": len(rows), "respostas_com_atividade": len(known), "respostas_sem_escrita": no_write,
            "arquivos_escritos": files, "arquivos_via_shell": shell, "arquivos_via_ferramenta": files - shell,
            "turnos_sem_escrita_por_arquivo_escrito": round(no_write / files, 2) if files else None,
            **context_stats(rows)}


LIMITE_CONTEXTO_MEDIO = 120_000
LIMITE_RESPOSTAS_SESSAO = 200


def expected_models(claude_agents: Path | None, codex_agents: Path | None) -> dict[tuple[str, str], str]:
    """Modelo configurado por (cliente, papel), lido dos adaptadores. Claude usa alias (sonnet/opus/haiku); Codex, o nome exato."""
    out: dict[tuple[str, str], str] = {}
    for client, root, pattern, key in (("claude", claude_agents, "*.md", r"(?m)^model:\s*([A-Za-z0-9._-]+)\s*$"),
                                       ("codex", codex_agents, "*.toml", r'(?m)^model\s*=\s*"([^"]+)"')):
        if not root or not root.is_dir():
            continue
        for path in sorted(root.glob(pattern)):
            found = re.search(key, path.read_text(encoding="utf-8", errors="ignore")[:2000])
            role = safe_name(path.stem)
            if found and role:
                out[(client, role)] = found.group(1)
    return out


def model_matches(client: str, expected: str, observed: str) -> bool:
    return expected.lower() in observed.lower() if client == "claude" else expected == observed


def session_and_model_reports(usage_rows: list[dict[str, Any]], expected: dict[tuple[str, str], str],
                              reviews: dict[tuple[str, str], int] | None = None) -> tuple[list, list, list]:
    """por_sessao (respostas e contexto por sessão e papel), modelo configurado x observado e alertas.

    session_id identifica a sessão, não cada invocação de subagente: a métrica é proxy de duração e de contexto acumulado."""
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in usage_rows:
        role = canonical_name(row.get("role"))
        if role and role != "desconhecido":
            groups.setdefault((row["client"], role), []).append(row)
    sessions_out, models_out, alerts = [], [], []
    expected = {(c, canonical_name(r) or r): m for (c, r), m in expected.items()}
    for (client, role), rows in sorted(groups.items()):
        per_session: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            per_session.setdefault(str(row.get("session_id")), []).append(row)
        counts = [len(v) for v in per_session.values()]
        ctx = context_stats(rows)
        entry = {"cliente": client, "papel": role, "sessoes": len(per_session), "respostas": len(rows),
                 "respostas_por_sessao": {"media": round(sum(counts) / len(counts), 1), "p90": percentile_90(counts), "max": max(counts)},
                 "sessoes_longas": sum(c > LIMITE_RESPOSTAS_SESSAO for c in counts), **ctx}
        kind = role_type(role)
        entry["tipo_papel"] = kind
        entry["inferido"] = sum(bool(r.get("role_inferido")) for r in rows)
        if kind == "executa":
            ratio = activity_summary(rows)["turnos_sem_escrita_por_arquivo_escrito"]
            entry["turnos_sem_escrita_por_arquivo_escrito"] = ratio
            entry["metas"] = {"turnos_sem_escrita_por_arquivo_escrito_max": LIMITE_TURNOS_SEM_ESCRITA_POR_ARQUIVO,
                              "contexto_medio_por_resposta_max": LIMITE_CONTEXTO_MEDIO}
            if ratio is not None and ratio > LIMITE_TURNOS_SEM_ESCRITA_POR_ARQUIVO:
                alerts.append({"tipo": "turnos_sem_escrita_acima_da_meta", "cliente": client, "papel": role,
                               "valor": ratio, "meta": LIMITE_TURNOS_SEM_ESCRITA_POR_ARQUIVO})
        else:
            # Revisa/decide: escrever arquivo não é a entrega; vale contexto médio e respostas por revisão/sessão.
            n_reviews = (reviews or {}).get((client, role), 0)
            entry["respostas_por_revisao"] = round(len(rows) / n_reviews, 1) if kind == "revisa" and n_reviews else None
            entry["metas"] = {"contexto_medio_por_resposta_max": LIMITE_CONTEXTO_MEDIO,
                              "respostas_por_sessao_max": LIMITE_RESPOSTAS_SESSAO,
                              "turnos_sem_escrita_por_arquivo_escrito": "não se aplica"}
        sessions_out.append(entry)
        if (ctx["contexto_medio_por_resposta"] or 0) > LIMITE_CONTEXTO_MEDIO:
            alerts.append({"tipo": "contexto_medio_acima_da_meta", "cliente": client, "papel": role,
                           "valor": ctx["contexto_medio_por_resposta"], "meta": LIMITE_CONTEXTO_MEDIO})
        if entry["sessoes_longas"]:
            alerts.append({"tipo": "sessao_longa", "cliente": client, "papel": role,
                           "valor": entry["sessoes_longas"], "meta": f"<= {LIMITE_RESPOSTAS_SESSAO} respostas por sessão"})
        want = expected.get((client, role))
        if want:
            observed: dict[str, int] = {}
            for row in rows:
                name = safe_name(row.get("model")) or "desconhecido"
                observed[name] = observed.get(name, 0) + 1
            diverging = [r for r in rows if safe_name(r.get("model")) not in (None, "desconhecido")
                         and not model_matches(client, want, safe_name(r.get("model")))]
            item = {"cliente": client, "papel": role, "configurado": want, "observado": dict(sorted(observed.items())),
                    "respostas_divergentes": len(diverging), "divergencia_pct": round(100 * len(diverging) / len(rows), 1),
                    "ultima_divergencia": max((r["timestamp"] for r in diverging if r.get("timestamp")), default=None)}
            models_out.append(item)
            if diverging:
                alerts.append({"tipo": "modelo_diferente_do_configurado", "cliente": client, "papel": role,
                               "valor": f'{item["divergencia_pct"]}% das respostas', "configurado": want})
    return sessions_out, models_out, alerts


def empty_json_report(days: int, available: bool) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "period_days": days,
        "coleta": {"banco_disponivel": available, "clientes": {
            "codex": {"eventos": None if available else 0, "linhas_invalidas": None if available else 0},
            "claude": {"eventos": None if available else 0, "linhas_invalidas": None if available else 0},
            "gemini": {"eventos": None if available else 0, "linhas_invalidas": None if available else 0}}},
        "por_agente": [], "por_atividade": {"metodo": ATIVIDADE_METODO, "ressalvas": ATIVIDADE_RESSALVAS, "por_cliente": [], "por_agente": []}, "por_config": [], "por_tarefa": [], "por_skill": [], "overhead": overhead_report([], {}), "fase_conhecida": phase_known_report([], []), "fase_por_trace": trace_phase_report([], [], []), "por_sessao": [], "modelo_esperado_vs_observado": [], "alertas": [],
        "qualidade": {"amostras": 0, "resultados": {"aceito": 0, "retrabalho": 0, "bloqueado": 0, "amostras": 0, "ausentes": 0},
                       "taxa_aceite": None, "testes": {"amostras": 0, "ausentes": 0, "passaram": None, "falharam": None, "taxa_passagem": None},
                       "revisao": {"amostras": 0, "informadas": 0, "ausentes": 0, "aprovada": 0, "reprovada": 0, "nao-informada": 0},
                       "metodo": "somente_resultados_explicitamente_registrados"},
        "fluxo": {"amostras_fases": 0, "por_fase": [{"fase": phase, "amostras": 0, "duracao_segundos": {"soma": None, "media": None, "mediana": None}, "metodo": "inicio_fim_explicitos"} for phase in PHASES], "amostras_rodadas_revisao": 0,
                  "rodadas_revisao": {"soma": None, "media": None, "metodo": "valor_explicitamente_registrado"}, "amostras_retrabalhos": 0,
                  "retrabalhos": {"soma": None, "media": None, "metodo": "valor_explicitamente_registrado"},
                  "tokens_por_entrega": {"amostras": 0, "respostas_associadas": 0, "tokens": token_summary([]), "metodo": "sem_registros_explicitos", "tokens_aditivos": False}},
        "limites": [] if available else ["Banco local ausente; sem dados observados para este período."]}


def parse_dt(value: Any) -> datetime | None:
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def response_tokens(row: dict[str, Any]) -> int:
    return (row.get("input_tokens") or 0) + (row.get("output_tokens") or 0)


def windows_of(flow_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for row in flow_rows:
        start, end = parse_dt(row.get("start_at")), parse_dt(row.get("end_at"))
        if start and end:
            out.append({**row, "_start": start, "_end": end})
    return out


def in_window(usage: dict[str, Any], window: dict[str, Any]) -> bool:
    when = parse_dt(usage.get("timestamp"))
    return (bool(when) and usage.get("client") == window["client"] and usage.get("session_id") == window["session_id"]
            and window["_start"] <= when <= window["_end"])


def overhead_report(flow_rows: list[dict[str, Any]], client_usage: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Overhead por tarefa/versão: tokens de respostas em janelas overhead / tokens de respostas em qualquer janela da tarefa."""
    windows = windows_of(flow_rows)
    by_task: dict[str, list[dict[str, Any]]] = {}
    for window in windows:
        by_task.setdefault(window["task_id"], []).append(window)
    versions = []
    totals_by_category: dict[str, int] = {}
    for task, task_windows in sorted(by_task.items()):
        total = overhead = responses = 0
        categories: dict[str, int] = {}
        seen: set[tuple[Any, ...]] = set()
        for usage in (u for rows in client_usage.values() for u in rows):
            hits = [w for w in task_windows if in_window(usage, w)]
            key = (usage.get("client"), usage.get("event_id"))
            if not hits or key in seen:
                continue
            seen.add(key)
            tokens = response_tokens(usage)
            total += tokens
            responses += 1
            over = [w for w in hits if w["phase"] == "overhead"]
            if over:
                overhead += tokens
                category = over[0].get("category") or "sem_categoria"
                categories[category] = categories.get(category, 0) + tokens
        for category, tokens in categories.items():
            totals_by_category[category] = totals_by_category.get(category, 0) + tokens
        fraction = (overhead / total) if total else None
        versions.append({"tarefa_hash": hashlib.sha256(task.encode()).hexdigest()[:10], "respostas": responses, "tokens_total": total, "tokens_overhead": overhead,
                         "tokens_implementacao_e_demais": total - overhead, "fracao_tokens": fraction,
                         "por_categoria": dict(sorted(categories.items())),
                         "acima_do_limite": fraction is not None and fraction > LIMITE_OVERHEAD})
    return {"limite_fracao": LIMITE_OVERHEAD, "categorias": list(OVERHEAD_CATEGORIES), "por_tarefa": versions,
            "por_categoria": dict(sorted(totals_by_category.items())),
            "metodo": "janelas explícitas de fase; overhead separado de implementação e demais fases"}


def load_trace_module() -> Any:
    """Leitor e validador do trace (registrar-trace.py, ao lado deste script); None se ausente."""
    path = Path(__file__).resolve().parent / "registrar-trace.py"
    if not path.is_file():
        return None
    import importlib.util
    spec = importlib.util.spec_from_file_location("registrar_trace_monitor", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def trace_windows_of(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Janelas por etapa: de iniciar/avancar até o avancar (que grava a etapa deixada) ou concluir seguinte.
    Etapa aberta sem início conhecido (tarefa anterior ao trace) ou fora de ETAPA_FASE não vira janela."""
    out, start = [], None
    for ev in events:
        kind = ev.get("evento")
        if kind == "iniciar":
            start = ev["ts"]
        elif kind in ("avancar", "concluir"):
            phase = ETAPA_FASE.get(ev.get("etapa"))
            if start is not None and phase and ev["ts"] >= start:
                out.append({"task_id": ev["task_id"], "etapa": ev["etapa"], "phase": phase, "start_at": start, "end_at": ev["ts"]})
            start = ev["ts"] if kind == "avancar" else None
    return out


def read_trace_file(folder: int, name: str, limit: int) -> bytes:
    """Lê até `limit` bytes de um arquivo regular com um único vínculo, aberto pelo descritor da pasta sem seguir link.
    O fstat roda no descritor cru, fechado em qualquer recusa (diretório, FIFO, hardlink)."""
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=folder)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise OSError("trace não é arquivo regular com um único vínculo")
        chunks, left = [], limit
        while left > 0:
            chunk = os.read(fd, min(left, 1 << 20))
            if not chunk:
                break
            chunks.append(chunk)
            left -= len(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def ingest_traces(db: sqlite3.Connection, repo: Path, module: Any = None) -> tuple[int, int]:
    """Lê <repo>/.puck/traces/*.jsonl só pelo validador do trace e grava janelas de fase. Devolve (novas, erros).
    Não guarda caminho do repositório nem conteúdo; arquivo inválido é ignorado inteiro e contado como erro."""
    module = module or load_trace_module()
    if module is None:
        return 0, 1
    dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    fds: list[int] = []
    try:
        fds.append(os.open(repo, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC))
        for name in (".puck", "traces"):  # openat sem seguir link: a pasta não troca entre checagem e leitura
            fds.append(os.open(name, dir_flags, dir_fd=fds[-1]))
    except FileNotFoundError:
        for fd in fds:
            os.close(fd)
        return 0, 0
    except OSError:
        for fd in fds:
            os.close(fd)
        return 0, 1
    folder = fds[-1]
    try:
        total = 0

        def nomes():
            nonlocal total
            with os.scandir(folder) as entries:
                for entry in entries:
                    if entry.name.endswith(".jsonl"):
                        total += 1
                        yield entry.name

        # Os LIMITE menores nomes, em ordem: memória limitada e o mesmo subconjunto a cada coleta.
        files = heapq.nsmallest(LIMITE_ARQUIVOS_TRACE, nomes())
        errors = total - len(files)
        added = 0
        now = datetime.now(timezone.utc).isoformat()
        for name in files:
            task = name[:-len(".jsonl")]
            if not module.ID_TAREFA.match(task):
                errors += 1
                continue
            try:
                events = module.interpretar(read_trace_file(folder, name, module.LIMITE_ARQUIVO + 1), task)
            except (module.TraceInvalido, OSError):
                errors += 1
                continue
            for window in trace_windows_of(events):
                added += db.execute("INSERT OR IGNORE INTO trace_windows (task_id,etapa,phase,start_at,end_at,created_at) VALUES (?,?,?,?,?,?)",
                                    (window["task_id"], window["etapa"], window["phase"], window["start_at"], window["end_at"], now)).rowcount
        db.commit()
        return added, errors
    except OSError:
        return 0, 1
    finally:
        for fd in fds:
            os.close(fd)


def trace_index(trace_rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Janelas do trace agrupadas por task_id, para não varrer todas a cada turno."""
    index: dict[str, list[dict[str, Any]]] = {}
    for window in windows_of(trace_rows):
        index.setdefault(window["task_id"], []).append(window)
    return index


def trace_window_of(usage: dict[str, Any], index: dict[str, list[dict[str, Any]]]) -> dict[str, Any] | None:
    """Janela do trace da mesma tarefa que contém o turno; na fronteira, vale a etapa que começa."""
    when, task = parse_dt(usage.get("timestamp")), usage.get("task_id")
    if not when or not task:
        return None
    hits = [w for w in index.get(task, ()) if w["_start"] <= when <= w["_end"]]
    return max(hits, key=lambda w: w["_start"]) if hits else None


def phase_known_report(flow_rows: list[dict[str, Any]], usage_rows: list[dict[str, Any]],
                       trace_rows: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    windows = [w for w in windows_of(flow_rows) if w["phase"] != "entrega"]
    traces = trace_index(trace_rows or [])
    explicit = by_trace = 0
    for usage in usage_rows:
        if any(in_window(usage, w) for w in windows):
            explicit += 1
        elif trace_window_of(usage, traces):
            by_trace += 1
    known = explicit + by_trace
    total = len(usage_rows)
    fraction = (known / total) if total else None
    return {"respostas": total, "com_fase_conhecida": known, "com_fase_explicita": explicit, "com_fase_trace": by_trace,
            "fracao": fraction, "meta": META_FASE_CONHECIDA,
            "abaixo_da_meta": fraction is not None and fraction < META_FASE_CONHECIDA,
            "metodo": "resposta dentro de janela registrada de fase diferente de entrega; sem ela, resposta com o mesmo "
                      "task_id dentro de janela de etapa derivada do trace do fluxo (--traces-repo)"}


def trace_phase_report(trace_rows: list[dict[str, Any]], flow_rows: list[dict[str, Any]],
                       usage_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Respostas e tokens por fase atribuídos só pelo trace (janela explícita prevalece)."""
    windows = [w for w in windows_of(flow_rows) if w["phase"] != "entrega"]
    traces = trace_index(trace_rows)
    by_phase = {phase: {"respostas": 0, "tokens": 0, "por_atividade": {}} for phase in PHASES if phase in ETAPA_FASE.values()}
    for usage in usage_rows:
        if any(in_window(usage, w) for w in windows):
            continue
        hit = trace_window_of(usage, traces)
        if hit:
            by_phase[hit["phase"]]["respostas"] += 1
            by_phase[hit["phase"]]["tokens"] += response_tokens(usage)
            # v1.14.0: etapa × tipo de trabalho; atividade é a categoria dominante da resposta
            atividade = usage.get("activity") if usage.get("activity") in ACTIVITIES else "n/d"
            parte = by_phase[hit["phase"]]["por_atividade"].setdefault(atividade, {"respostas": 0, "tokens": 0})
            parte["respostas"] += 1
            parte["tokens"] += response_tokens(usage)
    return {"janelas": sum(len(w) for w in traces.values()), "por_fase": [{"fase": phase, **vals} for phase, vals in by_phase.items()],
            "metodo": "task_id do turno igual ao do trace e horário dentro da janela da etapa; sem task_id, sem atribuição"}


def json_report(db: sqlite3.Connection, days: int, expected: dict[tuple[str, str], str] | None = None) -> dict[str, Any]:
    report = empty_json_report(days, True)
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    usage_rows: list[dict[str, Any]] = []
    if "usage" in tables:
        columns = {row[1] for row in db.execute("PRAGMA table_info(usage)")}
        task_field = "task_id" if "task_id" in columns else "NULL AS task_id"
        act_fields = [c if c in columns else f"NULL AS {c}" for c in ("activity", *FILE_FIELDS, SHELL_FIELD, READ_FIELD)]
        parent_field = "parent_id" if "parent_id" in columns else "NULL AS parent_id"
        query = f"SELECT client,event_id,session_id,role,model,effort,{task_field},{parent_field},timestamp,{','.join(TOKEN_KEYS)},{','.join(act_fields)} FROM usage WHERE timestamp IS NOT NULL AND timestamp>=?"
        usage_rows = [dict(zip(("client", "event_id", "session_id", "role", "model", "effort", "task_id", "parent_id", "timestamp", *TOKEN_KEYS, "activity", *FILE_FIELDS, SHELL_FIELD, READ_FIELD), row))
                      for row in db.execute(query, (cutoff,))]
        for row in usage_rows:
            row["role"], row["role_inferido"] = resolve_role(row)

    client_usage: dict[str, list[dict[str, Any]]] = {}
    for row in usage_rows:
        client_usage.setdefault(row["client"], []).append(row)
    configs: dict[tuple[str, str, str, str], list[dict[str, Any]]] = {}
    agents: dict[tuple[str, str], list[dict[str, Any]]] = {}
    tasks: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in usage_rows:
        client = row["client"]
        role = row["role"]
        model = safe_name(row.get("model")) or "desconhecido"
        effort = safe_name(row.get("effort")) or "desconhecido"
        configs.setdefault((client, model, effort, role), []).append(row)
        agents.setdefault((client, role), []).append(row)
        tasks.setdefault((client, "identificada" if safe_id(row.get("task_id")) else "desconhecida"), []).append(row)

    for client in sorted(client_usage):
        report["por_atividade"]["por_cliente"].append({"cliente": client, "resumo": activity_summary(client_usage[client]), "atividades": activity_rows(client_usage[client])})
    for (client, role), rows in sorted(agents.items()):
        if role != "desconhecido":
            report["por_atividade"]["por_agente"].append({"cliente": client, "agente": role, "resumo": activity_summary(rows), "atividades": activity_rows(rows)})

    quality_rows: list[dict[str, Any]] = []
    if "quality_events" in tables:
        quality_rows = [dict(zip(("client", "session_id", "task_id", "result", "agent", "tests_passed", "tests_failed", "review"), row))
                        for row in db.execute("SELECT client,session_id,task_id,result,agent,tests_passed,tests_failed,review FROM quality_events WHERE timestamp>=?", (cutoff,))]
    quality_by_agent: dict[tuple[str, str], list[dict[str, Any]]] = {}
    quality_by_task: dict[tuple[str, str], list[dict[str, Any]]] = {}
    quality_by_session: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in quality_rows:
        agent = canonical_name(row.get("agent")) or "desconhecido"
        category = "identificada" if safe_id(row.get("task_id")) else "desconhecida"
        quality_by_agent.setdefault((row["client"], agent), []).append(row)
        quality_by_task.setdefault((row["client"], category), []).append(row)
        if row.get("session_id"):
            quality_by_session.setdefault((row["client"], row["session_id"]), []).append(row)
    for key in set(agents) | set(quality_by_agent):
        client, agent = key
        rows = agents.get(key, [])
        qrows = quality_by_agent.get(key, [])
        report["por_agente"].append({"cliente": client, "agente": agent, "respostas": len(rows), "tokens": token_summary(rows),
            "qualidade": {"amostras": len(qrows), "aceitos": sum(row["result"] == "aceito" for row in qrows)},
            "respostas_inferidas": sum(bool(r.get("role_inferido")) for r in rows),
            "metodo": (MAIN_SESSION_METHOD if rows and all(r.get("role_inferido") for r in rows)
                       else "papel nativo de sessão ou agente explicitamente registrado"
                       + (f"; {sum(bool(r.get('role_inferido')) for r in rows)} respostas {MAIN_SESSION_METHOD}" if any(r.get("role_inferido") for r in rows) else ""))})
    for key, rows in configs.items():
        client, model, effort, role = key
        report["por_config"].append({"cliente": client, "modelo": model, "esforco": effort, "papel": role,
            "respostas": len(rows), "tokens": token_summary(rows), "metodo": "metadados próprios de resposta/turno"})
    for key in set(tasks) | set(quality_by_task):
        client, category = key
        rows, qrows = tasks.get(key, []), quality_by_task.get(key, [])
        task_ids = {safe_id(row.get("task_id")) for row in rows}
        task_ids.update(safe_id(row.get("task_id")) for row in qrows)
        task_ids.discard(None)
        report["por_tarefa"].append({"cliente": client, "categoria": category, "respostas": len(rows),
            "tarefas": len(task_ids),
            "tokens": token_summary(rows), "tokens_aditivos": False,
            "qualidade": {"amostras": len(qrows), "aceito": sum(row["result"] == "aceito" for row in qrows),
                          "retrabalho": sum(row["result"] == "retrabalho" for row in qrows),
                          "bloqueado": sum(row["result"] == "bloqueado" for row in qrows)},
            "metodo": "task_id nativo ou resultado explicitamente registrado; tokens são associação contextual"})

    skill_rows: list[dict[str, Any]] = []
    if "skill_events" in tables:
        skill_columns = {row[1] for row in db.execute("PRAGMA table_info(skill_events)")}
        message_field = "message_id" if "message_id" in skill_columns else "NULL AS message_id"
        skill_rows = [dict(zip(("client", "session_id", "skill", "timestamp", "provenance", "confidence", "message_id"), row))
                      for row in db.execute(f"SELECT client,session_id,skill,timestamp,provenance,confidence,{message_field} FROM skill_events WHERE timestamp IS NOT NULL AND timestamp>=?", (cutoff,))]
    skill_groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in skill_rows:
        name = canonical_skill(row.get("skill"))
        if name:
            skill_groups.setdefault((row["client"], name), []).append(row)
    for (client, skill), rows in skill_groups.items():
        sessions = {row["session_id"] for row in rows if row.get("session_id")}
        associated = [row for row in client_usage.get(client, []) if row.get("session_id") in sessions]
        qrows = [q for session in sessions for q in quality_by_session.get((client, session), [])]
        samples = len(qrows)
        result_counts = {name: sum(q["result"] == name for q in qrows) for name in ("aceito", "retrabalho", "bloqueado")}
        sessions_with_result = sum(bool(quality_by_session.get((client, session))) for session in sessions)
        message_ids = {row["message_id"] for row in rows if row.get("message_id")}
        invoking = [row for row in client_usage.get(client, []) if row.get("event_id") in message_ids]
        report["por_skill"].append({"cliente": client, "skill": skill, "invocacoes": len(rows),
            "respostas_da_invocacao": len(invoking), "tokens_respostas_da_invocacao": token_summary(invoking),
            "sessoes_associadas": len(sessions), "tokens_sessoes_associadas": token_summary(associated),
            "qualidade_sessoes_associadas": {"amostras": samples,
                "aceito": result_counts["aceito"] if samples else None,
                "retrabalho": result_counts["retrabalho"] if samples else None,
                "bloqueado": result_counts["bloqueado"] if samples else None,
                "sessoes_com_resultado": sessions_with_result,
                "sessoes_sem_resultado": len(sessions) - sessions_with_result},
            "tokens_aditivos": False, "proveniencia": sorted({row["provenance"] for row in rows}),
            "confianca": sorted({row["confidence"] for row in rows}),
            "metodo": "tokens da resposta que invocou a skill (message.id da ferramenta Skill) e agregado da sessão; atribuição à skill é contextual"})

    results = {name: sum(row["result"] == name for row in quality_rows) for name in ("aceito", "retrabalho", "bloqueado")}
    n_quality = len(quality_rows)
    passed_values = [row["tests_passed"] for row in quality_rows if row["tests_passed"] is not None]
    failed_values = [row["tests_failed"] for row in quality_rows if row["tests_failed"] is not None]
    test_samples = sum(row["tests_passed"] is not None or row["tests_failed"] is not None for row in quality_rows)
    tests_passed = sum(passed_values) if passed_values else None
    tests_failed = sum(failed_values) if failed_values else None
    test_denominator = (tests_passed or 0) + (tests_failed or 0)
    reviews = {name: sum(row["review"] == name for row in quality_rows) for name in ("aprovada", "reprovada", "nao-informada")}
    report["qualidade"] = {"amostras": n_quality, "resultados": {**results, "amostras": n_quality, "ausentes": 0},
        "taxa_aceite": (results["aceito"] / n_quality) if n_quality else None,
        "testes": {"amostras": test_samples, "ausentes": n_quality - test_samples,
                   "passaram": tests_passed, "falharam": tests_failed,
                   "taxa_passagem": ((tests_passed or 0) / test_denominator) if test_denominator else None},
        "revisao": {"amostras": n_quality, "informadas": n_quality - reviews["nao-informada"],
                    "ausentes": reviews["nao-informada"], **reviews},
        "metodo": "somente_resultados_explicitamente_registrados; taxa_aceite=aceito/amostras"}

    flow_rows: list[dict[str, Any]] = []
    if "flow_events" in tables:
        flow_columns = {row[1] for row in db.execute("PRAGMA table_info(flow_events)")}
        category_field = "category" if "category" in flow_columns else "NULL AS category"
        flow_rows = [dict(zip(("client", "session_id", "task_id", "phase", "start_at", "end_at", "review_rounds", "rework_count", "category"), row))
                     for row in db.execute(f"SELECT client,session_id,task_id,phase,start_at,end_at,review_rounds,rework_count,{category_field} FROM flow_events WHERE created_at>=?", (cutoff,))]
    phases = PHASES
    report["fluxo"]["amostras_fases"] = len(flow_rows)
    report["fluxo"]["por_fase"] = []
    for phase in phases:
        durations = []
        for row in flow_rows:
            if row["phase"] == phase and row["start_at"] and row["end_at"]:
                start = datetime.fromisoformat(row["start_at"])
                end = datetime.fromisoformat(row["end_at"])
                durations.append((end - start).total_seconds())
        report["fluxo"]["por_fase"].append({"fase": phase, "amostras": len(durations),
            "duracao_segundos": {"soma": sum(durations) if durations else None,
                                 "media": (sum(durations) / len(durations)) if durations else None,
                                 "mediana": sorted(durations)[len(durations)//2] if len(durations) % 2 else ((sorted(durations)[len(durations)//2-1] + sorted(durations)[len(durations)//2]) / 2 if durations else None)},
            "metodo": "inicio_fim_explicitos"})
    round_values = [row["review_rounds"] for row in flow_rows if row["review_rounds"] is not None]
    rework_values = [row["rework_count"] for row in flow_rows if row["rework_count"] is not None]
    report["fluxo"]["amostras_rodadas_revisao"] = len(round_values)
    report["fluxo"]["rodadas_revisao"] = {"soma": sum(round_values) if round_values else None,
                                             "media": (sum(round_values) / len(round_values)) if round_values else None,
                                             "metodo": "valor_explicitamente_registrado"}
    report["fluxo"]["amostras_retrabalhos"] = len(rework_values)
    report["fluxo"]["retrabalhos"] = {"soma": sum(rework_values) if rework_values else None,
                                        "media": (sum(rework_values) / len(rework_values)) if rework_values else None,
                                        "metodo": "valor_explicitamente_registrado"}
    deliveries = [row for row in flow_rows if row["phase"] == "entrega" and row["start_at"] and row["end_at"]]
    delivery_associations: list[dict[str, Any]] = []
    methods: set[str] = set()
    for delivery in deliveries:
        selected = []
        for usage in client_usage.get(delivery["client"], []):
            if usage.get("session_id") != delivery["session_id"] or not usage.get("timestamp"):
                continue
            if not (delivery["start_at"] <= usage["timestamp"] <= delivery["end_at"]):
                continue
            task_id = safe_id(usage.get("task_id"))
            if task_id and task_id != delivery["task_id"]:
                continue
            selected.append(usage)
        if selected:
            method = "task_id_nativo" if all(safe_id(row.get("task_id")) == delivery["task_id"] for row in selected) else "janela_explicita_proxy"
            methods.add(method)
            delivery_associations.extend(selected)
    report["fluxo"]["tokens_por_entrega"] = {"amostras": len(deliveries), "respostas_associadas": len(delivery_associations),
        "tokens": token_summary(delivery_associations),
        "metodo": "+".join(sorted(methods)) if methods else "sem_tokens_no_intervalo",
        "tokens_aditivos": False}

    if "collection_runs" in tables:
        for client in ("codex", "claude", "gemini"):
            rows = db.execute("SELECT SUM(processed),SUM(errors) FROM collection_runs WHERE client=? AND timestamp>=?", (client, cutoff)).fetchone()
            report["coleta"]["clientes"][client] = {"eventos": rows[0] or 0, "linhas_invalidas": rows[1] or 0}
    else:
        report["coleta"]["clientes"] = {client: {"eventos": None, "linhas_invalidas": None} for client in ("codex", "claude", "gemini")}
    review_counts: dict[tuple[str, str], int] = {}
    for key, qrows in quality_by_agent.items():
        review_counts[key] = sum(r.get("review") not in (None, "nao-informada") for r in qrows)
    report["por_sessao"], report["modelo_esperado_vs_observado"], report["alertas"] = session_and_model_reports(usage_rows, expected or {}, review_counts)
    report["overhead"] = overhead_report(flow_rows, client_usage)
    trace_rows: list[dict[str, Any]] = []
    if "trace_windows" in tables:
        trace_rows = [dict(zip(("task_id", "etapa", "phase", "start_at", "end_at"), row))
                      for row in db.execute("SELECT task_id,etapa,phase,start_at,end_at FROM trace_windows WHERE end_at>=?", (cutoff,))]
    report["fase_conhecida"] = phase_known_report(flow_rows, usage_rows, trace_rows)
    report["fase_por_trace"] = trace_phase_report(trace_rows, flow_rows, usage_rows)
    for item in report["overhead"]["por_tarefa"]:
        if item["acima_do_limite"]:
            report["alertas"].append({"tipo": "overhead_acima_de_40pct_da_tarefa", "papel": "todos", "tarefa_hash": item["tarefa_hash"],
                                      "valor": f'{round(100 * item["fracao_tokens"], 1)}% dos tokens', "meta": f"<= {round(100 * LIMITE_OVERHEAD)}%"})
    if report["fase_conhecida"]["abaixo_da_meta"]:
        report["alertas"].append({"tipo": "fase_conhecida_abaixo_da_meta", "papel": "todos", "valor": f'{round(100 * report["fase_conhecida"]["fracao"], 1)}% das respostas',
                                  "meta": f">= {round(100 * META_FASE_CONHECIDA)}%"})
    report["limites"] = [
        "Sessão (session_id) não é invocação de subagente: respostas por sessão e sessão longa são proxies de duração e contexto acumulado. Divergência de modelo compara o adaptador atual com o histórico; confira ultima_divergencia.",
        "Nomes de papel e skill são normalizados (prefixo fluxo:, fluxo-, _ e aliases históricos). Resposta sem papel e sem pai é atribuída ao oraculo e marcada como inferida (sessão principal). Metas por tipo: executa (Severino, Jarvis, Mr. Robot, Tyrion, Spock) mede turnos sem escrita por arquivo; revisa e decide medem contexto médio e respostas por revisão/sessão.",
        "Task_id ausente é agrupado como desconhecido; nenhum dado é inferido de prompt ou texto de comando.",
        "Tokens por tarefa e skill são associações contextuais e não aditivas; sessões podem conter várias tarefas ou skills.",
        "Taxa de aceite e revisão refletem apenas resultados explicitamente registrados; não representam assertividade geral nem sucesso inferido por exit code ou merge.",
        "Overhead (infra, gates, avaliação, coordenação; tarefa identificada por hash curto do id, nunca o id) vem de fases registradas com --fase overhead e --categoria; resposta dentro de janela overhead conta uma vez e a fração é de tokens (entrada+saída) das respostas dentro de janelas da mesma tarefa.",
        "Fase conhecida = resposta dentro de janela registrada de fase diferente de entrega (entrega é o padrão de quadro sem --fase e cobre a tarefa inteira); resposta fora de qualquer janela é fase desconhecida.",
        "Duração de fase exige início e fim explícitos; não representa lead time nem inclui ociosidade inferida.",
        "Skills Codex são detectadas heurísticamente por caminhos SKILL.md; chamadas sem ID de turno/thread próprio são descartadas.",
        "A primeira coleta ignora arquivos com mtime anterior à janela; uso recente em arquivo antigo pode não aparecer.",
        *ATIVIDADE_RESSALVAS]
    return report


def register_result(db: sqlite3.Connection, args: argparse.Namespace) -> bool:
    canonical = {"client": args.cliente, "session": args.sessao, "task": args.tarefa,
                 "result": args.resultado, "agent": args.agente, "tests_passed": args.testes_passaram,
                 "tests_failed": args.testes_falharam, "review": args.revisao}
    evidence = args.evidencia_id or json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    evidence_hash = hashlib.sha256(evidence.encode("utf-8")).hexdigest()
    before = db.total_changes
    db.execute("""INSERT OR IGNORE INTO quality_events
      (client,session_id,task_id,result,evidence_hash,agent,tests_passed,tests_failed,review,timestamp)
      VALUES (?,?,?,?,?,?,?,?,?,?)""", (args.cliente, args.sessao, args.tarefa, args.resultado,
      evidence_hash, args.agente, args.testes_passaram, args.testes_falharam, args.revisao,
      datetime.now(timezone.utc).isoformat()))
    db.commit()
    return db.total_changes > before


def parse_utc_time(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("horário deve ser ISO 8601 com timezone UTC") from exc
    if dt.tzinfo is None or dt.utcoffset() != timedelta(0):
        raise ValueError("horário deve incluir Z ou offset UTC +00:00")
    return dt.astimezone(timezone.utc).isoformat()


def register_flow(db: sqlite3.Connection, args: argparse.Namespace,
                  start_at: str | None, end_at: str | None) -> bool:
    canonical = {"client": args.cliente, "session": args.sessao, "task": args.tarefa,
                 "phase": args.fase, "start": start_at, "end": end_at,
                 "review_rounds": args.rodadas_revisao, "reworks": args.retrabalhos,
                 "category": args.categoria, "duration": args.duracao_segundos}
    evidence = args.evidencia_id or json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    evidence_hash = hashlib.sha256(evidence.encode("utf-8")).hexdigest()
    before = db.total_changes
    db.execute("""INSERT OR IGNORE INTO flow_events
      (client,session_id,task_id,phase,start_at,end_at,review_rounds,rework_count,evidence_hash,created_at,category,duration_seconds)
      VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", (args.cliente, args.sessao, args.tarefa, args.fase, start_at, end_at,
      args.rodadas_revisao, args.retrabalhos, evidence_hash, datetime.now(timezone.utc).isoformat(),
      args.categoria, args.duracao_segundos))
    db.commit()
    return db.total_changes > before


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def backup_db(source: Path, directory: Path) -> int:
    """Cópia consistente (sqlite3 backup API, segura com o banco em uso), 0600, com `<arquivo>.sha256`."""
    if not source.is_file():
        print(f"Banco de origem ausente: {source}", file=sys.stderr)
        return 1
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target = directory / f"usage-{stamp}.sqlite3"
    fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    src = dst = None
    try:
        src = sqlite3.connect(f"file:{source}?mode=ro", uri=True, timeout=30)
        dst = sqlite3.connect(target)
        src.backup(dst)
        dst.commit()
    except sqlite3.Error as exc:
        for conexao in (dst, src):
            if conexao is not None:
                conexao.close()
        target.unlink(missing_ok=True)
        print(f"Falha no backup: {exc}", file=sys.stderr)
        return 1
    dst.close()
    src.close()
    os.chmod(target, 0o600)
    digest = sha256_file(target)
    sidecar = target.with_name(target.name + ".sha256")
    fd = os.open(sidecar, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(f"{digest}  {target.name}\n")
    print(f"Backup gravado: {target} (sha256 {digest})")
    return 0


def verify_backup(path: Path) -> int:
    """Confere o hash gravado e o integrity_check; retorna 0 só se ambos passarem."""
    sidecar = path.with_name(path.name + ".sha256")
    if not path.is_file() or not sidecar.is_file():
        print("Backup ou arquivo .sha256 ausente.", file=sys.stderr)
        return 1
    parts = sidecar.read_text(encoding="utf-8").split()
    expected = parts[0] if parts else ""
    actual = sha256_file(path)
    if actual != expected:
        print(f"Hash divergente: esperado {expected}, obtido {actual}.", file=sys.stderr)
        return 1
    try:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
        try:
            result = db.execute("PRAGMA integrity_check").fetchall()
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            db.close()
    except sqlite3.Error as exc:
        print(f"Backup não abre como SQLite: {exc}", file=sys.stderr)
        return 1
    if result != [("ok",)]:
        print(f"integrity_check falhou: {result[:3]}", file=sys.stderr)
        return 1
    print(f"Backup verificado: hash confere e integrity_check ok ({len(tables)} tabelas).")
    return 0


def main(argv: list[str] | None = None) -> int:
    state = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "puck/tokens"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex-dir", type=Path, default=Path.home() / ".codex/sessions")
    parser.add_argument("--claude-dir", type=Path, default=Path.home() / ".claude/projects")
    parser.add_argument("--gemini-dir", type=Path, default=Path.home() / ".gemini/tmp",
                        help="sessões do Gemini CLI (v1.14.0; formato baseado em chatRecordingTypes.ts, pendente de smoke real)")
    parser.add_argument("--db", type=Path, default=state / "usage.sqlite3")
    parser.add_argument("--dias", type=int, default=7)
    parser.add_argument("--agentes-claude", type=Path, default=Path.home() / ".claude/agents", help="adaptadores Claude (modelo configurado)")
    parser.add_argument("--agentes-codex", type=Path, default=Path.home() / ".codex/agents", help="adaptadores Codex (modelo configurado)")
    parser.add_argument("--traces-repo", type=Path, action="append", default=[], metavar="RAIZ",
                        help="raiz de repositório ativado; na coleta, deriva janelas de fase do trace do fluxo (repetível)")
    parser.add_argument("--somente-relatorio", action="store_true")
    parser.add_argument("--reprocessar", action="store_true", help="reler os logs preservando métricas e enriquecendo metadados")
    parser.add_argument("--json", action="store_true", help="emitir relatório agregado JSON; requer --somente-relatorio")
    parser.add_argument("--registrar-resultado", action="store_true", help="registrar somente um resultado explicitamente informado; não varre logs")
    parser.add_argument("--registrar-fluxo", action="store_true", help="registrar somente uma fase explícita do fluxo; não varre logs")
    parser.add_argument("--cliente", choices=("codex", "claude", "gemini"))
    parser.add_argument("--sessao")
    parser.add_argument("--tarefa")
    parser.add_argument("--resultado", choices=("aceito", "retrabalho", "bloqueado"))
    parser.add_argument("--testes-passaram", type=int)
    parser.add_argument("--testes-falharam", type=int)
    parser.add_argument("--revisao", choices=("aprovada", "reprovada", "nao-informada"), default="nao-informada")
    parser.add_argument("--agente", help="slug explícito do agente responsável")
    parser.add_argument("--evidencia-id", help="slug/hash identificador sem conteúdo; opcional")
    parser.add_argument("--fase", choices=PHASES)
    parser.add_argument("--categoria", choices=OVERHEAD_CATEGORIES, help="categoria do overhead; obrigatória (e só aceita) com --fase overhead")
    parser.add_argument("--duracao-segundos", type=int, help="duração da fase; deve coincidir com --fim - --inicio")
    parser.add_argument("--backup", type=Path, metavar="DIR", help="copia consistente do banco para DIR (0600) com sha256 gravado; não coleta")
    parser.add_argument("--verificar-backup", type=Path, metavar="ARQUIVO", help="confere hash e integrity_check de um backup; não altera nada")
    parser.add_argument("--inicio", help="início explícito ISO 8601 UTC")
    parser.add_argument("--fim", help="fim explícito ISO 8601 UTC")
    parser.add_argument("--rodadas-revisao", type=int)
    parser.add_argument("--retrabalhos", type=int)
    args = parser.parse_args(argv)
    if args.dias < 1:
        parser.error("--dias deve ser positivo")
    if args.backup or args.verificar_backup:
        if args.backup and args.verificar_backup:
            parser.error("escolha entre --backup e --verificar-backup")
        if (args.somente_relatorio or args.reprocessar or args.json or args.registrar_resultado or args.registrar_fluxo):
            parser.error("--backup/--verificar-backup não podem ser combinados com relatório, coleta ou registro")
        return backup_db(args.db, args.backup) if args.backup else verify_backup(args.verificar_backup)
    if args.somente_relatorio and args.reprocessar:
        parser.error("--reprocessar não pode ser usado com --somente-relatorio")
    if args.traces_repo and (args.somente_relatorio or args.registrar_resultado or args.registrar_fluxo):
        parser.error("--traces-repo só vale na coleta")
    if args.json and not args.somente_relatorio:
        parser.error("--json requer --somente-relatorio")
    if args.registrar_resultado and args.registrar_fluxo:
        parser.error("escolha entre --registrar-resultado e --registrar-fluxo")
    register_fields = (args.cliente, args.sessao, args.tarefa, args.resultado, args.agente, args.evidencia_id,
                       args.testes_passaram, args.testes_falharam)
    if args.registrar_resultado:
        if args.somente_relatorio or args.reprocessar or args.json:
            parser.error("--registrar-resultado não pode ser combinado com relatório, JSON ou reprocessamento")
        if not all((args.cliente, args.sessao, args.tarefa, args.resultado)):
            parser.error("registro exige --cliente, --sessao, --tarefa e --resultado")
        if not safe_id(args.sessao) or not safe_id(args.tarefa) or (args.agente is not None and not safe_name(args.agente)):
            parser.error("sessão, tarefa e agente devem ser IDs/slugs permitidos; texto livre é rejeitado")
        if args.evidencia_id is not None and not safe_id(args.evidencia_id):
            parser.error("--evidencia-id deve ser slug/hash sem conteúdo")
        if any(n is not None and n < 0 for n in (args.testes_passaram, args.testes_falharam)):
            parser.error("contagens de testes não podem ser negativas")
        if any(value is not None for value in (args.fase, args.inicio, args.fim, args.rodadas_revisao, args.retrabalhos, args.categoria, args.duracao_segundos)):
            parser.error("campos de fase exigem --registrar-fluxo")
    elif args.registrar_fluxo:
        if args.somente_relatorio or args.reprocessar or args.json:
            parser.error("--registrar-fluxo não pode ser combinado com relatório, JSON ou reprocessamento")
        if not all((args.cliente, args.sessao, args.tarefa, args.fase)):
            parser.error("registro de fluxo exige --cliente, --sessao, --tarefa e --fase")
        if not safe_id(args.sessao) or not safe_id(args.tarefa):
            parser.error("sessão e tarefa devem ser IDs permitidos; texto livre é rejeitado")
        if args.evidencia_id is not None and not safe_id(args.evidencia_id):
            parser.error("--evidencia-id deve ser slug/hash sem conteúdo")
        if args.agente is not None or args.resultado or args.testes_passaram is not None or args.testes_falharam is not None or args.revisao != "nao-informada":
            parser.error("campos de qualidade/agente não são aceitos no registro de fluxo")
        if (args.inicio is None) != (args.fim is None):
            parser.error("--inicio e --fim devem ser informados juntos")
        if any(n is not None and n < 0 for n in (args.rodadas_revisao, args.retrabalhos, args.duracao_segundos)):
            parser.error("rodadas de revisão, retrabalhos e duração não podem ser negativos")
        if args.fase == "overhead" and not args.categoria:
            parser.error(f"--fase overhead exige --categoria ({'|'.join(OVERHEAD_CATEGORIES)})")
        if args.categoria and args.fase != "overhead":
            parser.error("--categoria só é aceita com --fase overhead")
        if args.duracao_segundos is not None and args.inicio is None:
            parser.error("--duracao-segundos exige --inicio e --fim")
        try:
            start_at, end_at = parse_utc_time(args.inicio), parse_utc_time(args.fim)
        except ValueError as exc:
            parser.error(str(exc))
        if start_at and end_at and datetime.fromisoformat(end_at) < datetime.fromisoformat(start_at):
            parser.error("--fim deve ser igual ou posterior a --inicio")
        if end_at and datetime.fromisoformat(end_at) > datetime.now(timezone.utc):
            parser.error("--fim não pode estar no futuro")
        if args.duracao_segundos is not None and start_at and end_at and abs(
                args.duracao_segundos - (datetime.fromisoformat(end_at) - datetime.fromisoformat(start_at)).total_seconds()) > MAX_DURATION_SKEW:
            parser.error("--duracao-segundos diverge de --fim - --inicio")
    elif any(value is not None for value in register_fields) or args.revisao != "nao-informada":
        parser.error("campos de resultado exigem --registrar-resultado")
    elif any(value is not None for value in (args.fase, args.inicio, args.fim, args.rodadas_revisao, args.retrabalhos, args.categoria, args.duracao_segundos)):
        parser.error("campos de fase exigem --registrar-fluxo")
    if args.somente_relatorio:
        if not args.db.exists():
            if args.json:
                print(json.dumps(empty_json_report(args.dias, False), ensure_ascii=False, sort_keys=True))
                return 0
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
        if args.registrar_resultado:
            added = register_result(db, args)
            print("Resultado registrado." if added else "Resultado já registrado; nenhuma duplicata criada.")
            return 0
        if args.registrar_fluxo:
            added = register_flow(db, args, start_at, end_at)
            print("Fase de fluxo registrada." if added else "Fase já registrada; nenhuma duplicata criada.")
            return 0
        stats = []
        if not args.somente_relatorio:
            for client, root in (("codex", args.codex_dir), ("claude", args.claude_dir)):
                count, errors = ingest(db, client, root, args.dias, args.reprocessar)
                db.execute("INSERT INTO collection_runs (client,timestamp,processed,errors) VALUES (?,?,?,?)",
                           (client, datetime.now(timezone.utc).isoformat(), count, errors))
                db.commit()
                stats.append(f"{client}: {count} registros processados, {errors} linhas inválidas")
            count, errors = ingest_gemini(db, args.gemini_dir)
            db.execute("INSERT INTO collection_runs (client,timestamp,processed,errors) VALUES (?,?,?,?)",
                       ("gemini", datetime.now(timezone.utc).isoformat(), count, errors))
            db.commit()
            stats.append(f"gemini: {count} registros processados, {errors} linhas inválidas")
            if args.traces_repo:
                module = load_trace_module()
                added = errors = 0
                for repo in args.traces_repo:
                    novas, erros = ingest_traces(db, repo, module)
                    added, errors = added + novas, errors + erros
                stats.append(f"traces: {added} janelas novas, {errors} arquivos ignorados")
        if stats:
            print("Coleta: " + "; ".join(stats), file=sys.stderr)
        if args.json:
            print(json.dumps(json_report(db, args.dias, expected_models(args.agentes_claude, args.agentes_codex)), ensure_ascii=False, sort_keys=True))
        else:
          try:
            print(summarize(db, args.dias))
          except sqlite3.Error:
            print("Nenhum dado disponível no banco local.")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
