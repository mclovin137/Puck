#!/usr/bin/env python3
"""Hook UserPromptSubmit (Claude Code): avisa quando a sessão ficou longa (respostas ou contexto acima da meta).

Lê o JSON do hook (transcript_path, session_id), conta respostas do assistente e o contexto da última resposta.
Nunca bloqueia, nunca grava no repositório; o aviso entra como contexto adicional, no máximo uma vez a cada
25 respostas acima do limite. Limites: PUCK_SESSAO_RESPOSTAS (200) e PUCK_SESSAO_CONTEXTO (150000).
"""
import json
import os
import re
import sys
import tempfile

PASSO = 25


def medir(caminho):
    respostas, contexto = 0, 0
    with open(caminho, encoding="utf-8", errors="ignore") as arq:
        for linha in arq:
            if '"assistant"' not in linha:
                continue
            try:
                d = json.loads(linha)
            except ValueError:
                continue
            if d.get("type") != "assistant" or d.get("isSidechain"):
                continue
            respostas += 1
            uso = (d.get("message") or {}).get("usage") or {}
            total = sum(int(uso.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
            if total:
                contexto = total
    return respostas, contexto


def main():
    try:
        entrada = json.load(sys.stdin)
        caminho = entrada.get("transcript_path") or ""
        if not caminho or not os.path.isfile(caminho):
            return 0
        limite_resp = int(os.environ.get("PUCK_SESSAO_RESPOSTAS", "200"))
        limite_ctx = int(os.environ.get("PUCK_SESSAO_CONTEXTO", "150000"))
        respostas, contexto = medir(caminho)
        if respostas < limite_resp and contexto < limite_ctx:
            return 0
        faixa = respostas // PASSO
        sessao = re.sub(r"[^A-Za-z0-9_-]", "", str(entrada.get("session_id") or "sem-id"))[:64]
        marca = os.path.join(tempfile.gettempdir(), f"puck-sessao-{sessao}")
        try:
            anterior = int(open(marca, encoding="utf-8").read().strip())
        except (OSError, ValueError):
            anterior = -1
        if faixa <= anterior:
            return 0
        with open(marca, "w", encoding="utf-8") as arq:
            arq.write(str(faixa))
        aviso = (f"Sessão longa: {respostas} respostas, contexto ~{contexto // 1000}k tokens (meta: <= {limite_resp} respostas, <= 120k). "
                 "Registre o handoff (skill ai-memory-handoff) quando houver continuidade a preservar e continue o trabalho em andamento sem parar de responder; "
                 "o contexto é resumido pela compactação automática do Claude Code (ou /compact do usuário; hook não consegue compactar). "
                 "Sessão nova com o quadro .contexto só se o assunto mudar.")
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": aviso}}, ensure_ascii=False))
    except Exception:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
