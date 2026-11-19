"""Persistência privada e contratos do fluxo de documentação por contexto."""

import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import functools
import shutil
import subprocess
import secrets
from contextlib import contextmanager
from fnmatch import fnmatchcase
from pathlib import PurePosixPath

MAX_CONTEXT_BYTES = 32 * 1024
MAX_CONFIG_BYTES = 2 * 1024
SECTION_RE = re.compile(r"^## (.+)$")
ADMIN_RE = re.compile(r"documentar-projeto|docflow|hook de documentação|estado do hook", re.I)
TASK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")


def sha(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _sem_chaves_duplicadas(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("chave duplicada")
        result[key] = value
    return result


def json_sem_duplicatas(raw):
    return json.loads(raw, object_pairs_hook=_sem_chaves_duplicadas)


DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def open_project_file(root, relative, flags, mode=0o600):
    """Abre uma folha relativa sem reavaliar ancestrais por caminho."""
    relative = Path(relative)
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        raise ValueError("caminho relativo inválido")
    parent = os.open(root, DIR_FLAGS)
    try:
        for name in relative.parts[:-1]:
            child = os.open(name, DIR_FLAGS, dir_fd=parent)
            os.close(parent)
            parent = child
        return os.open(relative.name, flags | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                       mode, dir_fd=parent)
    finally:
        os.close(parent)


@contextmanager
def _state_fd(root, create=False):
    """Fixa cada diretório; chmod e I/O nunca seguem um ancestral trocado."""
    current = os.open(root, DIR_FLAGS)
    try:
        for name in (".contexto", ".docflow"):
            if create:
                try:
                    os.mkdir(name, 0o700, dir_fd=current)
                except FileExistsError:
                    pass
            child = os.open(name, DIR_FLAGS, dir_fd=current)
            os.close(current)
            current = child
            if create:
                os.fchmod(current, 0o700)
        yield current
    finally:
        os.close(current)


def state_dir(root):
    with _state_fd(root, create=True):
        pass
    return root / ".contexto" / ".docflow"


def _record_root(path):
    if path.parent.name != ".docflow" or path.parent.parent.name != ".contexto":
        raise ValueError("registro fora do diretório de estado")
    return path.parent.parent.parent


def iter_state_paths(root, pattern):
    with _state_fd(root) as directory:
        names = sorted(name for name in os.listdir(directory) if fnmatchcase(name, pattern))
    return [root / ".contexto" / ".docflow" / name for name in names]


def delete_record(path):
    try:
        with _state_fd(_record_root(path)) as directory:
            os.unlink(path.name, dir_fd=directory)
    except FileNotFoundError:
        pass


def key_path(root, client, session, task, context_hash="aberto"):
    return state_dir(root) / f"{sha(str(root.resolve()))[:32]}-{client}-{sha(session)[:32]}-{sha(task)[:24]}-{context_hash[:32]}.json"


def lock_path(path):
    with _state_fd(_record_root(path)) as directory:
        fd = os.open(path.with_suffix(".lock").name,
                     os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                     0o600, dir_fd=directory)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise OSError("arquivo de lock inválido")
        os.fchmod(fd, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
        return fd
    except BaseException:
        os.close(fd)
        raise


def atomic_json(path, value):
    with _state_fd(_record_root(path)) as directory:
        tmp = ".docflow-" + secrets.token_hex(16)
        fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW | os.O_CLOEXEC,
                     0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(value, stream, ensure_ascii=False, sort_keys=True)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, path.name, src_dir_fd=directory, dst_dir_fd=directory)
            os.fsync(directory)
        finally:
            try:
                os.unlink(tmp, dir_fd=directory)
            except FileNotFoundError:
                pass


def useful_projection(text):
    if len(text.encode("utf-8")) > MAX_CONTEXT_BYTES:
        raise ValueError("quadro excede limite")
    selected = []
    section = None
    for line in text.splitlines():
        match = SECTION_RE.match(line)
        if match:
            section = match.group(1).strip()
            continue
        if section in {"Objetivo e aceite", "Decisões", "Perguntas abertas", "Testes e CI", "Links"}:
            clean = line.strip()
            if clean.startswith("- "):
                clean = clean[2:].strip()
                clean = re.sub(r"^\[[^]]+\]\s*", "", clean)
            if clean and not ADMIN_RE.search(clean) and not clean.startswith("<!-- inicio:"):
                selected.append(f"[{section}] {clean[:600]}")
    projection = "\n".join(selected)
    if not projection or not any(tag in projection for tag in ("[Objetivo e aceite]", "[Decisões]", "[Estado]", "[Testes e CI]")):
        return ""
    return projection.encode("utf-8")[:12000].decode("utf-8", errors="ignore")


GIT_TIMEOUT = 2


def git_env():
    """Ambiente mínimo para chamar git: sem config global/sistema nem variáveis herdadas (GIT_DIR,
    GIT_CONFIG_*, GIT_EXTERNAL_DIFF...). Mesmo desenho do acervo.py do Puck IA."""
    env = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL") if key in os.environ}
    env.update({"HOME": "/nonexistent", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_NO_REPLACE_OBJECTS": "1", "GIT_ATTR_NOSYSTEM": "1", "GIT_OPTIONAL_LOCKS": "0",
                "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0"})
    return env


@functools.lru_cache(maxsize=1)
def git_executavel():
    """Caminho absoluto do git, resolvido uma vez com PATH sem entradas vazias, '.' ou relativas."""
    entradas = [x for x in os.environ.get("PATH", "").split(os.pathsep) if x and os.path.isabs(x)]
    achado = shutil.which("git", path=os.pathsep.join(entradas))
    if not achado:
        raise FileNotFoundError("git não encontrado em PATH absoluto")
    return achado


def git_seguro(args, cwd, timeout=GIT_TIMEOUT):
    """git com ambiente limpo, hooks e fsmonitor neutralizados, sem stdin e com timeout.
    Repositório de outro dono falha fechado (sem safe.directory global)."""
    comando = [git_executavel(), "--no-pager", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", *args]
    return subprocess.run(comando, cwd=cwd, env=git_env(), stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, timeout=timeout, check=True)


def candidato_com_optin(start):
    """Sobe de `start` até o primeiro `.git` e confirma, sem executar git, que o arquivo de opt-in
    existe nessa raiz como arquivo regular (não symlink). Sem opt-in, nenhum git é chamado."""
    for pasta in (start, *start.parents):
        if (pasta / ".git").exists() or (pasta / ".git").is_symlink():
            try:
                info = (pasta / ".puck-documentacao.json").lstat()
            except OSError:
                return None
            return pasta if stat.S_ISREG(info.st_mode) else None
    return None


def project_root(cwd):
    start = Path(cwd)
    if not start.is_absolute() or ".." in start.parts:
        return None
    current = Path(start.anchor)
    for part in start.parts[1:]:
        current = current / part
        if current.is_symlink():
            return None
    if not start.is_dir():
        return None
    resolved = start.resolve(strict=True)
    candidato = candidato_com_optin(resolved)
    if candidato is None:
        return None  # sem opt-in o hook não age e não chama git
    try:
        result = git_seguro(["rev-parse", "--show-toplevel"], resolved)
    except (OSError, subprocess.SubprocessError):
        return None
    try:
        root = Path(result.stdout.strip()).resolve(strict=True)
    except OSError:
        return None
    if root != candidato.resolve(strict=True):
        return None  # core.worktree ou .git inválido levaram o git a outra raiz
    return root if root.is_dir() else None


def parse_config(root):
    path = root / ".puck-documentacao.json"
    try:
        fd = open_project_file(root, path.name, os.O_RDONLY)
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_CONFIG_BYTES:
                return False
            raw = stream.read(MAX_CONFIG_BYTES + 1)
            if len(raw.encode("utf-8")) > MAX_CONFIG_BYTES:
                return False
            value = json_sem_duplicatas(raw)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError):
        return False
    return (type(value) is dict and set(value) == {"version", "enabled"}
            and type(value.get("version")) is int and value["version"] == 1
            and value.get("enabled") is True)


def read_record(path):
    try:
        root = _record_root(path)
        fd = open_project_file(root, path.relative_to(root), os.O_RDONLY)
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_CONTEXT_BYTES:
                return None
            raw = stream.read(MAX_CONTEXT_BYTES + 1)
            if len(raw.encode("utf-8")) > MAX_CONTEXT_BYTES:
                return None
            record = json_sem_duplicatas(raw)
            if type(record) is not dict:
                return None
            if (record.get("version") != 1 or type(record.get("version")) is not int
                    or not isinstance(record.get("task"), str) or not TASK_ID_RE.fullmatch(record["task"])
                    or not isinstance(record.get("client"), str)
                    or record["client"] not in {"claude", "codex"}
                    or not isinstance(record.get("session_hash"), str)
                    or not re.fullmatch(r"[0-9a-f]{64}", record["session_hash"])
                    or not isinstance(record.get("status"), str)
                    or record["status"] not in {"aberto", "fechado", "solicitado", "concluido", "dispensado"}):
                return None
            if "projection" in record and not isinstance(record["projection"], str):
                return None
            if "context_hash" in record and (not isinstance(record["context_hash"], str)
                                              or not re.fullmatch(r"[0-9a-f]{64}", record["context_hash"])):
                return None
            if record["status"] in {"fechado", "solicitado"}:
                if (not isinstance(record.get("projection"), str) or not record["projection"]
                        or record.get("context_hash") != sha(record["projection"])):
                    return None
            elif record["status"] == "aberto" and record.get("projection") != "":
                return None
            elif record["status"] != "aberto" and "projection" in record:
                return None
            if record["status"] == "concluido" and (
                    record.get("artifact_type") not in {"markdown", "acervo-lock"}
                    or not isinstance(record.get("artifact"), str)
                    or not isinstance(record.get("artifact_sha256"), str)
                    or not re.fullmatch(r"[0-9a-f]{64}", record["artifact_sha256"])):
                return None
            if record["status"] == "dispensado" and record.get("justification") not in {
                    "sem-atualizacao-util", "sem-documentacao-versionada", "sem-evidencia-suficiente"}:
                return None
            return record
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError):
        return None


def acervo_lock_valid(value):
    """Valida somente o contrato declarativo do ponteiro, sem ler o vault."""
    keys = {"schema", "repository", "branch", "commit", "source_commit", "manifesto", "index", "documents"}
    if (type(value) is not dict or set(value) != keys or type(value.get("schema")) is not int
            or value["schema"] not in {1, 2}
            or value.get("repository") != "https://github.com/mclovin137/puck-ia.git"
            or value.get("branch") != "backup/conhecimento-puck-ia"):
        return False
    if not all(isinstance(value.get(key), str) and re.fullmatch(r"[0-9a-f]{40}", value[key])
               for key in ("commit", "source_commit")):
        return False
    for name in ("manifesto", "index"):
        item = value.get(name)
        if (type(item) is not dict or set(item) != {"path", "sha256"}
                or not isinstance(item.get("sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"])):
            return False
        rel = item.get("path")
        if not isinstance(rel, str) or not rel or PurePosixPath(rel).is_absolute() or ".." in PurePosixPath(rel).parts:
            return False
    if value["manifesto"]["path"] != "manifesto.json":
        return False
    expected_index = "Projetos/puck-ia/Indice.md" if value["schema"] == 1 else "00 - Puck IA.md"
    if value["index"]["path"] != expected_index:
        return False
    docs = value.get("documents")
    if not isinstance(docs, list) or not docs or len(docs) > 4096:
        return False
    for item in docs:
        if (type(item) is not dict or set(item) != {"source_path", "vault_path", "sha256"}
                or not isinstance(item.get("sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"])):
            return False
        for name in ("source_path", "vault_path"):
            rel = item.get(name)
            if (not isinstance(rel, str) or not rel or "\\" in rel or PurePosixPath(rel).is_absolute()
                    or ".." in PurePosixPath(rel).parts):
                return False
        vault = item["vault_path"]
        if value["schema"] == 1:
            approved = vault.startswith("Documentos/puck-ia/")
        else:
            approved = vault == "00 - Puck IA.md" or vault.startswith(("Projeto/", "Arquitetura/", "Engenharia/",
                                                                        "Caderno/", "Operacao/", ".acervo/referencias-do-codigo/"))
        if not approved:
            return False
    return True

