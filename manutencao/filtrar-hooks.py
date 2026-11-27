#!/usr/bin/env python3
"""Mantém, no arquivo de hooks exportado da máquina, só os hooks do Puck (allowlist).

Uso: filtrar-hooks.py <arquivo.json> <HOME>

Hook do Puck, pelo comando inteiro (sem metacaracteres de shell):
- script em <HOME>/.agents/hooks|scripts, com `python3 [-I]` opcional e argumentos simples;
- binário do ai-memory em <HOME>/.local/lib/ai-memory/<versão>/ai-memory.
Tudo o mais (hooks de outros projetos, comandos encadeados) sai do template e é listado no stdout.
Grupos e eventos que ficam vazios são removidos. JSON inválido ou formato inesperado: sai com 1 sem gravar.
"""
import json
import re
import sys

ARGS = r"(?: [A-Za-z0-9_./:=-]+)*"


def padrao(home):
    h = re.escape(home.rstrip("/"))
    script = rf"(?:python3 (?:-I )?)?{h}/\.agents/(?:hooks|scripts)/[A-Za-z0-9_.-]+"
    memoria = rf"{h}/\.local/lib/ai-memory/[0-9.]+/ai-memory"
    return re.compile(rf"(?:{script}|{memoria}){ARGS}")


def filtrar(dados, home):
    aceito = padrao(home)
    removidos, eventos = [], {}
    for evento, grupos in dados["hooks"].items():
        mantidos = []
        for grupo in grupos:
            restantes = []
            for hook in grupo["hooks"]:
                comando = hook.get("command")
                if isinstance(comando, str) and aceito.fullmatch(comando):
                    restantes.append(hook)
                else:
                    removidos.append(f"{evento}: {comando}")
            if restantes:
                mantidos.append({**grupo, "hooks": restantes})
        if mantidos:
            eventos[evento] = mantidos
    return {**dados, "hooks": eventos}, removidos


def main(argv):
    if len(argv) != 3:
        sys.exit("uso: filtrar-hooks.py <arquivo.json> <HOME>")
    caminho, home = argv[1:3]
    try:
        with open(caminho, encoding="utf-8") as f:
            dados = json.load(f)
        if "hooks" not in dados:
            return
        novo, removidos = filtrar(dados, home)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as erro:
        sys.exit(f"filtrar-hooks: arquivo inválido ({caminho}): {erro!r}")
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(novo, f, indent=2, ensure_ascii=False)
        f.write("\n")
    for linha in removidos:
        print(f"filtrar-hooks: fora do template: {linha}")


if __name__ == "__main__":
    main(sys.argv)
