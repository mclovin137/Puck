#!/usr/bin/env python3
"""Lê `.puck-quadro.json` na raiz do projeto (rascunho v1.15.0): o quadro está ligado e em qual ferramenta.

    quadro-config.py [--raiz .]
Imprime JSON {"ligado": bool, "ferramenta": "plane"|null, "origem": "arquivo"|"ausente"}.
Saída: 0 lido (inclusive ausente = desligado), 2 arquivo inválido, link simbólico ou ilegível.
O arquivo é criado por `aplicar-template-projeto.py` em projeto novo; ausência significa quadro desligado.
"""
import argparse
import json
import os
from pathlib import Path
import stat
import sys

NOME = ".puck-quadro.json"
FERRAMENTAS = ("plane",)
LIMITE = 4096


class ConfigInvalida(ValueError):
    pass


def ler_config(raiz):
    caminho = Path(raiz) / NOME
    if not os.path.lexists(caminho):
        return {"ligado": False, "ferramenta": None, "origem": "ausente"}
    try:
        fd = os.open(caminho, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError as erro:
        raise ConfigInvalida(f"{NOME}: não abre sem seguir link ({erro.strerror})") from None
    with os.fdopen(fd, "rb") as arquivo:
        if not stat.S_ISREG(os.fstat(arquivo.fileno()).st_mode):
            raise ConfigInvalida(f"{NOME}: não é arquivo regular")
        bruto = arquivo.read(LIMITE + 1)
    if len(bruto) > LIMITE:
        raise ConfigInvalida(f"{NOME}: acima de {LIMITE} bytes")
    try:
        dados = json.loads(bruto.decode("utf-8"))
    except (ValueError, UnicodeError):
        raise ConfigInvalida(f"{NOME}: JSON inválido") from None
    if (not isinstance(dados, dict) or set(dados) != {"version", "enabled", "ferramenta"} or dados["version"] != 1
            or type(dados["version"]) is not int or type(dados["enabled"]) is not bool
            or dados["ferramenta"] not in FERRAMENTAS):
        raise ConfigInvalida(f'{NOME}: use {{"version": 1, "enabled": true|false, "ferramenta": "plane"}}')
    return {"ligado": dados["enabled"], "ferramenta": dados["ferramenta"], "origem": "arquivo"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    parser.add_argument("--raiz", type=Path, default=Path("."))
    args = parser.parse_args(argv)
    try:
        print(json.dumps(ler_config(args.raiz.resolve()), ensure_ascii=False, sort_keys=True))
    except ConfigInvalida as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
