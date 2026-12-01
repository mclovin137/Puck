#!/usr/bin/env python3
"""Valida o perfil do projeto (`.puck/perfil.json`) e mostra a composição com hash.

Uso: verificar-perfil.py [--raiz DIR] [--perfil ARQ] [--catalogo DIR] [--composicao]

O perfil só desliga itens do catálogo ou adiciona skills locais do projeto; o núcleo protegido
(`perfil/nucleo-protegido.json`) não pode ser desligado. Perfil ausente equivale a perfil vazio.
Somente leitura: não executa nada do projeto e não escreve arquivos.
Saída: 0 válido, 1 perfil recusado, 2 erro de uso ou catálogo/núcleo malformado.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

CATEGORIAS = ("skills", "hooks", "gates", "papeis")
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
ID_SKILL_LOCAL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")
LIMITE_BYTES = 64 * 1024
PADRAO_CATALOGO = Path(__file__).resolve().parents[1]


class PerfilInvalido(Exception):
    pass


class CatalogoInvalido(Exception):
    pass


def _sem_duplicadas(pares: list) -> dict:
    chaves = [k for k, _ in pares]
    repetida = next((k for k in chaves if chaves.count(k) > 1), None)
    if repetida is not None:
        raise ValueError(f"chave duplicada {repetida!r}")
    return dict(pares)


def _decodificar(texto: str, erro: type[Exception], rotulo: str) -> object:
    try:
        return json.loads(texto, object_pairs_hook=_sem_duplicadas)
    except ValueError as causa:
        detalhe = "chave duplicada" if "duplicada" in str(causa) else "JSON ilegível"
        raise erro(f"{rotulo}: {detalhe}") from None


def _ler(caminho: Path, erro: type[Exception], rotulo: str) -> object:
    """Lê JSON sem seguir link simbólico, com limite de tamanho e uma só abertura."""
    try:
        if not stat.S_ISREG(os.lstat(caminho).st_mode):
            raise erro(f"{rotulo}: não é arquivo regular")
        fd = os.open(caminho, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError:
        raise erro(f"{rotulo}: ilegível ou link simbólico") from None
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise erro(f"{rotulo}: não é arquivo regular")
    with os.fdopen(fd, "rb") as arq:
        bruto = arq.read(LIMITE_BYTES + 1)
    if len(bruto) > LIMITE_BYTES:
        raise erro(f"{rotulo}: grande demais (limite 64 KB)")
    try:
        return _decodificar(bruto.decode("utf-8"), erro, rotulo)
    except UnicodeDecodeError:
        raise erro(f"{rotulo}: JSON ilegível") from None


def carregar_perfil(caminho: Path) -> dict:
    if caminho.parent.is_symlink() or caminho.is_symlink():
        raise PerfilInvalido("perfil ou sua pasta é link simbólico")
    if not caminho.exists():
        return {"versao_esquema": 1}
    dados = _ler(caminho, PerfilInvalido, "perfil")
    if not isinstance(dados, dict):
        raise PerfilInvalido("perfil deve ser um objeto JSON")
    return dados


def _validar_nucleo(nucleo: object, catalogo: dict) -> dict[str, set[str]]:
    if not isinstance(nucleo, dict):
        raise CatalogoInvalido("núcleo protegido deve ser objeto")
    if type(nucleo.get("versao_esquema")) is not int or nucleo["versao_esquema"] != 1:
        raise CatalogoInvalido("núcleo protegido: versao_esquema deve ser 1")
    if set(nucleo) != {"versao_esquema", *CATEGORIAS}:
        raise CatalogoInvalido("núcleo protegido: chaves devem ser versao_esquema, skills, hooks, gates e papeis")
    resultado: dict[str, set[str]] = {}
    for categoria in CATEGORIAS:
        itens = nucleo[categoria]
        if not isinstance(itens, list) or not itens:
            raise CatalogoInvalido(f"núcleo protegido: {categoria} deve ser lista não vazia")
        for item in itens:
            if not isinstance(item, str) or not ID.fullmatch(item):
                raise CatalogoInvalido(f"núcleo protegido: item inválido em {categoria}")
            if item not in catalogo[categoria]:
                raise CatalogoInvalido(f"núcleo protegido: {categoria} cita {item!r}, ausente do catálogo")
        resultado[categoria] = set(itens)
    return resultado


def carregar_catalogo(catalogo: Path) -> dict:
    try:
        skills = {p.parent.name for p in (catalogo / "skills").glob("*/SKILL.md")}
        papeis = {p.stem for p in (catalogo / "agentes").glob("*.md") if p.stem != "README"}
        pasta_hooks = catalogo / "hooks"
        hooks = {p.name for p in pasta_hooks.iterdir() if p.is_file() and p.name != "README.md"} \
            if pasta_hooks.is_dir() else set()
        gates: set[str] = set()
        for fluxo in sorted((catalogo / "fluxos").glob("*.json")):
            dados = _ler(fluxo, CatalogoInvalido, f"fluxo {fluxo.name}")
            etapas = dados.get("etapas", []) if isinstance(dados, dict) else []
            for etapa in etapas if isinstance(etapas, list) else []:
                lista = etapa.get("gates", []) if isinstance(etapa, dict) else []
                if isinstance(lista, list):
                    gates.update(g for g in lista if isinstance(g, str))
    except OSError as causa:
        raise CatalogoInvalido(f"catálogo ilegível ({type(causa).__name__})") from None
    parcial = {"skills": skills, "hooks": hooks, "gates": gates, "papeis": papeis}
    nucleo = _ler(catalogo / "perfil" / "nucleo-protegido.json", CatalogoInvalido, "núcleo protegido")
    return {**parcial, "nucleo": _validar_nucleo(nucleo, parcial)}


def _lista(valor: object, rotulo: str, padrao: re.Pattern = ID) -> list[str]:
    if not isinstance(valor, list):
        raise PerfilInvalido(f"{rotulo}: deve ser uma lista")
    itens: list[str] = []
    for item in valor:
        if not isinstance(item, str):
            raise PerfilInvalido(f"{rotulo}: itens devem ser texto")
        if not padrao.fullmatch(item):
            raise PerfilInvalido(f"{rotulo}: identificador inválido {item!r}")
        if item in itens:
            raise PerfilInvalido(f"{rotulo}: item duplicado {item!r}")
        itens.append(item)
    return itens


def _bloco(perfil: dict, nome: str, permitidas: tuple[str, ...], padrao: re.Pattern = ID) -> dict[str, list[str]]:
    if nome not in perfil:
        return {}
    bloco = perfil[nome]
    if not isinstance(bloco, dict):
        raise PerfilInvalido(f"{nome}: deve ser objeto")
    extras = set(bloco) - set(permitidas)
    if extras:
        raise PerfilInvalido(f"{nome}: chave não permitida {sorted(extras)[0]!r}")
    return {c: _lista(bloco[c], f"{nome}.{c}", padrao) for c in bloco}


def _confinado(raiz: Path, item: str) -> Path:
    """Pasta da skill local, sem link simbólico em nenhum componente abaixo da raiz."""
    atual = raiz
    for parte in ("agents", "skills", item):
        atual = atual / parte
        if atual.is_symlink():
            raise PerfilInvalido(f"skills: {item} passa por link simbólico")
    return atual


def verificar(perfil: dict, catalogo: dict, raiz: Path) -> dict:
    if type(perfil.get("versao_esquema")) is not int or perfil["versao_esquema"] != 1:
        raise PerfilInvalido("versao_esquema deve ser 1")
    extras = set(perfil) - {"versao_esquema", "desligar", "adicionar", "sobrescrever"}
    if extras:
        raise PerfilInvalido(f"chave não permitida {sorted(extras)[0]!r}")
    desligar = _bloco(perfil, "desligar", CATEGORIAS)
    adicionar = _bloco(perfil, "adicionar", ("skills",), ID_SKILL_LOCAL)
    sobrescrever = _bloco(perfil, "sobrescrever", ("skills",), ID_SKILL_LOCAL)
    for categoria, itens in desligar.items():
        for item in itens:
            if item in catalogo["nucleo"][categoria]:
                raise PerfilInvalido(f"{categoria}: {item} está no núcleo protegido e não pode ser desligado")
            if item not in catalogo[categoria]:
                raise PerfilInvalido(f"{categoria}: {item} desconhecido no catálogo")
    existentes = {s.casefold() for s in catalogo["skills"]}
    locais = []
    for item in adicionar.get("skills", []):
        if item.casefold() in existentes:
            raise PerfilInvalido(f"skills: {item} já existe no catálogo")
        pasta = _confinado(raiz, item)
        if (pasta / "SKILL.md").is_symlink():
            raise PerfilInvalido(f"skills: {item} passa por link simbólico")
        if not (pasta / "SKILL.md").is_file():
            raise PerfilInvalido(f"skills: {item} não encontrada em agents/skills do projeto")
        locais.append(item)
    sobrescritas = []
    for item in sobrescrever.get("skills", []):
        if item in catalogo["nucleo"]["skills"]:
            raise PerfilInvalido(f"skills: {item} está no núcleo protegido e não pode ser sobrescrita")
        if item not in catalogo["skills"]:
            raise PerfilInvalido(f"skills: {item} desconhecida no catálogo (use adicionar para skill nova)")
        if item in desligar.get("skills", []):
            raise PerfilInvalido(f"skills: {item} não pode estar em desligar e em sobrescrever")
        pasta = _confinado(raiz, item)
        if (pasta / "SKILL.md").is_symlink():
            raise PerfilInvalido(f"skills: {item} passa por link simbólico")
        if not (pasta / "SKILL.md").is_file():
            raise PerfilInvalido(f"skills: {item} não encontrada em agents/skills do projeto")
        sobrescritas.append(item)
    comp = {c: sorted(catalogo[c] - set(desligar.get(c, []))) for c in CATEGORIAS}
    comp["skills"] = sorted(set(comp["skills"]) | set(locais))
    comp["sobrescritas"] = sorted(sobrescritas)
    return comp


def hash_composicao(composicao: dict) -> str:
    campos = {c: composicao[c] for c in (*CATEGORIAS, "sobrescritas")}
    canonico = json.dumps(campos, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonico.encode("utf-8")).hexdigest()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raiz", type=Path, default=Path.cwd())
    ap.add_argument("--perfil", type=Path)
    ap.add_argument("--catalogo", type=Path, default=PADRAO_CATALOGO)
    ap.add_argument("--composicao", action="store_true")
    args = ap.parse_args(argv)
    try:
        catalogo = carregar_catalogo(args.catalogo)
        perfil = carregar_perfil(args.perfil or args.raiz / ".puck" / "perfil.json")
        comp = verificar(perfil, catalogo, args.raiz)
    except CatalogoInvalido as erro:
        print(f"catálogo inválido: {erro}", file=sys.stderr)
        return 2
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
