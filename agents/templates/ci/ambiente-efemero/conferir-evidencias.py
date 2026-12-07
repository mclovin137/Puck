#!/usr/bin/env python3
"""Confere se as evidências de estabilidade RF13 pertencem ao candidato."""
import argparse
import json
import re
import sys


LIMITE_ENTRADA = 16 * 1024
LIMITE_INTEIRO = 2**63 - 1
COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
IMAGEM = re.compile(r"sha256:[0-9a-f]{64}")
ETAPAS = "imagem subida migracao aplicacao saude e2e limpeza"
ESTADOS = ("ok", "falhou", "nao_executada", "tempo_esgotado", "interrompida", "erro_infraestrutura")
VERIFICACOES_ROLLBACK = "versao_anterior saude leitura escrita"


def objeto_sem_duplicatas(pares):
    objeto = dict(pares)
    if len(objeto) != len(pares):
        raise ValueError("chave duplicada")
    return objeto


def exigir_campos(objeto, campos):
    if not isinstance(objeto, dict) or objeto.keys() != set(campos.split()):
        raise ValueError("campos inválidos")


def conferir_esquema(relatorio, campos):
    exigir_campos(relatorio, "versao_esquema " + campos)
    if type(relatorio["versao_esquema"]) is not int or relatorio["versao_esquema"] != 1:
        raise ValueError("esquema inválido")


def identidade(commit, imagem):
    if not (isinstance(commit, str) and COMMIT.fullmatch(commit)
            and isinstance(imagem, str) and IMAGEM.fullmatch(imagem)):
        raise ValueError("identidade inválida")
    return {"commit": commit, "imagem": imagem}


def inteiro(valor):
    return type(valor) is int and 0 <= valor <= LIMITE_INTEIRO


def resultado_valido(resultado):
    if resultado not in ("aprovado", "reprovado"):
        raise ValueError("resultado inválido")
    return resultado == "aprovado"


def conferir_ambiente(relatorio, candidato):
    conferir_esquema(relatorio, "commit imagem etapas")
    observado = identidade(relatorio["commit"], relatorio["imagem"])
    etapas = relatorio["etapas"]
    exigir_campos(etapas, ETAPAS)
    if any(estado not in ESTADOS for estado in etapas.values()):
        raise ValueError("etapa inválida")
    return observado == candidato and all(estado == "ok" for estado in etapas.values())


def conferir_restauracao(relatorio, candidato, metas):
    conferir_esquema(relatorio, "commit imagem valores_conferidos metas medicoes resultado")
    observado = identidade(relatorio["commit"], relatorio["imagem"])
    aprovado = resultado_valido(relatorio["resultado"])
    metas_relatorio, medicoes = relatorio["metas"], relatorio["medicoes"]
    exigir_campos(metas_relatorio, "rpo_ms rto_ms")
    exigir_campos(medicoes, "rpo_ms rto_ms registros_perdidos")
    valores_conferidos = relatorio["valores_conferidos"]
    if type(valores_conferidos) is not bool or not all(map(inteiro, metas_relatorio.values())):
        raise ValueError("valores ou metas inválidos")
    if valores_conferidos:
        if not all(map(inteiro, medicoes.values())):
            raise ValueError("medições inválidas")
    elif any(valor is not None for valor in medicoes.values()):
        raise ValueError("medições inválidas")
    return (
        observado == candidato and metas_relatorio == metas and aprovado and valores_conferidos
        and all(medicoes[indicador] <= meta for indicador, meta in metas.items())
    )


def conferir_rollback(relatorio, candidato):
    conferir_esquema(relatorio, "candidato anterior observado estrategia_dados verificacoes resultado")
    for campo in ("candidato", "anterior", "observado"):
        versao = relatorio[campo]
        exigir_campos(versao, "commit imagem")
        identidade(versao["commit"], versao["imagem"])
    if relatorio["estrategia_dados"] not in ("manter", "restaurar", "reverter_migracao"):
        raise ValueError("estratégia inválida")
    verificacoes = relatorio["verificacoes"]
    exigir_campos(verificacoes, VERIFICACOES_ROLLBACK)
    if any(type(valor) is not bool for valor in verificacoes.values()):
        raise ValueError("verificações inválidas")
    aprovado = resultado_valido(relatorio["resultado"])
    anterior = relatorio["anterior"]
    return (
        relatorio["candidato"] == candidato and anterior == relatorio["observado"]
        and all(anterior[campo] != candidato[campo] for campo in candidato)
        and aprovado and all(verificacoes.values())
    )


def conferir(pacote, candidato, metas):
    aplicaveis = "ambiente" if metas is None else "ambiente restauracao rollback"
    exigir_campos(pacote, "codigos " + aplicaveis)
    codigos = pacote["codigos"]
    exigir_campos(codigos, aplicaveis)
    if any(type(codigo) is not int or not 0 <= codigo <= 255 for codigo in codigos.values()):
        raise ValueError("códigos de saída inválidos")
    resultados = {"ambiente": conferir_ambiente(pacote["ambiente"], candidato)}
    if metas is not None:
        resultados["restauracao"] = conferir_restauracao(pacote["restauracao"], candidato, metas)
        resultados["rollback"] = conferir_rollback(pacote["rollback"], candidato)
    verificacoes = dict.fromkeys(("ambiente", "restauracao", "rollback"), "nao_aplicavel")
    for etapa, passou in resultados.items():
        verificacoes[etapa] = "ok" if passou and codigos[etapa] == 0 else "falhou"
    aprovado = "falhou" not in verificacoes.values()
    return {
        "versao_esquema": 1, "candidato": candidato, "verificacoes": verificacoes,
        "resultado": "aprovado" if aprovado else "reprovado",
    }, aprovado


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--commit", required=True, help="SHA completo do candidato")
    parser.add_argument("--imagem", required=True, help="ID local SHA-256 da imagem do candidato")
    parser.add_argument("--sem-estado", action="store_true", help="aplicação sem estado persistente")
    parser.add_argument("--rpo-ms", type=int, help="meta de RPO do PRD em milissegundos")
    parser.add_argument("--rto-ms", type=int, help="meta de RTO do PRD em milissegundos")
    args = parser.parse_args(argv)
    try:
        candidato = identidade(args.commit, args.imagem)
        metas = {"rpo_ms": args.rpo_ms, "rto_ms": args.rto_ms}
        if args.sem_estado:
            if any(valor is not None for valor in metas.values()):
                raise ValueError("metas incompatíveis com o modo sem estado")
            metas = None
        elif not all(map(inteiro, metas.values())):
            raise ValueError("metas ausentes ou inválidas")
        entrada = sys.stdin.buffer.read(LIMITE_ENTRADA + 1)
        if len(entrada) > LIMITE_ENTRADA:
            raise ValueError("entrada acima de 16 KiB")
        pacote = json.loads(entrada.decode("utf-8"), object_pairs_hook=objeto_sem_duplicatas)
        relatorio, aprovado = conferir(pacote, candidato, metas)
    except (OSError, RecursionError, ValueError):
        print("Evidência RF13 inválida. Confira o candidato, as metas e os relatórios v1 em JSON.", file=sys.stderr)
        return 2
    print(json.dumps(relatorio, sort_keys=True))
    return 0 if aprovado else 1


if __name__ == "__main__":
    sys.exit(main())
