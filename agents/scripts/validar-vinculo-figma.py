#!/usr/bin/env python3
"""Valida docs/design/figma.json, o vínculo entre documentos do repositório e nós do Figma (v1.13.0, fatia 1).

Contrato (versao 1):
  {"versao": 1, "itens": [{"documento": "docs/...", "fonte": "repositorio" | "figma",
    "file_key": "...", "node_id": "12:34", "finalidade": "...", "sincronizado_em": "<sha do commit>" | null}]}

- `fonte`: quem manda. `repositorio` = o documento é a fonte e o Figma é projeção (diagramas);
  `figma` = o Figma é a fonte e o documento é o alvo da implementação (telas). Decisão do dono de 12/12/2026.
- `documento`: caminho relativo, sem `..`, sem symlink e existente no repositório.
- O par `file_key` + `node_id` não se repete.
- Offline: não chama o Figma nem a rede. `--repositorio-publico` só acrescenta o aviso de compartilhamento.

Uso: python3 validar-vinculo-figma.py [--raiz RAIZ] [--repositorio-publico]
Códigos: 0 válido (ou sem vínculo); 1 inválido; 2 erro de uso.
"""

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys

VINCULO = "docs/design/figma.json"
LIMITE = 256 * 1024
MAX_ITENS = 500
CAMPOS = {"documento", "fonte", "file_key", "node_id", "finalidade", "sincronizado_em"}
FONTES = ("repositorio", "figma")
FILE_KEY = re.compile(r"[A-Za-z0-9]{8,64}\Z")
NODE_ID = re.compile(r"[0-9]{1,10}:[0-9]{1,10}\Z")
SHA = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
CAMINHO = re.compile(r"[A-Za-z0-9._/@+-]{1,240}\Z")


class Invalido(Exception):
    pass


def sem_duplicatas(pares):
    chaves = [k for k, _ in pares]
    if len(chaves) != len(set(chaves)):
        raise Invalido("chave duplicada no JSON")
    return dict(pares)


def ler(raiz):
    caminho = raiz / VINCULO
    try:
        info = os.lstat(caminho)
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode):
        raise Invalido(f"{VINCULO} não é arquivo regular")
    if info.st_size > LIMITE:
        raise Invalido(f"{VINCULO} maior que {LIMITE // 1024} KiB")
    try:
        return json.loads(caminho.read_text(encoding="utf-8"), object_pairs_hook=sem_duplicatas)
    except (ValueError, UnicodeError, RecursionError) as erro:
        raise Invalido(f"{VINCULO} não é JSON válido: {str(erro)[:80]}") from None


def documento_ok(raiz, documento):
    if not isinstance(documento, str) or not CAMINHO.match(documento):
        return "documento fora do formato de caminho relativo"
    partes = PurePosixPath(documento).parts
    if documento.startswith("/") or ".." in partes or "." in partes or partes[0] in (".git", ".puck"):
        return "documento fora do repositório"
    atual = raiz
    for parte in partes:
        atual = atual / parte
        try:
            info = os.lstat(atual)
        except FileNotFoundError:
            return "documento ausente"
        if stat.S_ISLNK(info.st_mode):
            return "documento passa por symlink"
    return None if stat.S_ISREG(info.st_mode) else "documento não é arquivo regular"


def validar(raiz, dados):
    if not isinstance(dados, dict) or set(dados) != {"versao", "itens"} or dados["versao"] != 1:
        raise Invalido("raiz precisa ser {\"versao\": 1, \"itens\": [...]}")
    itens = dados["itens"]
    if not isinstance(itens, list) or len(itens) > MAX_ITENS:
        raise Invalido(f"itens precisa ser lista com até {MAX_ITENS} entradas")
    erros, vistos = [], set()
    for indice, item in enumerate(itens, 1):
        rotulo = f"item {indice}"
        if not isinstance(item, dict) or set(item) != CAMPOS:
            erros.append(f"{rotulo}: campos esperados {sorted(CAMPOS)}")
            continue
        if item["fonte"] not in FONTES:
            erros.append(f"{rotulo}: fonte deve ser repositorio ou figma")
        if not isinstance(item["file_key"], str) or not FILE_KEY.match(item["file_key"]):
            erros.append(f"{rotulo}: file_key fora do formato")
        if not isinstance(item["node_id"], str) or not NODE_ID.match(item["node_id"]):
            erros.append(f"{rotulo}: node_id deve ser N:N (a URL usa N-N; troque o hífen por dois-pontos)")
        finalidade = item["finalidade"]
        if (not isinstance(finalidade, str) or not 1 <= len(finalidade) <= 120
                or any(ord(c) < 32 for c in finalidade)):
            erros.append(f"{rotulo}: finalidade precisa ter de 1 a 120 caracteres, sem controle")
        if item["sincronizado_em"] is not None and (
                not isinstance(item["sincronizado_em"], str) or not SHA.match(item["sincronizado_em"])):
            erros.append(f"{rotulo}: sincronizado_em deve ser SHA de commit ou null")
        problema = documento_ok(raiz, item["documento"])
        if problema:
            erros.append(f"{rotulo}: {problema}")
        par = (item["file_key"], item["node_id"])
        if par in vistos:
            erros.append(f"{rotulo}: nó do Figma duplicado ({item['node_id']})")
        vistos.add(par)
    return len(itens), erros


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                     allow_abbrev=False)
    parser.add_argument("--raiz", default=".", help="raiz do repositório (padrão: diretório atual)")
    parser.add_argument("--repositorio-publico", action="store_true",
                        help="avisa que o vínculo citado num repositório público exige arquivo com compartilhamento restrito")
    args = parser.parse_args(argv)
    raiz = Path(args.raiz)
    if not raiz.is_dir():
        parser.error("--raiz precisa ser um diretório")
    try:
        dados = ler(raiz)
        if dados is None:
            print(f"OK: sem vínculo ({VINCULO} ausente).")
            return 0
        total, erros = validar(raiz, dados)
    except Invalido as erro:
        print(f"INVÁLIDO: {erro}", file=sys.stderr)
        return 1
    if erros:
        print("INVÁLIDO:\n" + "\n".join(f"- {e}" for e in erros), file=sys.stderr)
        return 1
    print(f"OK: {total} item(ns) no vínculo.")
    if args.repositorio_publico and total:
        print("AVISO: repositório público. Os arquivos citados precisam ter compartilhamento restrito no Figma;"
              " o file_key identifica o arquivo para quem lê o repositório.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
