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
import errno
import json
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata

VINCULO = "docs/design/figma.json"
VINCULO_PARTES = ("docs", "design", "figma.json")
LIMITE = 256 * 1024
MAX_ITENS = 500
CAMPOS = {"documento", "fonte", "file_key", "node_id", "finalidade", "sincronizado_em"}
FONTES = ("repositorio", "figma")
FILE_KEY = re.compile(r"[A-Za-z0-9]{8,64}\Z")
NODE_ID = re.compile(r"[0-9]{1,10}:[0-9]{1,10}\Z")
SHA = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
CAMINHO = re.compile(r"[A-Za-z0-9._/@+-]{1,240}\Z")
FLAGS_DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


class Invalido(Exception):
    pass


def sem_duplicatas(pares):
    chaves = [k for k, _ in pares]
    if len(chaves) != len(set(chaves)):
        raise Invalido("chave duplicada no JSON")
    return dict(pares)


def _abrir_componentes(raiz, partes, permitir_ausente=False):
    """Percorre `partes` sob `raiz` via dir_fd + O_NOFOLLOW; devolve fd do arquivo final ou None se ausente."""
    fd = os.open(raiz, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        for parte in partes[:-1]:
            try:
                proximo = os.open(parte, FLAGS_DIR, dir_fd=fd)
            except FileNotFoundError:
                if permitir_ausente:
                    return None
                raise
            os.close(fd)
            fd = proximo
        try:
            alvo = os.open(partes[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=fd)
        except FileNotFoundError:
            if permitir_ausente:
                return None
            raise
        os.close(fd)
        fd = -1
        return alvo
    finally:
        if fd >= 0:
            os.close(fd)


def ler(raiz):
    try:
        fd = _abrir_componentes(raiz, VINCULO_PARTES, permitir_ausente=True)
    except OSError as erro:
        if erro.errno in (errno.ELOOP, errno.ENOTDIR):
            raise Invalido(f"{VINCULO} passa por symlink ou caminho inválido") from None
        raise Invalido(f"não foi possível abrir {VINCULO}: {erro.strerror}") from None
    if fd is None:
        return None
    with os.fdopen(fd, "rb") as arquivo:
        info = os.fstat(arquivo.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise Invalido(f"{VINCULO} não é arquivo regular")
        bruto = arquivo.read(LIMITE + 1)
    if len(bruto) > LIMITE:
        raise Invalido(f"{VINCULO} maior que {LIMITE // 1024} KiB")
    try:
        return json.loads(bruto.decode("utf-8"), object_pairs_hook=sem_duplicatas)
    except (ValueError, UnicodeError, RecursionError) as erro:
        raise Invalido(f"{VINCULO} não é JSON válido: {str(erro)[:80]}") from None


def documento_ok(raiz, documento):
    if not isinstance(documento, str) or not CAMINHO.match(documento):
        return "documento fora do formato de caminho relativo"
    if documento.startswith("/"):
        return "documento fora do repositório"
    partes = documento.split("/")
    if not partes or any(p in ("", ".", "..") for p in partes) or partes[0].lower() in (".git", ".puck"):
        return "documento fora do repositório"
    try:
        fd = _abrir_componentes(raiz, partes, permitir_ausente=False)
    except FileNotFoundError:
        return "documento ausente"
    except OSError as erro:
        if erro.errno == errno.ELOOP:
            return "documento passa por symlink"
        if erro.errno == errno.ENOTDIR:
            return "documento não é arquivo regular"
        return "documento ilegível"
    try:
        info = os.fstat(fd)
        return None if stat.S_ISREG(info.st_mode) else "documento não é arquivo regular"
    finally:
        os.close(fd)


def validar(raiz, dados):
    if (not isinstance(dados, dict) or set(dados) != {"versao", "itens"}
            or type(dados["versao"]) is not int or dados["versao"] != 1):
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
        chave_ok = isinstance(item["file_key"], str) and FILE_KEY.match(item["file_key"]) is not None
        if not chave_ok:
            erros.append(f"{rotulo}: file_key fora do formato")
        no_ok = isinstance(item["node_id"], str) and NODE_ID.match(item["node_id"]) is not None
        if not no_ok:
            erros.append(f"{rotulo}: node_id deve ser N:N (a URL usa N-N; troque o hífen por dois-pontos)")
        finalidade = item["finalidade"]
        if (not isinstance(finalidade, str) or not 1 <= len(finalidade) <= 120
                or not finalidade.strip()
                or any(unicodedata.category(c) in ("Cc", "Cf") for c in finalidade)):
            erros.append(f"{rotulo}: finalidade precisa ter de 1 a 120 caracteres, sem controle ou bidi")
        if item["sincronizado_em"] is not None and (
                not isinstance(item["sincronizado_em"], str) or not SHA.match(item["sincronizado_em"])):
            erros.append(f"{rotulo}: sincronizado_em deve ser SHA de commit ou null")
        problema = documento_ok(raiz, item["documento"])
        if problema:
            erros.append(f"{rotulo}: {problema}")
        if chave_ok and no_ok:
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
