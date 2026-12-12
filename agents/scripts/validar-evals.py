#!/usr/bin/env python3
"""Valida a estrutura de um dataset local de evals; não executa os casos."""
import argparse
import json
from pathlib import Path
import re
import sys


DOMINIOS = frozenset({"seguranca", "desempenho", "qualidade", "documentacao"})
RISCOS = frozenset({"baixo", "medio", "alto", "critico"})
TEXTOS = ("id", "owner", "skill", "prompt")
LISTAS = ("expected", "forbidden", "critical_failures")
CAMPOS = frozenset((*TEXTOS, *LISTAS, "domain", "risk", "sources"))
LIMITE_BYTES = 8 * 1024 * 1024
LIMITE_PROFUNDIDADE = 64
# v1.17.0: casos de regressão (evals/regressao/<skill>.json) carregam o bloco `regressao` e são sanitizados.
CAUSAS = frozenset({"CTX_MISSING", "CTX_NOISE", "SKILL_ROUTING", "SKILL_RULE_GAP", "MODEL_CAPABILITY",
                    "REASONING_DEPTH", "TOOL_OR_ENV"})
CLASSIFICADORES = frozenset({"agente", "revisor", "dono"})
CAMPOS_REGRESSAO = frozenset({"causa", "classificado_por", "origem", "corrigido_em"})
ORIGEM = re.compile(r"(?:PR #[0-9]{1,6}|card (?:T-[0-9]{3,6}|[A-Z][A-Z0-9]{1,11}-[0-9]{1,6})|relato do dono)\Z")
SHA = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
# Dados reais que não podem entrar num caso: o caso é escrito do zero com dados sintéticos (D3).
PROIBIDOS = (
    ("caminho absoluto", re.compile(r"(?:^|[\s(\"'`])/(?:home|Users|root|etc|var|opt|srv|mnt|tmp)/")),
    ("caminho absoluto", re.compile(r"\b[A-Za-z]:\\")),
    ("e-mail", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("URL fora de example.*", re.compile(r"https?://(?!(?:[A-Za-z0-9-]+\.)*example\.(?:com|org|net)(?:[/:]|\b))")),
    ("chave de nuvem", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("token de serviço", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|xox[abprs]-[A-Za-z0-9-]{10,}|sk-[A-Za-z0-9_-]{20,})")),
    ("chave privada", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
)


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


def validar_regressao(caso, local):
    bloco = caso.get("regressao")
    if not isinstance(bloco, dict) or bloco.keys() != CAMPOS_REGRESSAO:
        return [f"{local}.regressao deve ter exatamente {', '.join(sorted(CAMPOS_REGRESSAO))}"]
    erros = []
    if bloco["causa"] not in CAUSAS:
        erros.append(f"{local}.regressao.causa fora da taxonomia do INC-01")
    if bloco["classificado_por"] not in CLASSIFICADORES:
        erros.append(f"{local}.regressao.classificado_por deve ser agente, revisor ou dono")
    if not isinstance(bloco["origem"], str) or not ORIGEM.match(bloco["origem"]):
        erros.append(f"{local}.regressao.origem deve ser 'PR #N', 'card ID' ou 'relato do dono'")
    corrigido = bloco["corrigido_em"]
    if corrigido is not None and (not isinstance(corrigido, str) or not SHA.match(corrigido)):
        erros.append(f"{local}.regressao.corrigido_em deve ser SHA de commit ou null")
    return erros


def sanitizacao(caso, local):
    textos = [("prompt", caso.get("prompt"))]
    for campo in LISTAS:
        valor = caso.get(campo)
        if isinstance(valor, list):
            textos += [(f"{campo}[{i}]", item) for i, item in enumerate(valor)]
    erros = []
    for campo, valor in textos:
        if not isinstance(valor, str):
            continue
        for nome, padrao in PROIBIDOS:
            if padrao.search(valor):
                erros.append(f"{local}.{campo} falha na sanitização: {nome}")
    return erros


def validar(documento, regressao=False):
    """Devolve erros determinísticos sem modificar o documento ou seguir fontes.

    Com `regressao=True` todo caso exige o bloco `regressao`; caso com o bloco é sempre sanitizado."""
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
        if regressao or "regressao" in caso:
            erros.extend(validar_regressao(caso, local))
            erros.extend(sanitizacao(caso, local))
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
    parser.add_argument("--regressao", action="store_true",
                        help="suíte de regressão: exige o bloco `regressao` e sanitização em todos os casos")
    args = parser.parse_args(argv)
    caminho = args.dataset
    try:
        _, dados = ler_dataset(caminho)
    except (OSError, UnicodeError, ValueError, RecursionError):
        print("ERRO: não foi possível ler JSON UTF-8 válido de até 8 MiB; "
              "confira arquivo, sintaxe, profundidade e chaves duplicadas.", file=sys.stderr)
        return 2
    erros = validar(dados, regressao=args.regressao)
    if erros:
        print("Dataset inválido:")
        for erro in erros:
            print(f"- {erro}")
        return 1
    if args.regressao:
        print(f"Integridade estrutural válida: {len(dados['cases'])} casos de regressão; sanitização conferida "
              "(caminhos, e-mails, URLs e padrões de segredo). Qualidade factual não foi avaliada.")
        return 0
    print(f"Integridade estrutural válida: {len(dados['cases'])} casos. "
          "Qualidade factual e sanitização não foram avaliadas.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
