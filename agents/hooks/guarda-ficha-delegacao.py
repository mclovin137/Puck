#!/usr/bin/env python3
"""PreToolUse (Claude Code, Agent|Task): delegação a um papel exige a ficha completa no briefing.

Só age em repositório ativado (a mesma detecção do guarda-gate.py) e para subagent_type que seja um
papel conhecido, fora o Oráculo. Exit 2 nega; exit 0 não decide. PUCK_GUARDAS_FLUXO=0 no ambiente do
cliente desliga (só o dono). Confere a forma da ficha, não a verdade do que ela declara.
"""

import importlib.util
import json
import os
import re
import sys

PASTA_HOOKS = os.path.dirname(os.path.realpath(__file__))
MODELO = "~/.agents/templates/docs/ficha-delegacao.md"
CAMPOS = ("tarefa", "agente", "skill", "nivel", "aceite", "escopo", "orcamento")
CAMPO = re.compile(r"(tarefa|agente|skill|nivel|nível|aceite|escopo|orcamento)=(.*)")
NIVEIS = ("leve", "normal", "critica", "crítica")
ORCAMENTO = re.compile(r"[1-9][0-9]*/[1-9][0-9]*[kK]?")


class Negar(Exception):
    pass


def carregar(arquivo):
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(arquivo[:-3].replace("-", "_"), os.path.join(PASTA_HOOKS, arquivo))
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def ler_ficha(prompt):
    """Campos em linhas próprias ou separados por ` · `."""
    campos = {}
    for linha in prompt.splitlines():
        for trecho in linha.split(" · "):
            achado = CAMPO.fullmatch(trecho.strip())
            if achado:
                chave = achado[1].replace("í", "i")
                if chave in campos:
                    raise Negar(f"campo repetido: {chave}")
                campos[chave] = achado[2].strip()
    return campos


def tarefa_ativa(gate, raiz):
    _, estado = gate.estado_da_branch(gate.modulo_fluxo(), raiz)
    return estado["task_id"] if estado else None


def conferir(gate, raiz, entrada, papel):
    prompt = entrada.get("prompt")
    if not isinstance(prompt, str):
        raise Negar("delegação sem prompt")
    campos = ler_ficha(prompt)
    faltam = [c for c in CAMPOS
              if not campos.get(c) or (campos[c].startswith("<") and campos[c].endswith(">"))]
    if faltam:
        raise Negar(f"campo ausente, vazio ou não preenchido: {', '.join(faltam)}")
    if campos["agente"] not in (papel, entrada["subagent_type"]):
        raise Negar(f"agente da ficha difere do subagent_type ({papel})")
    if campos["nivel"] not in NIVEIS:
        raise Negar("nivel deve ser leve, normal ou critica")
    if not ORCAMENTO.fullmatch(campos["orcamento"]):
        raise Negar("orcamento deve ser <respostas>/<tokens>, por exemplo 40/120k")
    if not gate.modulo_fluxo().ID_TAREFA.match(campos["tarefa"]):
        raise Negar("tarefa não é um id válido")
    ativa = tarefa_ativa(gate, raiz)
    if ativa and campos["tarefa"] != ativa:
        raise Negar(f"tarefa da ficha difere da tarefa ativa da branch ({ativa})")


def ativada(gate, cwd):
    return gate.primeira_ativada([cwd, os.environ.get("CLAUDE_PROJECT_DIR")])


def decidir(gate, bruto):
    try:
        dados = json.loads(bruto)
        if not isinstance(dados, dict):
            raise ValueError("payload não é objeto")
    except (ValueError, RecursionError):
        achado = re.search(r'"cwd"\s*:\s*("(?:[^"\\]|\\.)*")', bruto)
        if ativada(gate, json.loads(achado[1]) if achado else os.getcwd()):
            raise Negar("payload ilegível") from None
        return
    if str(dados.get("tool_name", "")).lower() not in ("agent", "task"):
        return
    cwd = dados.get("cwd") if isinstance(dados.get("cwd"), str) else os.getcwd()
    entrada = dados.get("tool_input")
    tipo = entrada.get("subagent_type") if isinstance(entrada, dict) else None
    if isinstance(entrada, dict) and tipo is None:
        return  # sem papel: agente genérico do cliente
    try:
        papel = None
        if isinstance(tipo, str):
            papeis = carregar("guarda-escrita-papel.py")
            papel = papeis.normalizar(tipo)
            if papel not in papeis.CONHECIDOS - {"oraculo"}:
                return  # caminho rápido: nenhum git é chamado
    except Exception as erro:
        if ativada(gate, cwd):
            raise Negar(f"falha ao ler a lista de papéis ({type(erro).__name__})") from erro
        return
    raiz = ativada(gate, cwd)
    if raiz is None:
        return
    if papel is None:
        raise Negar("payload ilegível: tool_input ou subagent_type inválido")
    try:
        conferir(gate, raiz, entrada, papel)
    except Negar:
        raise
    except Exception as erro:  # ativação confirmada: falha interna nega
        raise Negar(f"falha ao avaliar a delegação: {erro}"[:400]) from erro


def main():
    if os.environ.get("PUCK_GUARDAS_FLUXO") == "0":
        return 0
    try:
        decidir(carregar("guarda-gate.py"), sys.stdin.read())
    except Negar as erro:
        print(f"BLOQUEADO (guarda-ficha-delegacao): {erro}. Próximo passo: repita a delegação com a ficha de "
              f"{MODELO}", file=sys.stderr)
        return 2
    except Exception as erro:  # sem ativação confirmada, o hook não nega por exceção
        print(f"guarda-ficha-delegacao: erro ignorado: {type(erro).__name__}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
