#!/usr/bin/env python3
"""SessionStart: expõe a composição do perfil do projeto (`.puck/perfil.json`) como contexto curto.

Lê `cwd` do JSON de entrada, acha a raiz Git e só age se `<raiz>/.puck` for diretório real (não link).
Roda `verificar-perfil.py --raiz <raiz> --composicao` (stdlib, sem shell, `-I`, prazo de 10 s) e imprime:
- rc 0: `Puck: composição do perfil <hash> (skills locais: ...; sobrescritas: ...)`;
- rc 1: `Puck: perfil recusado — <motivo saneado>. Corrija ...`;
- outro rc, prazo esgotado ou saída ilegível: `Puck: composição indisponível (<causa>).`

O motivo vem do repositório aberto e é dado não confiável: perde controles C0/C1 e formatação Unicode
(Cc, Cf, Zl, Zp), vira uma linha e fica em até 300 caracteres. Sempre sai 0; nunca bloqueia nem grava.
Variáveis para teste: PUCK_VERIFICAR_PERFIL (script verificador) e PUCK_TIMEOUT_PERFIL (segundos).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unicodedata

PADRAO_VERIFICADOR = Path.home() / ".agents" / "scripts" / "verificar-perfil.py"
PRAZO_PADRAO = 10.0
PRAZO_GIT = 5.0
LIMITE_MOTIVO = 300
LIMITE_ENTRADA = 1024 * 1024
HASH = re.compile(r"^[0-9a-f]{64}$")
ID = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")
PROIBIDAS = ("Cc", "Cf", "Zl", "Zp")


def sanear(texto: str) -> str:
    limpo = "".join(" " if unicodedata.category(c) in PROIBIDAS else c for c in texto)
    return " ".join(limpo.split())[:LIMITE_MOTIVO]


def raiz_git(cwd: str) -> Path | None:
    try:
        r = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                           timeout=PRAZO_GIT, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    caminho = r.stdout.strip()
    return Path(caminho) if r.returncode == 0 and caminho and "\n" not in caminho else None


def prazo() -> float:
    try:
        valor = float(os.environ.get("PUCK_TIMEOUT_PERFIL", PRAZO_PADRAO))
    except ValueError:
        return PRAZO_PADRAO
    return valor if 0 < valor <= 60 else PRAZO_PADRAO


def resumo_composicao(saida: str) -> str | None:
    try:
        comp = json.loads(saida)
    except ValueError:
        return None
    if not isinstance(comp, dict) or not isinstance(comp.get("hash"), str) or not HASH.fullmatch(comp["hash"]):
        return None
    sobre = comp.get("sobrescritas", [])
    conteudos = comp.get("conteudos", {})
    if not isinstance(sobre, list) or not isinstance(conteudos, dict):
        return None
    nomes = [*sobre, *conteudos]
    if not all(isinstance(n, str) and ID.fullmatch(n) for n in nomes):
        return None
    locais = sorted(n for n in conteudos if n not in sobre)
    partes = []
    if locais:
        partes.append("skills locais: " + ", ".join(locais))
    if sobre:
        partes.append("sobrescritas: " + ", ".join(sorted(sobre)))
    extra = f" ({'; '.join(partes)})" if partes else ""
    return f"Puck: composição do perfil {comp['hash']}{extra}"


def mensagem(raiz: Path) -> str:
    verificador = Path(os.environ.get("PUCK_VERIFICAR_PERFIL") or PADRAO_VERIFICADOR)
    if not verificador.is_file():
        return "Puck: composição indisponível (verificador ausente)."
    try:
        r = subprocess.run([sys.executable, "-I", str(verificador), "--raiz", str(raiz), "--composicao"],
                           capture_output=True, text=True, errors="replace", timeout=prazo(),
                           stdin=subprocess.DEVNULL, cwd=str(raiz))
    except subprocess.TimeoutExpired:
        return "Puck: composição indisponível (prazo esgotado)."
    except (OSError, subprocess.SubprocessError, ValueError):
        return "Puck: composição indisponível (falha ao executar o verificador)."
    if r.returncode == 0:
        return resumo_composicao(r.stdout) or "Puck: composição indisponível (saída ilegível)."
    if r.returncode == 1:
        motivo = r.stderr.strip()
        if motivo.startswith("perfil recusado:"):
            motivo = motivo[len("perfil recusado:"):]
        motivo = sanear(motivo) or "motivo não informado"
        return (f"Puck: perfil recusado — {motivo}. "
                "Corrija .puck/perfil.json ou as skills locais antes de seguir.")
    return f"Puck: composição indisponível (verificador saiu com {r.returncode})."


def main() -> int:
    try:
        dados = json.loads(sys.stdin.read(LIMITE_ENTRADA))
        cwd = dados.get("cwd") if isinstance(dados, dict) else None
        if not isinstance(cwd, str) or not cwd or "\0" in cwd:
            return 0
        raiz = raiz_git(cwd)
        if raiz is None:
            return 0
        puck = raiz / ".puck"
        if puck.is_symlink() or not puck.is_dir():
            return 0
        print(mensagem(raiz))
    except Exception:  # hook de contexto: nunca quebra a sessão
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
