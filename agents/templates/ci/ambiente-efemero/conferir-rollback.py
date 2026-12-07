#!/usr/bin/env python3
"""Confere a evidência sintética de rollback do RF13."""
import argparse
import json
import re
import sys

LIMITE_ENTRADA = 16 * 1024
ESTRATEGIAS = ("manter", "restaurar", "reverter_migracao")


def objeto_sem_duplicatas(pares):
    objeto = dict(pares)
    if len(objeto) != len(pares):
        raise ValueError("chave JSON duplicada")
    return objeto


def exigir_campos(objeto, campos, nome):
    if not isinstance(objeto, dict) or objeto.keys() != set(campos.split()):
        raise ValueError(f"campos inválidos em {nome}")


def formato(valor, padrao):
    return isinstance(valor, str) and re.fullmatch(padrao, valor) is not None


def validar(prova):
    exigir_campos(
        prova, "versao_esquema candidato anterior observado estrategia_dados saude leitura escrita",
        "evidência",
    )
    if type(prova["versao_esquema"]) is not int or prova["versao_esquema"] != 1:
        raise ValueError("versao_esquema deve ser 1")
    for campo in ("candidato", "anterior", "observado"):
        versao = prova[campo]
        exigir_campos(versao, "commit imagem", campo)
        if not formato(versao["commit"], r"[0-9a-f]{40}") or not formato(
            versao["imagem"], r"sha256:[0-9a-f]{64}"
        ):
            raise ValueError(f"commit ou imagem inválidos em {campo}")
    if prova["estrategia_dados"] not in ESTRATEGIAS:
        raise ValueError("estratégia de dados inválida")

    leitura, escrita = prova["leitura"], prova["escrita"]
    exigir_campos(leitura, "esperado observado", "leitura")
    exigir_campos(escrita, "chave_ausente_antes esperado relido", "escrita")
    if type(prova["saude"]) is not bool or type(escrita["chave_ausente_antes"]) is not bool:
        raise ValueError("saude e chave_ausente_antes devem ser booleanos")
    for esperado, coletado in (
        (leitura["esperado"], leitura["observado"]), (escrita["esperado"], escrita["relido"]),
    ):
        if not formato(esperado, r"[0-9a-f]{64}") or (
            coletado is not None and not formato(coletado, r"[0-9a-f]{64}")
        ):
            raise ValueError("checksum de valor inválido")


def avaliar(prova):
    candidato, anterior, observado = (prova[campo] for campo in ("candidato", "anterior", "observado"))
    leitura, escrita = prova["leitura"], prova["escrita"]
    verificacoes = {
        "versao_anterior": observado == anterior and all(
            anterior[campo] != candidato[campo] for campo in ("commit", "imagem")
        ),
        "saude": prova["saude"],
        "leitura": leitura["esperado"] == leitura["observado"],
        "escrita": escrita["chave_ausente_antes"] and escrita["esperado"] == escrita["relido"],
    }
    return {
        "versao_esquema": 1,
        "candidato": candidato,
        "anterior": anterior,
        "observado": observado,
        "estrategia_dados": prova["estrategia_dados"],
        "verificacoes": verificacoes,
        "resultado": "aprovado" if all(verificacoes.values()) else "reprovado",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Confere uma prova de rollback RF13 em JSON pela entrada padrão.")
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
        print(f"Evidência de rollback inválida: {erro}", file=sys.stderr)
        return 2

    relatorio = avaliar(prova)
    print(json.dumps(relatorio, sort_keys=True))
    return 0 if relatorio["resultado"] == "aprovado" else 1


if __name__ == "__main__":
    sys.exit(main())
