#!/usr/bin/env python3
"""Valida a estrutura de um dataset local de evals; não executa os casos."""
import argparse
import json
from pathlib import Path
import sys


DOMINIOS = frozenset({"seguranca", "desempenho", "qualidade", "documentacao"})
RISCOS = frozenset({"baixo", "medio", "alto", "critico"})
TEXTOS = ("id", "owner", "skill", "prompt")
LISTAS = ("expected", "forbidden", "critical_failures")
CAMPOS = frozenset((*TEXTOS, *LISTAS, "domain", "risk", "sources"))
LIMITE_BYTES = 8 * 1024 * 1024
LIMITE_PROFUNDIDADE = 64


def texto(valor):
    return isinstance(valor, str) and bool(valor.strip())


def validar_fontes(fontes, prefixo):
    erros = []
    if not isinstance(fontes, list) or not fontes:
        return [f"{prefixo}.sources deve ser lista não vazia"]
    for indice, fonte in enumerate(fontes):
        local = f"{prefixo}.sources[{indice}]"
        if not isinstance(fonte, dict):
            erros.append(f"{local} deve ser objeto")
            continue
        if not (texto(fonte.get("locator")) or
                (texto(fonte.get("catalog_path")) and texto(fonte.get("item_id")))):
            erros.append(f"{local} requer locator ou catalog_path+item_id")
        url = fonte.get("url")
        if url is not None and (not isinstance(url, str) or not url.startswith("https://")):
            erros.append(f"{local}.url deve ser HTTPS ou null")
        if "section" in fonte and not texto(fonte["section"]):
            erros.append(f"{local}.section deve ser texto não vazio")
    return erros


def validar(documento):
    """Devolve erros determinísticos sem modificar o documento ou seguir fontes."""
    if not isinstance(documento, dict):
        return ["raiz deve ser objeto"]
    erros = []
    if type(documento.get("schema_version")) is not int or documento["schema_version"] != 1:
        erros.append("schema_version deve ser 1")
    casos = documento.get("cases")
    if not isinstance(casos, list) or not casos:
        return erros + ["cases deve ser lista não vazia"]
    ids = set()
    for indice, caso in enumerate(casos):
        local = f"cases[{indice}]"
        if not isinstance(caso, dict):
            erros.append(f"{local} deve ser objeto")
            continue
        ausentes = CAMPOS - caso.keys()
        if ausentes:
            erros.append(f"{local} sem campos: {', '.join(sorted(ausentes))}")
        for campo in TEXTOS:
            if not texto(caso.get(campo)):
                erros.append(f"{local}.{campo} deve ser texto não vazio")
        identificador = caso.get("id")
        if texto(identificador):
            if identificador in ids:
                erros.append(f"{local}.id duplicado")
            ids.add(identificador)
        for campo, opcoes in (("domain", DOMINIOS), ("risk", RISCOS)):
            valor = caso.get(campo)
            if not isinstance(valor, str) or valor not in opcoes:
                erros.append(f"{local}.{campo} inválido")
        for campo in LISTAS:
            valor = caso.get(campo)
            if not isinstance(valor, list) or any(not texto(item) for item in valor):
                erros.append(f"{local}.{campo} deve ser lista de textos não vazios")
        erros.extend(validar_fontes(caso.get("sources"), local))
    return erros


def objeto_sem_duplicatas(pares):
    objeto = {}
    for chave, valor in pares:
        if chave in objeto:
            raise ValueError("chave JSON duplicada")
        objeto[chave] = valor
    return objeto


def constante_invalida(_valor):
    raise ValueError("constante fora do padrão JSON")


def conferir_profundidade(documento):
    pendentes = [(documento, 1)]
    while pendentes:
        valor, nivel = pendentes.pop()
        if not isinstance(valor, (dict, list)):
            continue
        if nivel > LIMITE_PROFUNDIDADE:
            raise ValueError("profundidade maior que 64")
        filhos = valor.values() if isinstance(valor, dict) else valor
        pendentes.extend((filho, nivel + 1) for filho in filhos
                         if isinstance(filho, (dict, list)))


def decodificar_json(texto_json):
    dados = json.loads(texto_json, object_pairs_hook=objeto_sem_duplicatas,
                       parse_constant=constante_invalida)
    conferir_profundidade(dados)
    return dados


def ler_dataset(caminho):
    if not caminho.is_file():
        raise OSError("arquivo regular necessário")
    with caminho.open("rb") as arquivo:
        bruto = arquivo.read(LIMITE_BYTES + 1)
    if len(bruto) > LIMITE_BYTES:
        raise ValueError("dataset maior que 8 MiB")
    return bruto, decodificar_json(bruto.decode("utf-8"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path, help="arquivo JSON UTF-8 local (até 8 MiB)")
    caminho = parser.parse_args(argv).dataset
    try:
        _, dados = ler_dataset(caminho)
    except (OSError, UnicodeError, ValueError, RecursionError):
        print("ERRO: não foi possível ler JSON UTF-8 válido de até 8 MiB; "
              "confira arquivo, sintaxe, profundidade e chaves duplicadas.", file=sys.stderr)
        return 2
    erros = validar(dados)
    if erros:
        print("Dataset inválido:")
        for erro in erros:
            print(f"- {erro}")
        return 1
    print(f"Integridade estrutural válida: {len(dados['cases'])} casos. "
          "Qualidade factual e sanitização não foram avaliadas.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
