#!/usr/bin/env python3
"""Conferir o plano da sessão (.contexto/<T>-plano.json). Saída: 0 válido, 1 inválido, 2 erro."""

import argparse
import importlib.util
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parent))

from docflow import json_sem_duplicatas, open_project_file  # noqa: E402

LIMITE_BYTES = 64 * 1024
LIMITE_ENTRADAS = 30
ID_SUBTAREFA = re.compile(r"S[0-9]{1,3}\Z")
ID_TAREFA = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,80}\Z")
CAMPOS = {"versao_esquema", "task_id", "objetivo", "subtarefas"}
CAMPOS_SUBTAREFA = {"id", "papel", "skill", "depende_de", "arquivos", "pronto"}
# Sensíveis, sem diferenciar caixa: prefixos da raiz; nomes e pastas de cliente em qualquer nível.
PREFIXOS_SENSIVEIS = (".github/", ".puck/", "clientes/", "agents/hooks/")
SEGMENTOS_SENSIVEIS = {".claude", ".codex"}
NOMES_SENSIVEIS = {"agents.md", "claude.md"}


class PlanoInvalido(ValueError):
    pass


def papeis():
    """CONHECIDOS e fronteiras vêm do hook de escrita: uma lista só."""
    caminho = Path(__file__).resolve().parents[1] / "hooks" / "guarda-escrita-papel.py"
    spec = importlib.util.spec_from_file_location("guarda_escrita_papel", caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def texto(valor, campo):
    if not isinstance(valor, str) or not valor.strip():
        raise PlanoInvalido(f"{campo} deve ser texto não vazio")
    return valor


def sensivel(caminho):
    baixo = caminho.casefold()
    partes = baixo.split("/")
    return (baixo.startswith(PREFIXOS_SENSIVEIS) or partes[-1] in NOMES_SENSIVEIS
            or bool(SEGMENTOS_SENSIVEIS & set(partes)))


def normalizar_entrada(entrada):
    """Devolve (caminho sem `/**`, é_glob) ou recusa."""
    if not isinstance(entrada, str) or not entrada:
        raise PlanoInvalido("arquivo deve ser texto não vazio")
    glob = entrada.endswith("/**")
    caminho = entrada[:-3] if glob else entrada
    partes = caminho.split("/")
    if (any(unicodedata.category(c).startswith("C") for c in entrada) or "\\" in caminho
            or any(c in caminho for c in "*?[") or any(p in ("", ".", "..") for p in partes)
            or re.match(r"[A-Za-z]:", caminho)):
        raise PlanoInvalido(f"caminho inválido (POSIX relativo; glob só dir/**): {entrada!r}")
    baixas = [p.casefold() for p in partes]
    if ".git" in baixas or baixas[:2] == [".puck", "estado"]:
        raise PlanoInvalido(f"caminho proibido: {entrada}")
    if glob:
        base = caminho.casefold() + "/"
        if sensivel(base + "x") or any(prefixo.startswith(base) for prefixo in PREFIXOS_SENSIVEIS):
            raise PlanoInvalido(f"glob alcança caminho sensível; liste cada arquivo: {entrada}")
    return caminho, glob


def cobre(entrada, arquivo):
    """A entrada do plano autoriza o arquivo alterado? Sensível exige entrada literal."""
    if entrada.endswith("/**"):
        return not sensivel(arquivo) and arquivo.startswith(entrada[:-2])
    return entrada == arquivo


def sobrepoe(a, b):
    (ca, ga), (cb, gb) = a, b
    ca, cb = ca.casefold(), cb.casefold()
    return ca == cb or (ga and cb.startswith(ca + "/")) or (gb and ca.startswith(cb + "/"))


def na_fronteira(guarda, papel, caminho, glob):
    baixo = caminho.casefold()
    for veto in guarda.VETADOS.get(papel, ()):
        vetado = "/".join(veto).casefold()
        if baixo == vetado or baixo.startswith(vetado + "/") or (glob and vetado.startswith(baixo + "/")):
            return False
    if not glob and caminho in guarda.ARQUIVOS_RAIZ.get(papel, ()):
        return True
    return any((caminho + ("/" if glob else "")).startswith(prefixo + "/") for prefixo in guarda.FRONTEIRAS[papel])


def validar(dados, task=None):
    """Devolve {"arquivos": [...], "sensivel": bool} ou levanta PlanoInvalido."""
    if not isinstance(dados, dict) or set(dados) != CAMPOS:
        raise PlanoInvalido("o plano exige somente versao_esquema, task_id, objetivo e subtarefas")
    if type(dados["versao_esquema"]) is not int or dados["versao_esquema"] != 1:
        raise PlanoInvalido("versao_esquema deve ser 1")
    if not ID_TAREFA.match(texto(dados["task_id"], "task_id")) or (task and dados["task_id"] != task):
        raise PlanoInvalido("task_id inválido ou diferente da tarefa")
    texto(dados["objetivo"], "objetivo")
    subtarefas = dados["subtarefas"]
    if not isinstance(subtarefas, list) or not 1 <= len(subtarefas) <= LIMITE_ENTRADAS:
        raise PlanoInvalido(f"subtarefas deve ter de 1 a {LIMITE_ENTRADAS} itens")
    guarda = papeis()
    dependencias, entradas, arquivos = {}, [], []
    for sub in subtarefas:
        if not isinstance(sub, dict) or set(sub) != CAMPOS_SUBTAREFA:
            raise PlanoInvalido("subtarefa com campos ausentes ou desconhecidos")
        ident = sub["id"]
        if not isinstance(ident, str) or not ID_SUBTAREFA.match(ident):
            raise PlanoInvalido("id deve casar S[0-9]{1,3}")
        if ident in dependencias:
            raise PlanoInvalido(f"id repetido: {ident}")
        papel = sub["papel"]
        if not isinstance(papel, str) or papel not in guarda.CONHECIDOS:
            raise PlanoInvalido(f"{ident}: papel desconhecido")
        texto(sub["skill"], "skill")
        texto(sub["pronto"], "pronto")
        depende = sub["depende_de"]
        if not isinstance(depende, list) or any(not isinstance(d, str) for d in depende):
            raise PlanoInvalido(f"{ident}: depende_de deve ser lista de ids")
        dependencias[ident] = set(depende)
        if not isinstance(sub["arquivos"], list) or not sub["arquivos"]:
            raise PlanoInvalido(f"{ident}: arquivos deve ser lista não vazia")
        for entrada in sub["arquivos"]:
            nova = normalizar_entrada(entrada)
            if any(sobrepoe(nova, outra) for outra in entradas):
                raise PlanoInvalido(f"{ident}: sobreposição de arquivos em {entrada}")
            if papel in guarda.FRONTEIRAS and not na_fronteira(guarda, papel, *nova):
                raise PlanoInvalido(f"{ident}: {entrada} fora da fronteira de {papel}")
            entradas.append(nova)
            arquivos.append(entrada)
            if len(arquivos) > LIMITE_ENTRADAS:
                raise PlanoInvalido(f"no máximo {LIMITE_ENTRADAS} entradas de arquivos")
    if any(d - set(dependencias) for d in dependencias.values()):
        raise PlanoInvalido("dependência inexistente")
    pendentes = dict(dependencias)
    while pendentes:  # Kahn
        livres = [i for i, d in pendentes.items() if not d & set(pendentes)]
        if not livres:
            raise PlanoInvalido("dependências com ciclo")
        for ident in livres:
            del pendentes[ident]
    return {"arquivos": arquivos, "sensivel": any(sensivel(a) for a in arquivos)}


def _ler_fd(fd):
    with os.fdopen(fd, "rb") as fluxo:
        if not stat.S_ISREG(os.fstat(fluxo.fileno()).st_mode):
            raise OSError("não é arquivo regular")
        dados = fluxo.read(LIMITE_BYTES + 1)
    if len(dados) > LIMITE_BYTES:
        raise OSError("arquivo grande demais")
    return dados


def ler_bytes(caminho):
    """Arquivo regular, sem symlink na folha, até o limite. OSError quando não dá para ler."""
    return _ler_fd(os.open(caminho, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK))


def ler_bytes_projeto(raiz, relativo):
    """Como ler_bytes, sem symlink em nenhum componente abaixo da raiz."""
    return _ler_fd(open_project_file(raiz, relativo, os.O_RDONLY))


def interpretar(bruto, task=None):
    try:
        dados = json_sem_duplicatas(bruto.decode("utf-8"))
    except (ValueError, RecursionError) as erro:
        raise PlanoInvalido("JSON inválido") from erro
    return validar(dados, task)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("plano")
    parser.add_argument("--task", help="Exige este task_id.")
    args = parser.parse_args(argv)
    try:
        interpretar(ler_bytes(args.plano), args.task)
    except PlanoInvalido as erro:
        print(f"plano inválido: {erro}")
        return 1
    except Exception as erro:  # qualquer outra falha é erro, nunca aprovação nem reprovação
        print(f"erro ao validar o plano: {erro}", file=sys.stderr)
        return 2
    print("plano válido")
    return 0


if __name__ == "__main__":
    sys.exit(main())
