#!/usr/bin/env python3
"""Registra recibos de hash do parecer emitido por subagente no Claude Code.

Guarda somente tarefa, papel, HEAD e SHA-256 da saída; nunca armazena a resposta.
"""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

PAPEIS = {"neo", "patrick-jane", "mcqueen", "yoda", "zima-blue"}
ID = re.compile(r"[A-Za-z0-9._-]{1,100}\Z")
SHA = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
FICHA = re.compile(r"^Ficha: tarefa=(\S+) agente=([a-z0-9-]+)(?:\s.*)?$", re.M)
COMMIT = re.compile(r"^Commit: ([0-9a-f]{40}|[0-9a-f]{64})$", re.M)
TAREFA = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")


def ler_json(caminho):
    if caminho.is_symlink() or not caminho.is_file() or caminho.stat().st_size > 4096:
        return None
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def caminho_sem_links(raiz, caminho):
    try:
        partes = caminho.relative_to(raiz).parts
    except ValueError:
        return False
    atual = raiz
    for parte in partes:
        atual = atual / parte
        if atual.is_symlink():
            return False
    return True


def gravar_atomico(caminho, dados, raiz):
    relativo = caminho.parent.relative_to(raiz)
    atual = raiz
    for indice, parte in enumerate(relativo.parts):
        atual = atual / parte
        if atual.is_symlink():
            return False
        atual.mkdir(mode=0o700, exist_ok=True)
        if indice >= 2:
            os.chmod(atual, 0o700)
    if not caminho.parent.is_dir() or caminho.is_symlink():
        return False
    os.chmod(caminho.parent, 0o700)
    fd, temporario = tempfile.mkstemp(prefix=".recibo-", dir=caminho.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as arquivo:
            json.dump(dados, arquivo, sort_keys=True, separators=(",", ":"))
            arquivo.write("\n")
        os.replace(temporario, caminho)
        return True
    finally:
        if os.path.exists(temporario):
            os.unlink(temporario)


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
        diretorio_estado = principal / ".puck" / "estado"
        if not caminho_sem_links(principal, diretorio_estado) or not diretorio_estado.is_dir():
            return 0
        head = subprocess.run(["git", "-C", str(cwd), "rev-parse", "HEAD"], capture_output=True,
                              text=True, timeout=3, check=True).stdout.strip()
        estado_dir = diretorio_estado / "autoria-parecer"
        pendente = estado_dir / "pendentes" / f"{sessao}-{agente_id}.json"
        if payload["hook_event_name"] == "SubagentStart":
            gravar_atomico(pendente, {"agent_id": agente_id, "agent_type": agente,
                                      "session_id": sessao, "head": head}, principal)
            return 0

        inicio = ler_json(pendente)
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
        gravar_atomico(estado_dir / "recibos" / f"{chave}.json", recibo, principal)
        pendente.unlink(missing_ok=True)
    except (OSError, ValueError, subprocess.SubprocessError, TypeError, RecursionError):
        return 0
    return 0


if __name__ == "__main__":
    try:
        entrada = json.load(sys.stdin)
    except (ValueError, OSError):
        entrada = None
    sys.exit(main(entrada))
