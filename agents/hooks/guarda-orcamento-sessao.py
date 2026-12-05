#!/usr/bin/env python3
"""Guarda local de contexto observado no Claude Code e no Codex."""

import argparse
import json
import os
from pathlib import Path
import re
import shlex
import stat
import sys

AVISO = 80_000
TETO = 100_000
MAX_CAUDA = 4 * 1024 * 1024
BLOCO = 64 * 1024
LEITURA_E_HANDOFF = frozenset({
    "Read", "Grep", "Glob",
    "mcp__ai-memory__memory_handoff_begin",
    "mcp__ai-memory__memory_handoff_list",
})
SKILLS = ("ai-memory-handoff", "contexto-tarefa")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
SECOES = frozenset({"objetivo", "decisões", "arquivos", "estado", "donos", "perguntas", "testes", "links"})
CONTINUACAO = ("Limite de contexto atingido. Registre o handoff com ai-memory-handoff ou "
               "anote a continuação com contexto-tarefa. Encerre e abra uma nova sessão.")


def objeto(valor):
    return valor if isinstance(valor, dict) else {}


def tokens(uso, chave):
    valor = uso.get(chave)
    return valor if type(valor) is int and valor >= 0 else None


def medir_claude(registro, sessao):
    if registro.get("type") != "assistant" or registro.get("isSidechain"):
        return None
    if registro.get("sessionId", sessao) != sessao:
        return None
    uso = objeto(objeto(registro.get("message")).get("usage"))
    entrada = tokens(uso, "input_tokens")
    cache = [tokens(uso, chave) if chave in uso else 0
             for chave in ("cache_read_input_tokens", "cache_creation_input_tokens")]
    if entrada is None or None in cache:
        return None
    return entrada + sum(cache)


def medir_codex(registro, sessao):
    payload = objeto(registro.get("payload"))
    if registro.get("type") == "token_usage_record" and payload.get("thread_id") == sessao:
        uso = payload.get("usage")
    elif registro.get("type") == "event_msg" and payload.get("type") == "token_count":
        uso = objeto(payload.get("info")).get("last_token_usage")
    else:
        return None
    return tokens(objeto(uso), "input_tokens")


def linhas_recentes(fd, tamanho):
    """Lê de trás para frente, descartando a linha cortada no limite da janela."""
    inicio = max(0, tamanho - MAX_CAUDA)
    posicao = tamanho
    sobra = b""
    while posicao > inicio:
        anterior = max(inicio, posicao - BLOCO)
        dados = os.pread(fd, posicao - anterior, anterior)
        sobra, *linhas = (dados + sobra).split(b"\n")
        yield from reversed(linhas)
        posicao = anterior
    if inicio == 0:
        yield sobra


def contexto_observado(caminho, cliente, sessao):
    if not isinstance(caminho, str) or not os.path.isabs(caminho) or not sessao:
        return None
    fd = os.open(caminho, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
            return None
        marcadores = (b'"assistant"', b'"compact_boundary"') if cliente == "claude" else (
            b'"token_usage_record"', b'"token_count"', b'"compacted"',
        )
        for linha in linhas_recentes(fd, info.st_size):
            if not any(marcador in linha for marcador in marcadores):
                continue
            try:
                registro = objeto(json.loads(linha))
            except (ValueError, RecursionError):
                continue
            if cliente == "claude":
                if registro.get("type") == "system" and registro.get("subtype") == "compact_boundary":
                    return None
                total = medir_claude(registro, sessao)
            else:
                if registro.get("type") == "compacted":
                    return None
                total = medir_codex(registro, sessao)
            if total is not None:
                return total
        return None
    finally:
        os.close(fd)


def comando_do_quadro(entrada):
    comando = entrada.get("command")
    if not isinstance(comando, str) or len(comando) > 4096 or any(c in comando for c in "\x00\r\n"):
        return False
    try:
        partes = shlex.split(comando)
    except ValueError:
        return False
    script = str(Path.home() / ".agents/scripts/contexto-tarefa.py")
    if comando != shlex.join(partes) or partes[:3] != ["python3", "-I", script]:
        return False
    argumentos = partes[3:]
    if len(argumentos) not in (2, 4) or not ID.fullmatch(argumentos[1]):
        return False
    if argumentos[0] == "ler":
        return len(argumentos) == 2
    return (len(argumentos) == 4 and argumentos[0] == "anotar"
            and argumentos[2] in SECOES and bool(argumentos[3].strip()))


def chamada_permitida(cliente, ferramenta, entrada):
    if ferramenta in LEITURA_E_HANDOFF:
        return True
    if cliente == "claude" and ferramenta == "Skill":
        return entrada.get("skill") in SKILLS and not entrada.get("args")
    return ferramenta == "Bash" and comando_do_quadro(entrada)


def bloquear():
    print(CONTINUACAO, file=sys.stderr)
    return 2


def decidir(cliente, entrada, contexto):
    evento = entrada.get("hook_event_name")
    acima = contexto > TETO
    if evento == "PreToolUse" and acima:
        ferramenta = entrada.get("tool_name")
        if not isinstance(ferramenta, str) or not chamada_permitida(
            cliente, ferramenta, objeto(entrada.get("tool_input"))
        ):
            return bloquear()
    elif evento == "UserPromptSubmit" and contexto >= AVISO:
        if cliente == "codex" and acima:
            return bloquear()
        aviso = CONTINUACAO if acima else (
            f"Contexto observado: {contexto} tokens. Feche o trabalho em curso "
            "e prepare o handoff antes do teto de 100.000 tokens."
        )
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit", "additionalContext": aviso,
        }}, ensure_ascii=False))
    elif evento == "Stop" and cliente == "codex" and acima:
        print(json.dumps({"systemMessage": CONTINUACAO}, ensure_ascii=False))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cliente", choices=("claude", "codex"), required=True)
    cliente = parser.parse_args().cliente
    try:
        entrada = objeto(json.load(sys.stdin))
        sessao = entrada.get("session_id")
        if not isinstance(sessao, str) or entrada.get("hook_event_name") not in (
            "UserPromptSubmit", "PreToolUse", "Stop",
        ):
            return 0
        contexto = contexto_observado(entrada.get("transcript_path"), cliente, sessao)
    except (OSError, ValueError, RecursionError):
        return 0
    return decidir(cliente, entrada, contexto) if contexto is not None else 0


if __name__ == "__main__":
    sys.exit(main())
