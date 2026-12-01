#!/usr/bin/env python3
"""Valida o perfil do projeto (`.puck/perfil.json`) e mostra a composição com hash.

Uso: verificar-perfil.py [--raiz DIR] [--perfil ARQ] [--catalogo DIR] [--composicao]

O perfil só desliga itens do catálogo ou adiciona skills locais do projeto; o núcleo protegido
(`perfil/nucleo-protegido.json`) não pode ser desligado. Perfil ausente equivale a perfil vazio.
Somente leitura: não executa nada do projeto e não escreve arquivos.
Saída: 0 válido, 1 perfil recusado, 2 erro de uso.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

CATEGORIAS = ("skills", "hooks", "gates", "papeis")
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
LIMITE_BYTES = 64 * 1024
PADRAO_CATALOGO = Path(__file__).resolve().parents[1]


class PerfilInvalido(Exception):
    pass


def _json(caminho: Path, rotulo: str) -> object:
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as erro:
        raise PerfilInvalido(f"{rotulo}: JSON ilegível ({type(erro).__name__})") from None


def carregar_perfil(caminho: Path) -> dict:
    if caminho.is_symlink():
        raise PerfilInvalido("perfil é link simbólico")
    if not caminho.exists():
        return {"versao_esquema": 1}
    if not caminho.is_file():
        raise PerfilInvalido("perfil não é arquivo regular")
    if caminho.stat().st_size > LIMITE_BYTES:
        raise PerfilInvalido("perfil grande demais (limite 64 KB)")
    dados = _json(caminho, "perfil")
    if not isinstance(dados, dict):
        raise PerfilInvalido("perfil deve ser um objeto JSON")
    return dados


def carregar_catalogo(catalogo: Path) -> dict:
    skills = {p.parent.name for p in (catalogo / "skills").glob("*/SKILL.md")}
    papeis = {p.stem for p in (catalogo / "agentes").glob("*.md") if p.stem != "README"}
    hooks = {p.name for p in (catalogo / "hooks").iterdir() if p.is_file() and p.name != "README.md"} \
        if (catalogo / "hooks").is_dir() else set()
    gates: set[str] = set()
    for fluxo in sorted((catalogo / "fluxos").glob("*.json")):
        dados = _json(fluxo, f"fluxo {fluxo.name}")
        for etapa in dados.get("etapas", []) if isinstance(dados, dict) else []:
            gates.update(g for g in etapa.get("gates", []) if isinstance(g, str))
    nucleo = _json(catalogo / "perfil" / "nucleo-protegido.json", "núcleo protegido")
    if not isinstance(nucleo, dict):
        raise PerfilInvalido("núcleo protegido inválido")
    return {"skills": skills, "hooks": hooks, "gates": gates, "papeis": papeis,
            "nucleo": {c: set(nucleo.get(c, [])) for c in CATEGORIAS}}


def _lista(valor: object, rotulo: str) -> list[str]:
    if not isinstance(valor, list):
        raise PerfilInvalido(f"{rotulo}: deve ser uma lista")
    itens: list[str] = []
    for item in valor:
        if not isinstance(item, str):
            raise PerfilInvalido(f"{rotulo}: itens devem ser texto")
        if not ID.fullmatch(item):
            raise PerfilInvalido(f"{rotulo}: identificador inválido {item!r}")
        if item in itens:
            raise PerfilInvalido(f"{rotulo}: item duplicado {item!r}")
        itens.append(item)
    return itens


def _bloco(perfil: dict, nome: str, permitidas: tuple[str, ...]) -> dict[str, list[str]]:
    bloco = perfil.get(nome, {})
    if not isinstance(bloco, dict):
        raise PerfilInvalido(f"{nome}: deve ser objeto")
    extras = set(bloco) - set(permitidas)
    if extras:
        raise PerfilInvalido(f"{nome}: chave não permitida {sorted(extras)[0]!r}")
    return {c: _lista(bloco[c], f"{nome}.{c}") for c in bloco}


def verificar(perfil: dict, catalogo: dict, raiz: Path) -> dict:
    if perfil.get("versao_esquema") != 1:
        raise PerfilInvalido("versao_esquema deve ser 1")
    extras = set(perfil) - {"versao_esquema", "desligar", "adicionar"}
    if extras:
        raise PerfilInvalido(f"chave não permitida {sorted(extras)[0]!r}")
    desligar = _bloco(perfil, "desligar", CATEGORIAS)
    adicionar = _bloco(perfil, "adicionar", ("skills",))
    for categoria, itens in desligar.items():
        for item in itens:
            if item in catalogo["nucleo"][categoria]:
                raise PerfilInvalido(f"{categoria}: {item} está no núcleo protegido e não pode ser desligado")
            if item not in catalogo[categoria]:
                raise PerfilInvalido(f"{categoria}: {item} desconhecido no catálogo")
    locais = []
    for item in adicionar.get("skills", []):
        pasta = raiz / "agents" / "skills" / item
        if item in catalogo["skills"]:
            raise PerfilInvalido(f"skills: {item} já existe no catálogo")
        if pasta.is_symlink() or (pasta / "SKILL.md").is_symlink():
            raise PerfilInvalido(f"skills: {item} é link simbólico")
        if not (pasta / "SKILL.md").is_file():
            raise PerfilInvalido(f"skills: {item} não encontrada em agents/skills do projeto")
        locais.append(item)
    comp = {c: sorted(catalogo[c] - set(desligar.get(c, []))) for c in CATEGORIAS}
    comp["skills"] = sorted(set(comp["skills"]) | set(locais))
    return comp


def hash_composicao(composicao: dict) -> str:
    canonico = json.dumps({c: composicao[c] for c in CATEGORIAS}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonico.encode("utf-8")).hexdigest()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raiz", type=Path, default=Path.cwd())
    ap.add_argument("--perfil", type=Path)
    ap.add_argument("--catalogo", type=Path, default=PADRAO_CATALOGO)
    ap.add_argument("--composicao", action="store_true")
    args = ap.parse_args(argv)
    try:
        perfil = carregar_perfil(args.perfil or args.raiz / ".puck" / "perfil.json")
        comp = verificar(perfil, carregar_catalogo(args.catalogo), args.raiz)
    except PerfilInvalido as erro:
        print(f"perfil recusado: {erro}", file=sys.stderr)
        return 1
    if args.composicao:
        print(json.dumps({**comp, "hash": hash_composicao(comp)}, ensure_ascii=False, indent=2))
    else:
        print("perfil válido")
    return 0


if __name__ == "__main__":
    sys.exit(main())
