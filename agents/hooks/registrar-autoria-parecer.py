#!/usr/bin/env python3
"""Registra recibos de hash do parecer emitido por subagente no Claude Code.

Guarda somente tarefa, papel, HEAD e SHA-256 da saída; nunca armazena a resposta.
"""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

PAPEIS = {"neo", "patrick-jane", "mcqueen", "yoda", "zima-blue"}
ID = re.compile(r"[A-Za-z0-9._-]{1,100}\Z")
SHA = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
FICHA = re.compile(r"^Ficha: tarefa=(\S+) agente=([a-z0-9-]+)(?:\s.*)?$", re.M)
COMMIT = re.compile(r"^Commit: ([0-9a-f]{40}|[0-9a-f]{64})$", re.M)
TAREFA = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")


def carregar_pasta_segura():
    """pasta_segura.py instalado ao lado do fluxo.py (N5). Ausente ou link: o hook não grava nada."""
    modulo = Path.home() / ".agents" / "scripts" / "pasta_segura.py"
    if modulo.is_symlink() or not modulo.is_file():
        return None
    spec = importlib.util.spec_from_file_location("pasta_segura_autoria", modulo)
    if spec is None or spec.loader is None:
        return None
    carregado = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(carregado)
    return carregado


def ler_json(pasta, nome):
    """Lê JSON pequeno pelo descritor da pasta, sem seguir link."""
    try:
        fd = pasta.abrir(nome, os.O_RDONLY | os.O_NONBLOCK)
    except OSError:
        return None
    with os.fdopen(fd, "rb") as arquivo:
        info = os.fstat(arquivo.fileno())
        if (not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600
                or info.st_nlink != 1 or info.st_size > 4096):
            return None
        try:
            return json.loads(arquivo.read(4097).decode("utf-8"))
        except (OSError, ValueError):
            return None


def gravar_atomico(pasta, nome, dados):
    """Recibo ou pendente gravado pelo descritor da pasta (0600), com rename atômico."""
    corpo = json.dumps(dados, sort_keys=True, separators=(",", ":")) + "\n"
    pasta.gravar_atomico(nome, corpo.encode("utf-8"))
    return True


def raiz_principal(cwd):
    r = subprocess.run(["git", "-C", str(cwd), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                       capture_output=True, text=True, timeout=3, check=True)
    comum = Path(r.stdout.strip()).resolve(strict=True)
    if comum.name != ".git":
        raise ValueError("layout Git não suportado")
    return comum.parent


def contexto_fluxo(cwd, task_id):
    script = Path.home() / ".agents" / "scripts" / "fluxo.py"
    if script.is_symlink() or not script.is_file():
        return None
    comando = [sys.executable, "-I", str(script), "autoria-contexto"]
    if task_id:
        comando += ["--task", task_id]
    r = subprocess.run(comando, cwd=cwd, capture_output=True, text=True, timeout=5, check=True)
    contexto = json.loads(r.stdout)
    if (not isinstance(contexto, dict) or not isinstance(contexto.get("principal"), str)
            or not isinstance(contexto.get("head"), str) or not SHA.fullmatch(contexto["head"])):
        return None
    return contexto


def main(payload):
    if not isinstance(payload, dict) or payload.get("hook_event_name") not in ("SubagentStart", "SubagentStop"):
        return 0
    agente, sessao, agente_id = payload.get("agent_type"), payload.get("session_id"), payload.get("agent_id")
    if agente not in PAPEIS or not all(isinstance(x, str) and ID.fullmatch(x) for x in (sessao, agente_id)):
        return 0
    try:
        cwd = Path(payload.get("cwd", os.getcwd()))
        principal = raiz_principal(cwd)
        segura = carregar_pasta_segura()
        if segura is None:
            return 0
        try:
            estado = segura.abrir(principal, ((".puck", 0o755), ("estado", 0o700)))
        except segura.PastaInsegura:
            return 0
        if estado is None:
            return 0
        with estado:
            head = subprocess.run(["git", "-C", str(cwd), "rev-parse", "HEAD"], capture_output=True,
                                  text=True, timeout=3, check=True).stdout.strip()
            try:
                autoria = estado.subpasta("autoria-parecer", criar=True, modo=0o700)
                if autoria is None:
                    return 0
            except segura.PastaInsegura:
                return 0
            with autoria:
                try:
                    pendentes = autoria.subpasta("pendentes", criar=True, modo=0o700)
                except segura.PastaInsegura:
                    return 0
                if pendentes is None:
                    return 0
                with pendentes:
                    nome_pendente = f"{sessao}-{agente_id}.json"
                    if payload["hook_event_name"] == "SubagentStart":
                        gravar_atomico(pendentes, nome_pendente, {"agent_id": agente_id, "agent_type": agente,
                                                                 "session_id": sessao, "head": head})
                        return 0

                    inicio = ler_json(pendentes, nome_pendente)
                    if (not isinstance(inicio, dict) or inicio.get("agent_id") != agente_id
                            or inicio.get("agent_type") != agente or inicio.get("session_id") != sessao):
                        return 0
                    corpo = payload.get("last_assistant_message")
                    if not isinstance(corpo, str) or len(corpo.encode("utf-8")) > 262144:
                        return 0
                    ficha = FICHA.search(corpo)
                    commit = COMMIT.search(corpo)
                    if (not ficha or not TAREFA.fullmatch(ficha.group(1)) or ficha.group(2) != agente or not commit):
                        return 0
                    contexto = contexto_fluxo(cwd, ficha.group(1))
                    if (not contexto or contexto.get("principal") != str(principal)
                            or contexto.get("autoria_parecer") is not True
                            or contexto.get("status") not in ("em_andamento", "needs_decision")
                            or contexto.get("etapa") != contexto.get("etapa_parecer")
                            or agente not in contexto.get("revisores", [])
                            or agente == contexto.get("autor") or commit.group(1) != contexto.get("head")
                            or inicio.get("head") != contexto.get("head")):
                        return 0
                    head = contexto["head"]
                    digest = hashlib.sha256(corpo.encode("utf-8")).hexdigest()
                    recibo = {"task_id": ficha.group(1), "agent_type": agente, "head": head, "sha256": digest}
                    chave = hashlib.sha256(json.dumps(recibo, sort_keys=True).encode("utf-8")).hexdigest()
                    try:
                        recibos = autoria.subpasta("recibos", criar=True, modo=0o700)
                    except segura.PastaInsegura:
                        return 0
                    if recibos is None:
                        return 0
                    with recibos:
                        gravar_atomico(recibos, f"{chave}.json", recibo)
                    try:
                        os.unlink(nome_pendente, dir_fd=pendentes.fd)
                    except FileNotFoundError:
                        pass
    except (OSError, ValueError, subprocess.SubprocessError, TypeError, RecursionError):
        return 0
    return 0


if __name__ == "__main__":
    try:
        entrada = json.load(sys.stdin)
    except (ValueError, OSError):
        entrada = None
    sys.exit(main(entrada))
