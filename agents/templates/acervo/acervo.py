#!/usr/bin/env python3
"""Leitor somente leitura para snapshots imutáveis do acervo externo.

Adaptado de scripts/acervo.py do Puck IA, revisão 101ca1d.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import selectors
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unicodedata

MAX_LOCK = 256 * 1024
MAX_FILE = 1024 * 1024
MAX_TOTAL = 16 * 1024 * 1024
COMMAND_TIMEOUT = 5
RUN_TIMEOUT = 12
MAX_BATCH_RECORDS = 4096
SHA_RE = re.compile(r"[0-9a-f]{64}\Z")
COMMIT_RE = re.compile(r"[0-9a-f]{40}\Z")
SOURCE_RE = COMMIT_RE
REPOSITORY = "https://github.com/mclovin137/puck-ia.git"
BRANCH = "backup/conhecimento-puck-ia"
INDEX_BY_SCHEMA = {1: "Projetos/puck-ia/Indice.md", 2: "00 - Puck IA.md", 3: "00 - Puck.md"}
GITHUB_REPOSITORY = re.compile(r"https://github\.com/[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}\.git\Z")
MAX_QUERY = 200
MAX_SNIPPET = 200
MAX_LINES_PER_DOC = 3
DEFAULT_LIMIT = 10
MAX_LIMIT = 50
HEADING_RE = re.compile(r"(#{1,6})[ \t]+(.*)\Z")
MAX_HEADING_LINE = 1000
FENCE_RE = re.compile(r"[ ]{0,3}(`{3,}|~{3,})")
CONTROL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u061c\u200b-\u200f\u2028-\u202e\u2060-\u2069\ufeff]")


class AcervoError(Exception):
    """Falha segura e legível na validação ou leitura do acervo."""


class ConsultaError(AcervoError):
    """Consulta válida sobre acervo íntegro, mas sem resultado utilizável."""


def _relative_path(value, field):
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value or ":" in value:
        raise AcervoError(f"caminho inválido em {field}")
    if any(ord(char) < 32 or ord(char) == 127 or ord(char) in {0x200E, 0x200F, 0x202A, 0x202B,
              0x202C, 0x202D, 0x202E, 0x2066, 0x2067, 0x2068, 0x2069} for char in value):
        raise AcervoError(f"caminho contém caractere de controle em {field}")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in ("", ".", "..") for part in value.split("/")):
        raise AcervoError(f"caminho inválido em {field}")
    return value


def _sha(value, field):
    if not isinstance(value, str) or not SHA_RE.fullmatch(value):
        raise AcervoError(f"SHA-256 inválido em {field}")
    return value


def _json_no_duplicates(raw):
    def object_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise AcervoError("chave JSON duplicada")
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=object_pairs)


def ler_lock(raw, *, repositorio_acervo=None):
    if len(raw) > MAX_LOCK:
        raise AcervoError("lock .acervo.json excede o limite de 256 KiB")
    try:
        data = _json_no_duplicates(raw)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise AcervoError("lock .acervo.json não contém JSON válido") from exc
    if (not isinstance(data, dict) or type(data.get("schema")) is not int
            or data.get("schema") not in INDEX_BY_SCHEMA):
        raise AcervoError("schema do lock .acervo.json inválido")
    schema = data["schema"]
    if set(data) != {"schema", "repository", "branch", "commit", "source_commit", "manifesto", "index", "documents"}:
        raise AcervoError(f"campos do lock .acervo.json não correspondem ao schema {schema}")
    if schema == 3:
        if not isinstance(repositorio_acervo, str) or not GITHUB_REPOSITORY.fullmatch(repositorio_acervo):
            raise AcervoError("informe a origem HTTPS do acervo no GitHub com --repositorio-acervo")
        repository, branch = repositorio_acervo, "main"
    else:
        if repositorio_acervo is not None and repositorio_acervo != REPOSITORY:
            raise AcervoError("origem explícita não corresponde à origem legada")
        repository, branch = REPOSITORY, BRANCH
    if data["repository"] != repository or data["branch"] != branch:
        raise AcervoError("origem ou branch do lock não corresponde ao acervo aprovado")
    if not isinstance(data.get("commit"), str) or not COMMIT_RE.fullmatch(data["commit"]):
        raise AcervoError("commit do acervo deve ser SHA Git completo de 40 caracteres")
    if not isinstance(data.get("source_commit"), str) or not SOURCE_RE.fullmatch(data["source_commit"]):
        raise AcervoError("source_commit deve ser SHA Git completo de 40 caracteres")
    for key in ("manifesto", "index"):
        entry = data.get(key)
        if not isinstance(entry, dict) or set(entry) != {"path", "sha256"}:
            raise AcervoError(f"entrada {key} inválida no lock")
        _relative_path(entry.get("path"), f"{key}.path")
        _sha(entry.get("sha256"), f"{key}.sha256")
    if data["manifesto"]["path"] != "manifesto.json":
        raise AcervoError("manifesto deve estar em manifesto.json")
    expected_index = INDEX_BY_SCHEMA[schema]
    if data["index"]["path"] != expected_index:
        raise AcervoError(f"índice deve estar em {expected_index}")
    docs = data.get("documents")
    if not isinstance(docs, list) or not 1 <= len(docs) <= MAX_BATCH_RECORDS - 2:
        raise AcervoError("quantidade de documentos inválida no lock")
    originals = set()
    vault_paths = set()
    for index, doc in enumerate(docs):
        if not isinstance(doc, dict) or set(doc) != {"source_path", "vault_path", "sha256"}:
            raise AcervoError(f"documento {index} inválido no lock")
        source = _relative_path(doc.get("source_path"), f"documents[{index}].source_path")
        path = _relative_path(doc.get("vault_path"), f"documents[{index}].vault_path")
        if not _approved_vault_path(path, schema):
            raise AcervoError(f"vault_path fora da área autorizada em documents[{index}]")
        _sha(doc.get("sha256"), f"documents[{index}].sha256")
        if source in originals or (schema == 1 and path in vault_paths):
            raise AcervoError("source_path duplicado ou destino duplicado no schema 1")
        originals.add(source)
        vault_paths.add(path)
    return data


def _approved_vault_path(path, schema):
    if schema == 1:
        return path.startswith("Documentos/puck-ia/")
    if schema == 3:
        return path.startswith(("Engenharia/", "Caderno/"))
    roots = ("Projeto/", "Arquitetura/", "Engenharia/", "Caderno/", "Operacao/",
             ".acervo/referencias-do-codigo/")
    return path == "00 - Puck IA.md" or path.startswith(roots)


def _absolute_vault_path(value, source):
    if (not isinstance(value, str) or not value or "\x00" in value
            or any(ord(char) < 32 or ord(char) == 127 for char in value)):
        raise AcervoError(f"caminho inválido em {source}")
    path = Path(value)
    if not path.is_absolute() or ".." in path.parts:
        raise AcervoError(f"caminho deve ser absoluto e sem traversal em {source}")
    return path


def _git_env():
    env = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL") if key in os.environ}
    env.update({"HOME": "/nonexistent", "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_GLOBAL": os.devnull, "GIT_NO_REPLACE_OBJECTS": "1",
                "GIT_ATTR_NOSYSTEM": "1", "GIT_OPTIONAL_LOCKS": "0", "GIT_ALLOW_PROTOCOL": "",
                "GIT_NO_LAZY_FETCH": "1"})
    return env


def _git(vault, args, deadline):
    cmd = ["git", "--no-pager", "-C", str(vault), "-c", "core.hooksPath=/dev/null",
           "-c", "core.fsmonitor=false", *args]
    return _bounded_process(cmd, deadline, error="Git indisponível ou excedeu o tempo limite ao consultar o snapshot")


def _bounded_process(cmd, deadline, *, input_data=None, limit=MAX_TOTAL,
                     error="Git indisponível ou excedeu o tempo limite ao consultar o snapshot"):
    started = time.monotonic()
    command_deadline = min(deadline, started + COMMAND_TIMEOUT)
    if started >= command_deadline:
        raise AcervoError("tempo limite total da validação do acervo excedido")
    input_stream = None
    process = None
    try:
        if input_data is not None:
            input_stream = tempfile.TemporaryFile()
            input_stream.write(input_data)
            input_stream.seek(0)
        process = subprocess.Popen(
            cmd, stdin=input_stream if input_stream is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=_git_env(), bufsize=0,
            start_new_session=True,
        )
        output = bytearray()
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while selector.get_map():
                remaining = command_deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(cmd, COMMAND_TIMEOUT)
                for key, _ in selector.select(remaining):
                    chunk = os.read(key.fd, min(65536, limit + 1 - len(output)))
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    if len(output) + len(chunk) > limit:
                        raise AcervoError("saída Git excedeu o limite de 16 MiB")
                    output.extend(chunk)
        if process.wait(timeout=max(0.0, command_deadline - time.monotonic())):
            raise AcervoError("Git recusou a operação")
        return bytes(output)
    except AcervoError:
        if process is not None and process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
        raise
    except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
        if process is not None and process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
        raise AcervoError(error) from exc
    finally:
        if process is not None and process.stdout is not None:
            process.stdout.close()
        if input_stream is not None:
            input_stream.close()


def _git_batch_blobs(vault, commit, paths, deadline):
    """Lê os blobs autorizados com uma árvore e um protocolo cat-file em lote."""
    pathspecs = []
    for path in paths:
        _relative_path(path, "caminho Git")
        pathspecs.append(f":(literal){path}")
    tree = _git(vault, ["ls-tree", "-rz", "-r", commit, "--", *pathspecs], deadline)
    entries = {}
    for record in tree.split(b"\0"):
        if not record:
            continue
        try:
            metadata, raw_path = record.split(b"\t", 1)
            mode, kind, oid = metadata.decode("ascii", "strict").split()
            name = raw_path.decode("utf-8", "strict")
        except (UnicodeDecodeError, ValueError) as exc:
            raise AcervoError("árvore Git contém entrada inválida") from exc
        if not COMMIT_RE.fullmatch(oid):
            raise AcervoError("árvore Git contém identificador de blob inválido")
        if name in entries:
            raise AcervoError("árvore Git contém caminho duplicado")
        entries[name] = (mode, kind, oid)
        if len(entries) > MAX_BATCH_RECORDS:
            raise AcervoError("árvore Git excede o limite de entradas")
    selected = {}
    total_size = 0
    for path in paths:
        entry = entries.get(path)
        if entry is None or entry[:2] not in {("100644", "blob"), ("100755", "blob")}:
            raise AcervoError("caminho ausente, ambíguo ou symlink no snapshot Git")
        selected[path] = entry[2]
    if time.monotonic() >= deadline:
        raise AcervoError("tempo limite total da validação do acervo excedido")
    specs = b"".join(oid.encode("ascii") + b"\n" for oid in selected.values())
    output = _bounded_process(
        ["git", "--no-pager", "-C", str(vault), "-c", "core.hooksPath=/dev/null",
         "-c", "core.fsmonitor=false", "cat-file", "--batch"], deadline,
        input_data=specs, limit=MAX_TOTAL,
        error="Git indisponível ou excedeu o tempo limite ao ler blobs",
    )
    cursor = 0
    content = {}
    for path, oid in selected.items():
        header_end = output.find(b"\n", cursor)
        if header_end < 0:
            raise AcervoError("resposta cat-file incompleta")
        header = output[cursor:header_end].split()
        if len(header) != 3 or header[0].decode("ascii", "ignore") != oid or header[1] != b"blob":
            raise AcervoError("resposta cat-file diverge do objeto validado")
        try:
            returned_size = int(header[2])
        except ValueError as exc:
            raise AcervoError("cat-file retornou tamanho inválido") from exc
        if returned_size < 0 or returned_size > MAX_FILE:
            raise AcervoError(f"arquivo do acervo excede o limite de {MAX_FILE} bytes")
        total_size += returned_size
        if total_size > MAX_TOTAL:
            raise AcervoError(f"acervo excede o limite total de {MAX_TOTAL} bytes")
        size = returned_size
        start = header_end + 1
        end = start + size
        if end >= len(output) or output[end:end + 1] != b"\n":
            raise AcervoError("conteúdo cat-file incompleto")
        content[path] = output[start:end]
        cursor = end + 1
    if cursor != len(output):
        raise AcervoError("cat-file retornou saída excedente")
    return content


def _normalize(text):
    """Minúsculas sem acento, para busca e títulos tolerantes."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _clean(text, limit=MAX_SNIPPET):
    """Remove controles de terminal e limita o trecho exibido."""
    text = CONTROL_RE.sub(" ", text).strip()
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _heading_title(raw):
    """Remove a sequência de fechamento '#' sem regex com retrocesso."""
    title = raw.rstrip(" \t")
    bare = title.rstrip("#")
    if bare != title and (not bare or bare[-1] in " \t"):
        title = bare.rstrip(" \t")
    return title.strip()


def _headings(lines):
    """Lista (linha, nível, título) ignorando cercas de código."""
    found = []
    fence = None
    for number, line in enumerate(lines):
        marker = FENCE_RE.match(line)
        if marker:
            token = marker.group(1)
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
            continue
        if fence is None and len(line) <= MAX_HEADING_LINE:
            match = HEADING_RE.match(line)
            title = _heading_title(match.group(2)) if match else ""
            if title:
                found.append((number, len(match.group(1)), title))
    return found


def _section(text, title):
    lines = text.split("\n")
    headings = _headings(lines)
    wanted = _normalize(title.strip())
    if not wanted:
        raise ConsultaError("título de seção vazio")
    exact = [item for item in headings if _normalize(item[2]) == wanted]
    matches = exact or [item for item in headings if wanted in _normalize(item[2])]
    if not matches:
        raise ConsultaError("seção não encontrada; use --sumario para listar os títulos")
    if len(matches) > 1:
        names = "; ".join(_clean(item[2], 80) for item in matches[:5])
        raise ConsultaError(f"título ambíguo ({len(matches)} seções): {names}")
    start, level, _ = matches[0]
    end = next((n for n, lvl, _ in headings if n > start and lvl <= level), len(lines))
    return "\n".join(lines[start:end]).rstrip("\n") + "\n"


def _summary(text):
    lines = text.split("\n")
    return "".join(f"{'  ' * (level - 1)}- {_clean(title, 120)}\n" for _, level, title in _headings(lines))


def _search(lock, content, query, limit):
    terms = [_normalize(term) for term in query.split()]
    terms = [term for term in terms if term]
    if not terms or len(query) > MAX_QUERY:
        raise ConsultaError(f"consulta deve ter de 1 a {MAX_QUERY} caracteres")
    targets = {"indice": lock["index"]["path"]}
    vistos = {lock["index"]["path"]}
    for doc in lock["documents"]:
        name = doc["source_path"] if lock["schema"] == 1 else doc["vault_path"]
        if doc["vault_path"] not in vistos:
            targets[name] = doc["vault_path"]
            vistos.add(doc["vault_path"])
    results = []
    for name, path in targets.items():
        text = content[path].decode("utf-8")
        normalized = _normalize(text)
        if not all(term in normalized for term in terms):
            continue
        score = sum(normalized.count(term) for term in terms)
        lines = text.split("\n")
        heading_at = {n: title for n, _, title in _headings(lines)}
        current = ""
        hits = []
        for number, line in enumerate(lines):
            if number in heading_at:
                current = heading_at[number]
            folded = _normalize(line)
            if any(term in folded for term in terms):
                hits.append((sum(term in folded for term in terms), number, current, line))
        hits.sort(key=lambda item: (-item[0], item[1]))
        results.append((score, name, hits[:MAX_LINES_PER_DOC]))
    results.sort(key=lambda item: (-item[0], item[1]))
    out = [f"{len(results)} documento(s) com todos os termos; exibindo {min(len(results), limit)}."]
    for score, name, hits in results[:limit]:
        out.append(f"\n{name} ({score} ocorrência(s))")
        for _, number, section, line in sorted(hits, key=lambda item: item[1]):
            where = f" [{_clean(section, 60)}]" if section else ""
            out.append(f"  {number + 1}{where}: {_clean(line)}")
    if results:
        out.append('\nMantenha a configuração da consulta e use ler "<documento>" --secao "<título>".')
    return "\n".join(out) + "\n"


def ler_snapshot(lock, vault):
    deadline = time.monotonic() + RUN_TIMEOUT
    vault = _absolute_vault_path(os.fspath(vault), "vault")
    if vault.is_symlink() or not vault.is_dir():
        raise AcervoError(f"acervo indisponível em {vault}; restaure o checkout local validado explicitamente")
    vault = vault.resolve(strict=True)
    actual = _git(vault, ["rev-parse", "--verify", f"{lock['commit']}^{{commit}}"], deadline).decode("ascii", "strict").strip()
    if actual != lock["commit"]:
        raise AcervoError("commit resolvido não corresponde ao SHA imutável do lock")
    total = 0
    content = {}
    entries = [lock["manifesto"], lock["index"], *lock["documents"]]
    paths = list(dict.fromkeys(entry.get("path", entry.get("vault_path")) for entry in entries))
    content = _git_batch_blobs(vault, lock["commit"], paths, deadline)
    counted = set()
    for entry in entries:
        path = entry.get("path", entry.get("vault_path"))
        data = content[path]
        if path not in counted:
            total += len(data)
            counted.add(path)
            if total > MAX_TOTAL:
                raise AcervoError(f"acervo excede o limite total de {MAX_TOTAL} bytes")
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise AcervoError(f"SHA-256 divergente para {path}")
    try:
        manifest = _json_no_duplicates(content[lock["manifesto"]["path"]])
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AcervoError("manifesto.json não contém JSON válido") from exc
    if not isinstance(manifest, (dict, list)):
        raise AcervoError("manifesto.json deve conter objeto ou lista JSON")
    if (not isinstance(manifest, dict) or manifest.get("schema") != lock["schema"]
            or manifest.get("source_commit") != lock["source_commit"]
            or not isinstance(manifest.get("canonical_documents"), list)):
        raise AcervoError("manifesto não corresponde ao schema ou source_commit do lock")
    manifest_docs = {}
    for index, item in enumerate(manifest["canonical_documents"]):
        if not isinstance(item, dict) or set(item) != {"source_path", "vault_path", "sha256"}:
            raise AcervoError(f"documento {index} inválido no manifesto")
        source = _relative_path(item["source_path"], f"manifesto.canonical_documents[{index}].source_path")
        path = _relative_path(item["vault_path"], f"manifesto.canonical_documents[{index}].vault_path")
        digest = _sha(item["sha256"], f"manifesto.canonical_documents[{index}].sha256")
        if source in manifest_docs:
            raise AcervoError("source_path duplicado no manifesto")
        if not _approved_vault_path(path, lock["schema"]):
            raise AcervoError(f"vault_path fora da área autorizada no manifesto[{index}]")
        manifest_docs[source] = (path, digest)
    locked_docs = {item["source_path"]: (item["vault_path"], item["sha256"]) for item in lock["documents"]}
    if manifest_docs != locked_docs:
        raise AcervoError("documentos canônicos do manifesto divergem do lock")
    try:
        content[lock["index"]["path"]].decode("utf-8")
        for doc in lock["documents"]:
            content[doc["vault_path"]].decode("utf-8")
    except UnicodeDecodeError as exc:
        raise AcervoError("índice ou documento não está codificado em UTF-8") from exc
    return content


def ler(lock, content, caminho, *, sumario=False, secao=None):
    if caminho == "indice":
        path = lock["index"]["path"]
    else:
        doc = next((item for item in lock["documents"] if item["source_path"] == caminho), None)
        if doc is None and lock["schema"] != 1:
            doc = next((item for item in lock["documents"] if item["vault_path"] == caminho), None)
        if doc is None:
            raise AcervoError("caminho não consta no lock")
        path = doc["vault_path"]
    texto = content[path].decode("utf-8")
    if sumario:
        return _summary(texto)
    if secao is not None:
        return _section(texto, secao)
    return texto


def buscar(lock, content, consulta, limite=DEFAULT_LIMIT):
    return _search(lock, content, consulta, limite)


def _limit(value):
    try:
        number = int(value)
    except ValueError:
        number = 0
    if not 1 <= number <= MAX_LIMIT:
        raise argparse.ArgumentTypeError(f"use um inteiro de 1 a {MAX_LIMIT}")
    return number


def _read_lock_file(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as arquivo:
        if not stat.S_ISREG(os.fstat(arquivo.fileno()).st_mode):
            raise AcervoError("lock deve ser um arquivo regular")
        return arquivo.read(MAX_LOCK + 1)


def _global_selection():
    try:
        raw = _read_lock_file(Path(".acervo.json"))
    except FileNotFoundError:
        fields = ("PUCK_ACERVO_GLOBAL_LOCK", "PUCK_ACERVO_GLOBAL_DIR", "PUCK_ACERVO_GLOBAL_REPOSITORIO")
        missing = [field for field in fields if not os.environ.get(field)]
        if missing:
            raise AcervoError(f"acervo indisponível; configure {', '.join(missing)}")
        lock, vault, origin = (os.environ[field] for field in fields)
        path = _absolute_vault_path(lock, fields[0])
        return _read_lock_file(path), _absolute_vault_path(vault, fields[1]), origin
    return raw, os.environ.get("PUCK_ACERVO_DIR"), os.environ.get("PUCK_ACERVO_REPOSITORIO")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--global", dest="global_mode", action="store_true",
                        help="consultar o lock local ou a base global configurada pelo operador")
    parser.add_argument("--lock", type=Path)
    parser.add_argument("--vault", type=Path,
                        help="checkout local validado, em caminho absoluto")
    parser.add_argument("--repositorio-acervo", help="origem HTTPS esperada para o lock da Base do Puck (schema 3)")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("verificar", help="validar lock, commit, manifesto, índice e documentos")
    read = sub.add_parser("ler", help="ler somente um caminho original autorizado no lock")
    read.add_argument("original_path")
    part = read.add_mutually_exclusive_group()
    part.add_argument("--secao", help="entregar só a seção com este título (sem acento/caixa; trecho único)")
    part.add_argument("--sumario", action="store_true", help="listar só os títulos do documento")
    find = sub.add_parser("buscar", help="localizar termos nos documentos validados do lock, sem ler documentos inteiros")
    find.add_argument("consulta", help="termos literais; todos precisam constar no documento")
    find.add_argument("--limite", type=_limit, default=DEFAULT_LIMIT, help=f"documentos exibidos (1-{MAX_LIMIT})")
    args = parser.parse_args()
    if args.global_mode:
        for option, value in (("--lock", args.lock), ("--vault", args.vault),
                              ("--repositorio-acervo", args.repositorio_acervo)):
            if value is not None:
                parser.error(f"{option} é incompatível com --global")
    try:
        if args.global_mode:
            raw, vault, origin = _global_selection()
        else:
            vault = args.vault or os.environ.get("PUCK_ACERVO_DIR")
            origin = args.repositorio_acervo
            raw = _read_lock_file(args.lock or Path(".acervo.json")) if vault else None
        if not vault:
            raise AcervoError("informe --vault ou PUCK_ACERVO_DIR")
        lock = ler_lock(raw, repositorio_acervo=origin)
        content = ler_snapshot(lock, vault)
        if args.action == "ler":
            sys.stdout.write(ler(lock, content, args.original_path, sumario=args.sumario, secao=args.secao))
        elif args.action == "buscar":
            sys.stdout.write(buscar(lock, content, args.consulta, args.limite))
        else:
            print(f"Acervo validado no commit {lock['commit']}.")
        return 0
    except ConsultaError as exc:
        print(f"Consulta sem resultado: {exc}.", file=sys.stderr)
        return 2
    except (AcervoError, OSError, RecursionError) as exc:
        print(f"Erro no acervo: {exc}. Restaure a configuração, o lock e o checkout imutável antes de repetir verificar.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
