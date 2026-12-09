#!/usr/bin/env python3
"""Mantém, no arquivo de hooks exportado da máquina, só os hooks do Puck (allowlist).

Uso: filtrar-hooks.py <arquivo.json> <HOME>

Hook do Puck, pelo comando inteiro:
- script nomeado em SCRIPTS, sob <HOME>/.agents, só com os argumentos previstos;
- binário do ai-memory em <HOME>/.local/lib/ai-memory/<versão>/ chamando `hook` no servidor local.
Tudo o mais (hooks de outros projetos, comandos encadeados) sai do template e é listado no stdout.
Grupos e eventos que ficam vazios são removidos. JSON inválido ou formato inesperado: sai com 1 sem gravar.
"""
import json
import re
import sys

# Lista nominal: script (caminho sob .agents) -> argumentos aceitos. Hook novo do Puck entra aqui.
SCRIPTS = {
    "hooks/marcar-memoria.sh": "",
    "hooks/expor-composicao.py": "",
    "hooks/sincronizar-config.sh": "",
    "hooks/guarda-push-gitleaks.sh": "",
    "hooks/guarda-acionamento-pentest.sh": "",
    "hooks/guarda-escrita-papel.py": "",
    "hooks/guarda-gate.py": "",
    "hooks/registrar-autoria-parecer.py": "",
    "hooks/guarda-ficha-delegacao.py": "",
    "hooks/guarda-orcamento-sessao.py": r" --cliente (?:claude|codex)",
    "scripts/alerta-sessao-longa.py": "",
    "scripts/documentar-projeto.py": r" --cliente (?:claude|codex)",
}


def padrao(home):
    h = re.escape(home.rstrip("/"))
    opcoes = []
    for script, args in SCRIPTS.items():
        prefixo = r"(?:python3 (?:-I )?)?" if script.endswith(".py") else ""
        opcoes.append(rf"{prefixo}{h}/\.agents/{re.escape(script)}{args}")
    opcoes.append(
        rf"{h}/\.local/lib/ai-memory/[0-9]+(?:\.[0-9]+)*/ai-memory --data-dir {h}/\.local/share/ai-memory"
        r" hook --event [a-z-]+ --agent (?:claude-code|codex) --server-url http://127\.0\.0\.1:[0-9]{1,5}"
        r"(?: --project-strategy repo-root)?"
    )
    return re.compile("|".join(f"(?:{o})" for o in opcoes))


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
