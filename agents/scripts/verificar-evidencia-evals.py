#!/usr/bin/env python3
"""Confere offline se a evidência de evals sustenta a promoção do candidato.

Saída: 0 aprovada; 1 falha crítica ou regressão (queda de metade ou mais das rodadas aprovadas de um caso
frente à evidência anterior nas mesmas condições); 2 evidência inválida, incompleta ou divergente.
"""
import argparse
from collections import Counter
import hashlib
import importlib.util
from pathlib import Path
import re
import sys


def carregar_contrato():
    caminho = Path(__file__).with_name("contrato_evals.py")
    spec = importlib.util.spec_from_file_location("contrato_evals", caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


CONTRATO = carregar_contrato()
CONDICOES = ("dataset_sha256", "cliente", "modelo", "modelo_avaliador", "esforco", "rodadas")
CAMPOS = {*CONDICOES, "schema_version", "commit", "resultados"}
CAMPOS_COM_BASE = {"condicao", "acervo_lock", "limite_consultas"}
CAMPOS_COM_EXEMPLOS = {"condicao", "exemplos_sha256"}  # v1.16.0 (M6), esquema 3
CAMPOS_COMPARAVEIS = (*CONDICOES, "condicao", "acervo_lock", "limite_consultas", "exemplos_sha256")
CAMPOS_RODADA = {"id", "skill", "rodada", "status", "resposta", "avaliador", "criterios"}
ERROS_LEITURA = (OSError, ValueError, RecursionError)


def ler_json(validador, caminho):
    try:
        return validador.ler_dataset(caminho)
    except ERROS_LEITURA:
        raise ValueError("não foi possível ler JSON UTF-8 válido") from None


def identificador(valor, formato):
    return isinstance(valor, str) and formato.fullmatch(valor) is not None


def conferir_cabecalho(evidencia):
    versao = evidencia.get("schema_version") if isinstance(evidencia, dict) else None
    if type(versao) is not int or versao not in (1, 2, 3):
        raise ValueError("versão do esquema da evidência inválida")
    campos = CAMPOS | {2: CAMPOS_COM_BASE, 3: CAMPOS_COM_EXEMPLOS}.get(versao, set())
    if evidencia.keys() != campos:
        raise ValueError("campos da evidência divergem do esquema")
    if versao == 2 and (evidencia["condicao"] != "com-base"
                       or not identificador(evidencia["acervo_lock"], CONTRATO.COMMIT)
                       or type(evidencia["limite_consultas"]) is not int
                       or not 1 <= evidencia["limite_consultas"] <= 8):
        raise ValueError("condição, lock ou limite de consultas inválido")
    if versao == 3 and (evidencia["condicao"] != "com-exemplos"
                       or not isinstance(evidencia["exemplos_sha256"], str)
                       or re.fullmatch(r"[0-9a-f]{64}", evidencia["exemplos_sha256"]) is None):
        raise ValueError("condição ou hash dos exemplos inválido")
    if not identificador(evidencia["commit"], CONTRATO.COMMIT):
        raise ValueError("commit da evidência inválido")
    if not all(identificador(evidencia[campo], CONTRATO.NOME)
               for campo in ("modelo", "modelo_avaliador")):
        raise ValueError("identificadores de modelo inválidos")
    if evidencia["cliente"] != "claude" or evidencia["esforco"] not in ("low", "medium"):
        raise ValueError("cliente ou esforço inválido")
    if type(evidencia["rodadas"]) is not int or not 2 <= evidencia["rodadas"] <= 10:
        raise ValueError("são necessárias de 2 a 10 rodadas")


def natural(valor):
    return type(valor) is int and valor >= 0


def conferir_leituras(leituras, limite):
    if not isinstance(leituras, dict) or leituras.keys() != {"documentos", "consultas_acervo"}:
        raise ValueError("campos de leituras inválidos")
    docs, buscas = leituras["documentos"], leituras["consultas_acervo"]
    if (not isinstance(docs, list) or not natural(buscas) or len(docs) + buscas > limite
            or not all(isinstance(doc, str) and 0 < len(doc) <= 208 and doc.isprintable() for doc in docs)
            or docs != sorted(set(docs))):
        raise ValueError("leituras fora do esquema")


def conferir_metricas(metricas, limite=None):
    campos = {"uso", "modelos_observados", "duracao_ms"}
    if limite is not None:
        campos.add("leituras")
    if not isinstance(metricas, dict) or metricas.keys() != campos:
        raise ValueError("campos de métricas inválidos")
    if limite is not None:
        conferir_leituras(metricas["leituras"], limite)
    uso = metricas["uso"]
    modelos = metricas["modelos_observados"]
    duracao = metricas["duracao_ms"]
    if (not isinstance(uso, dict) or not uso.keys() <= set(CONTRATO.METRICAS)
            or not all(natural(valor) for valor in uso.values())
            or not isinstance(modelos, list)
            or not all(identificador(modelo, CONTRATO.NOME) for modelo in modelos)
            or len(modelos) != len(set(modelos))
            or (duracao is not None and not natural(duracao))):
        raise ValueError("métricas fora do esquema")


def conferir_resultado(resultado, caso, limite):
    if resultado.get("status") in ("incompleto", "nao_executado"):
        raise ValueError("evidência incompleta")
    if resultado.keys() != CAMPOS_RODADA:
        raise ValueError("campos do resultado fora do esquema")
    if resultado["skill"] != caso["skill"]:
        raise ValueError("skill divergente do dataset")
    rubrica = {campo: caso[chave] for campo, chave in CONTRATO.RUBRICA.items()}
    criterios = resultado["criterios"]
    CONTRATO.conferir_criterios(criterios, rubrica)
    status = CONTRATO.status_da_rodada(criterios, caso["risk"])
    if resultado["status"] != status:
        raise ValueError("status diverge do resultado da rubrica")
    conferir_metricas(resultado["resposta"], limite)
    conferir_metricas(resultado["avaliador"])
    return status


def conferir_grade(evidencia, casos):
    rodadas = evidencia["rodadas"]
    total = len(casos) * rodadas
    resultados = evidencia["resultados"]
    if total > 100 or not isinstance(resultados, list) or len(resultados) != total:
        raise ValueError("grade de casos e rodadas incompleta ou fora do limite")
    vistos = set()
    aprovados = Counter()
    criticos = set()
    for resultado in resultados:
        if not isinstance(resultado, dict):
            raise ValueError("campos do resultado fora do esquema")
        caso_id = resultado.get("id")
        numero = resultado.get("rodada")
        if (not isinstance(caso_id, str) or caso_id not in casos
                or type(numero) is not int or not 1 <= numero <= rodadas
                or (caso_id, numero) in vistos):
            raise ValueError("grade de casos e rodadas contém entrada inválida ou repetida")
        vistos.add((caso_id, numero))
        status = conferir_resultado(resultado, casos[caso_id], evidencia.get("limite_consultas"))
        if status == "aprovado":
            aprovados[caso_id] += 1
        if status == "falha_critica":
            criticos.add((caso_id, numero))
    return aprovados, criticos


def regrediu(antes, agora):
    """Queda de metade ou mais das rodadas aprovadas antes; sem aprovação anterior não há regressão."""
    return antes > 0 and 2 * (antes - agora) >= antes


def comparar(validador, caminho, candidata, casos, aprovados):
    """Imprime a variação por caso e devolve os casos que regrediram nas mesmas condições."""
    if caminho is None:
        print("Comparação indisponível: versão anterior sem evidência.")
        return []
    try:
        _, anterior = ler_json(validador, caminho)
        conferir_cabecalho(anterior)
        if (anterior["commit"] == candidata["commit"]
                or any(anterior.get(campo) != candidata.get(campo)
                       for campo in CAMPOS_COMPARAVEIS)):
            print("Versão anterior não comparável: candidato repetido ou condições diferentes.")
            return []
        aprovados_antes, _ = conferir_grade(anterior, casos)
    except ValueError:
        print("Comparação indisponível: evidência anterior inválida ou incompleta.")
        return []
    rodadas = candidata["rodadas"]
    regressoes = []
    for caso_id in sorted(casos):
        print(f"{caso_id}: {aprovados_antes[caso_id]}/{rodadas} → {aprovados[caso_id]}/{rodadas}")
        if regrediu(aprovados_antes[caso_id], aprovados[caso_id]):
            regressoes.append(caso_id)
    for caso_id in regressoes:
        print(f"Regressão em {caso_id}: queda de metade ou mais das rodadas aprovadas.")
    return regressoes


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("evidencia", type=Path)
    parser.add_argument("--commit", required=True, help="SHA completo do candidato obtido do Git")
    parser.add_argument("--anterior", type=Path, help="evidência da versão anterior para comparação")
    args = parser.parse_args(argv)

    validador = CONTRATO.validador()
    try:
        bruto, dataset = ler_json(validador, args.dataset)
        if validador.validar(dataset):
            raise ValueError("dataset inválido")
        casos = {caso["id"]: caso for caso in dataset["cases"]}
        if not all(CONTRATO.CASO.fullmatch(caso_id) and CONTRATO.NOME.fullmatch(caso["skill"])
                   and CONTRATO.NOME.fullmatch(caso["owner"])
                   and any(caso[campo] for campo in CONTRATO.RUBRICA.values())
                   for caso_id, caso in casos.items()):
            raise ValueError("identificador ou rubrica de caso inválido")
        _, candidata = ler_json(validador, args.evidencia)
        conferir_cabecalho(candidata)
        if candidata["commit"] != args.commit:
            raise ValueError("commit da evidência difere do candidato")
        if candidata["dataset_sha256"] != hashlib.sha256(bruto).hexdigest():
            raise ValueError("SHA-256 do dataset diverge da evidência")
        aprovados, criticos = conferir_grade(candidata, casos)
    except ValueError as erro:
        print(f"Evidência recusada: {erro}.", file=sys.stderr)
        return 2

    print(f"Rodadas aprovadas: {sum(aprovados.values())}/{len(casos) * candidata['rodadas']}.")
    for caso_id, numero in sorted(criticos):
        print(f"Falha crítica em {caso_id}, rodada {numero}.")
    regressoes = comparar(validador, args.anterior, candidata, casos, aprovados)
    return int(bool(criticos) or bool(regressoes))


if __name__ == "__main__":
    sys.exit(main())
