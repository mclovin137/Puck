#!/usr/bin/env python3
"""Conferir requisito -> caso de teste -> card de um PRD. Saída: 0 válido, 1 inválido, 2 erro."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import especificacao  # noqa: E402

ARGUMENTOS = [("--prd", {"required": True}), ("--cards", {"required": True})]


def validar(args):
    return especificacao.rastrear(args.raiz, args.prd, args.cards)


if __name__ == "__main__":
    sys.exit(especificacao.executar(__doc__, ARGUMENTOS, validar))
