#!/usr/bin/env python3
"""Sugere papel, skill e fluxo a partir do estado do card no Plane (proposta de 14/12/2026, rascunho).

    sugerir-gatilho.py --estado "Refinando"
Imprime JSON {"estado", "acao": null | {"papel", "skill", "fluxo"}}. Só sugere: não chama o Plane,
não inicia fluxo nem muda estado. Saída: 0 sugestão (inclusive "nada a fazer"), 2 estado desconhecido ou
tabela inválida. A tabela fica em agents/skills/gerir-quadro/gatilhos.json e usa os estados de politica-quadro.py.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
AQUI = Path(__file__).resolve().parent
TABELA = AQUI.parent / "skills" / "gerir-quadro" / "gatilhos.json"
PAPEIS = {"oraculo", "sherlock", "yoda", "zima-blue", "severino", "patrick-jane", "neo", "mcqueen", "jarvis",
          "mr-robot", "tyrion", "spock"}


def estados_do_quadro():
    spec = importlib.util.spec_from_file_location("politica_quadro_gatilho", AQUI / "politica-quadro.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo.STATES


def carregar(tabela=TABELA):
    dados = json.loads(Path(tabela).read_text(encoding="utf-8"))
    estados = dados.get("estados") if isinstance(dados, dict) and dados.get("versao_esquema") == 1 else None
    if not isinstance(estados, dict) or set(estados) != set(estados_do_quadro()):
        raise ValueError("gatilhos.json deve cobrir exatamente os estados de politica-quadro.py")
    skills = {p.name for pasta in (AQUI.parent / "skills", AQUI.parent / "plugins" / "fluxo" / "skills")
              if pasta.is_dir() for p in pasta.iterdir() if p.is_dir()}
    fluxos = {p.stem for p in (AQUI.parent / "fluxos").glob("*.json")}
    for estado, acao in estados.items():
        if acao is None:
            continue
        if (not isinstance(acao, dict) or set(acao) != {"papel", "skill", "fluxo"} or acao["papel"] not in PAPEIS
                or (acao["skill"] is not None and acao["skill"] not in skills)
                or (acao["fluxo"] is not None and acao["fluxo"] not in fluxos)):
            raise ValueError(f"ação inválida para o estado {estado}")
    return estados


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    parser.add_argument("--estado", required=True)
    args = parser.parse_args(argv)
    try:
        estados = carregar()
    except (OSError, ValueError) as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    if args.estado not in estados:
        print(f"erro: estado desconhecido; use um de: {', '.join(estados)}", file=sys.stderr)
        return 2
    print(json.dumps({"estado": args.estado, "acao": estados[args.estado]}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
