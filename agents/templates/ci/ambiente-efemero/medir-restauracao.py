#!/usr/bin/env python3
"""Confere a evidência sintética de restauração do RF13."""
import argparse
import json
import re
import sys

LIMITE_ENTRADA = 16 * 1024
LIMITE_INTEIRO = 2**63 - 1


def objeto_sem_duplicatas(pares):
    objeto = dict(pares)
    if len(objeto) != len(pares):
        raise ValueError("chave JSON duplicada")
    return objeto


def exigir_campos(objeto, campos, nome):
    if not isinstance(objeto, dict) or objeto.keys() != set(campos.split()):
        raise ValueError(f"campos inválidos em {nome}")


def inteiro(valor):
    return type(valor) is int and 0 <= valor <= LIMITE_INTEIRO


def formato(valor, padrao):
    return isinstance(valor, str) and re.fullmatch(padrao, valor) is not None


def validar(prova):
    exigir_campos(
        prova,
        "versao_esquema commit imagem ultima_confirmada ponto_recuperado "
        "perda_ms pronto_ms sha256_restaurado metas",
        "evidência",
    )
    if type(prova["versao_esquema"]) is not int or prova["versao_esquema"] != 1:
        raise ValueError("versao_esquema deve ser 1")
    if not formato(prova["commit"], r"[0-9a-f]{40}") or not formato(prova["imagem"], r"sha256:[0-9a-f]{64}"):
        raise ValueError("commit ou imagem inválidos")

    ultima = prova["ultima_confirmada"]
    recuperado = prova["ponto_recuperado"]
    metas = prova["metas"]
    exigir_campos(ultima, "sequencia instante_ms", "ultima_confirmada")
    exigir_campos(recuperado, "sequencia instante_ms sha256", "ponto_recuperado")
    exigir_campos(metas, "rpo_ms rto_ms", "metas")
    if not all(inteiro(valor) for valor in (
        ultima["sequencia"], ultima["instante_ms"], recuperado["sequencia"],
        recuperado["instante_ms"], prova["perda_ms"], prova["pronto_ms"],
        *metas.values(),
    )):
        raise ValueError("sequências, tempos e metas devem ser inteiros não negativos")
    if not (1 <= recuperado["sequencia"] <= ultima["sequencia"]):
        raise ValueError("sequências incompatíveis")
    if not (recuperado["instante_ms"] <= ultima["instante_ms"] <= prova["perda_ms"] <= prova["pronto_ms"]):
        raise ValueError("instantes fora de ordem")
    if recuperado["sequencia"] == ultima["sequencia"] and recuperado["instante_ms"] != ultima["instante_ms"]:
        raise ValueError("a mesma escrita deve ter o mesmo instante")
    if not all(formato(valor, r"[0-9a-f]{64}") for valor in (recuperado["sha256"], prova["sha256_restaurado"])):
        raise ValueError("checksums SHA-256 inválidos")


def avaliar(prova):
    ultima = prova["ultima_confirmada"]
    recuperado = prova["ponto_recuperado"]
    metas = prova["metas"]
    conferidos = recuperado["sha256"] == prova["sha256_restaurado"]
    medicoes = dict.fromkeys(("rpo_ms", "rto_ms", "registros_perdidos"))
    aprovado = False
    if conferidos:
        medicoes.update(
            rpo_ms=ultima["instante_ms"] - recuperado["instante_ms"],
            rto_ms=prova["pronto_ms"] - prova["perda_ms"],
            registros_perdidos=ultima["sequencia"] - recuperado["sequencia"],
        )
        aprovado = all(medicoes[indicador] <= meta for indicador, meta in metas.items())
    return {
        "versao_esquema": 1,
        "commit": prova["commit"],
        "imagem": prova["imagem"],
        "valores_conferidos": conferidos,
        "metas": metas,
        "medicoes": medicoes,
        "resultado": "aprovado" if aprovado else "reprovado",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Confere uma prova RF13 em JSON UTF-8 pela entrada padrão.")
    parser.parse_args(argv)
    try:
        entrada = sys.stdin.buffer.read(LIMITE_ENTRADA + 1)
        if len(entrada) > LIMITE_ENTRADA:
            raise ValueError("entrada acima de 16 KiB")
        prova = json.loads(entrada.decode("utf-8"), object_pairs_hook=objeto_sem_duplicatas)
    except (OSError, RecursionError, ValueError):
        print("Entrada inválida. Forneça um objeto JSON UTF-8 de até 16 KiB sem chaves duplicadas.", file=sys.stderr)
        return 2
    try:
        validar(prova)
    except ValueError as erro:
        print(f"Evidência RF13 inválida: {erro}", file=sys.stderr)
        return 2

    relatorio = avaliar(prova)
    print(json.dumps(relatorio, sort_keys=True))
    return 0 if relatorio["resultado"] == "aprovado" else 1


if __name__ == "__main__":
    sys.exit(main())
