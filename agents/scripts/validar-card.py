#!/usr/bin/env python3
"""Conferir um card (caminho relativo à raiz). Saída: 0 válido, 1 inválido, 2 erro."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import especificacao  # noqa: E402


def validar(args):
    conteudo = especificacao.ler(args.raiz, args.card)
    return especificacao.validar_card(args.raiz, args.card, conteudo)


if __name__ == "__main__":
    sys.exit(especificacao.executar(__doc__, [("card", {})], validar))
