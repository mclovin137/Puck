#!/usr/bin/env python3
"""INC-08 (rascunho): liga card → PR → trace sem copiar conteúdo.

O corpo do PR declara uma única linha `Card: T-NNN` ou `Sem card: <motivo>`. Com card, o script lê
`<raiz>/.puck/traces/<T-NNN>.jsonl` (esquema 1, validado por registrar-trace) e devolve um resumo só com
identificadores, contagens e enums, próprio para ir ao Plane ou ao PR. Nada de texto livre do trace existe
para copiar; o motivo de "Sem card" não entra no resumo.

    rastrear-card.py --corpo <arquivo|-> [--raiz .] [--exigir-trace]
Saída: 0 vínculo válido, 1 vínculo inválido ou trace ausente com --exigir-trace, 2 erro de uso ou leitura.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location("registrar_trace_rastro", Path(__file__).with_name("registrar-trace.py"))
trace = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(trace)

CARD = re.compile(r"^Card:[ \t]*(T-[0-9]{3})[ \t]*$", re.M)
SEM_CARD = re.compile(r"^Sem card:[ \t]*(\S.{8,198}\S)[ \t]*$", re.M)
QUALQUER = re.compile(r"^(?:Card|Sem card):", re.M | re.I)
LIMITE_CORPO = 64 * 1024


def declaracao(corpo):
    """('card', id) | ('sem-card', None); ValueError com motivo quando ausente, repetida ou malformada."""
    cards, sem, todas = CARD.findall(corpo), SEM_CARD.findall(corpo), QUALQUER.findall(corpo)
    if len(todas) != 1 or len(cards) + len(sem) != 1:
        raise ValueError("o corpo do PR precisa de exatamente uma linha `Card: T-NNN` ou `Sem card: <motivo de 10 a 200 caracteres>`")
    return ("card", cards[0]) if cards else ("sem-card", None)


def resumo(eventos):
    etapas, gates = [], {}
    for ev in eventos:
        if ev["etapa"] and ev["etapa"] not in etapas:
            etapas.append(ev["etapa"])
        if ev["evento"] == "gate" and ev["gate"]:
            gates[ev["gate"]] = ev["gate_resultado"]
    reprovados = sum(1 for ev in eventos if ev["evento"] == "gate" and ev["gate_resultado"] == "reprovado")
    return {"fluxo": eventos[0]["fluxo"], "eventos": len(eventos), "etapas": etapas, "gates": gates,
            "gates_reprovados": reprovados, "ultimo_evento": eventos[-1]["evento"], "head": eventos[-1]["head"],
            "concluida": eventos[-1]["evento"] == "concluir"}


def rastrear(corpo, raiz, exigir_trace):
    tipo, card = declaracao(corpo)
    if tipo == "sem-card":
        return 0, {"vinculo": "sem-card"}
    pasta = trace.pasta_traces(raiz)
    caminho = pasta / f"{card}.jsonl" if pasta else None
    if caminho is None or not caminho.is_file() or caminho.is_symlink():
        return (1 if exigir_trace else 0), {"vinculo": "card", "card": card, "trace": "ausente"}
    eventos = trace.ler(caminho, card)
    if not eventos:
        return (1 if exigir_trace else 0), {"vinculo": "card", "card": card, "trace": "vazio"}
    return 0, {"vinculo": "card", "card": card, "trace": "valido", **resumo(eventos)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    parser.add_argument("--corpo", required=True, help="arquivo com o corpo do PR, ou - para stdin")
    parser.add_argument("--raiz", type=Path, default=Path("."))
    parser.add_argument("--exigir-trace", action="store_true", help="falha se o card não tiver trace")
    args = parser.parse_args(argv)
    try:
        bruto = sys.stdin.buffer.read(LIMITE_CORPO + 1) if args.corpo == "-" else Path(args.corpo).read_bytes()[:LIMITE_CORPO + 1]
        if len(bruto) > LIMITE_CORPO:
            raise ValueError("corpo do PR acima de 64 KiB")
        codigo, saida = rastrear(bruto.decode("utf-8"), args.raiz.resolve(), args.exigir_trace)
    except (ValueError, UnicodeError) as erro:
        print(f"vínculo inválido: {erro}", file=sys.stderr)
        return 1
    except (OSError, trace.TraceInvalido) as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    print(json.dumps(saida, ensure_ascii=False, sort_keys=True))
    return codigo


if __name__ == "__main__":
    sys.exit(main())
