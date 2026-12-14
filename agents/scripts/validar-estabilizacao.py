#!/usr/bin/env python3
"""Conferir o relatório de estabilização de uma versão (docs/estabilizacao/vX.Y.Z.json). Saída: 0 válido, 1 inválido, 2 erro.

Rascunho da v1.15.0 (fatia 4). E2E e pentest precisam estar aprovados, com evidência, ou dispensados
com motivo. Supressões do ZAP (INC-06) exigem ruleId, url_regex, justificativa, dono e validade vigente
de no máximo 90 dias, a mesma regra do `zap-plan.py`. Validade em até 14 dias gera aviso, não reprova.
"""

import datetime as dt
import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import especificacao  # noqa: E402

VERSAO = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+\Z")
COMMIT = re.compile(r"[0-9a-f]{40}\Z")
CAMINHO = re.compile(r"docs/estabilizacao/(v[0-9]+\.[0-9]+\.[0-9]+)\.json\Z")
ETAPAS = ("preparar", "e2e", "pentest")
# Etapas separadas (decisão do dono de 14/12/2026): cada gate exige as seções até a própria etapa.
ATE_ETAPA = {"preparar": ("preparar",), "e2e": ("preparar", "e2e"), "pentest": ("preparar", "e2e", "pentest"),
             "aceitar": ETAPAS}
STATUS = {"aprovado": "evidencia", "dispensado": "motivo"}
CAMPOS = {"versao_esquema", "versao", "commit", *ETAPAS, "supressoes_zap"}
CAMPOS_SUPRESSAO = ("ruleId", "url_regex", "justificativa", "dono", "validade")
VALIDADE_MAXIMA_DIAS = 90
AVISO_DIAS = 14
TEXTO_MIN, TEXTO_MAX = 10, 500


def texto_ok(valor):
    return isinstance(valor, str) and TEXTO_MIN <= len(valor.strip()) <= TEXTO_MAX


def validar_relatorio(arquivo, dados, hoje, etapa="aceitar"):
    """(erros, avisos) do relatório já decodificado."""
    erros, avisos = [], []

    def falha(mensagem):
        erros.append(especificacao.erro(arquivo, 0, "estabilizacao", mensagem))

    exigidas = ATE_ETAPA[etapa]
    obrigatorios = {"versao_esquema", "versao", "commit", *exigidas}
    if not isinstance(dados, dict) or set(dados) - CAMPOS or not obrigatorios <= set(dados):
        falha(f"campos obrigatórios na etapa {etapa}: versao_esquema, versao, commit, {', '.join(exigidas)} "
              "(supressoes_zap opcional)")
        return erros, avisos
    if type(dados["versao_esquema"]) is not int or dados["versao_esquema"] != 1:
        falha("versao_esquema deve ser 1")
    nome = CAMINHO.fullmatch(arquivo)
    if not isinstance(dados["versao"], str) or not VERSAO.fullmatch(dados["versao"]):
        falha("versao deve seguir vX.Y.Z")
    elif nome is None or nome[1] != dados["versao"]:
        falha("o arquivo deve ser docs/estabilizacao/<versao>.json, com a mesma versão do conteúdo")
    if not isinstance(dados["commit"], str) or not COMMIT.fullmatch(dados["commit"]):
        falha("commit deve ser o sha de 40 caracteres da dev estabilizada")
    for etapa in (e for e in ETAPAS if e in dados):
        item = dados[etapa]
        status = item.get("status") if isinstance(item, dict) else None
        if status not in STATUS or set(item) != {"status", STATUS[status]}:
            falha(f"{etapa}: use {{\"status\": \"aprovado\", \"evidencia\": ...}} "
                  f"ou {{\"status\": \"dispensado\", \"motivo\": ...}}")
        elif not texto_ok(item[STATUS[status]]):
            falha(f"{etapa}: {STATUS[status]} com {TEXTO_MIN} a {TEXTO_MAX} caracteres")
    supressoes = dados.get("supressoes_zap", [])
    if not isinstance(supressoes, list) or len(supressoes) > 100:
        falha("supressoes_zap deve ser lista com até 100 itens")
        return erros, avisos
    for indice, item in enumerate(supressoes, 1):
        rotulo = f"supressão {indice}"
        if not isinstance(item, dict) or set(item) != set(CAMPOS_SUPRESSAO):
            falha(f"{rotulo}: campos exatos {', '.join(CAMPOS_SUPRESSAO)}")
            continue
        if type(item["ruleId"]) is not int or item["ruleId"] <= 0:
            falha(f"{rotulo}: ruleId inteiro positivo")
        for campo in ("url_regex", "justificativa", "dono"):
            if not isinstance(item[campo], str) or not item[campo].strip():
                falha(f"{rotulo}: {campo} obrigatório")
        try:
            validade = dt.date.fromisoformat(str(item["validade"]))
        except ValueError:
            falha(f"{rotulo}: validade em AAAA-MM-DD")
            continue
        dias = (validade - hoje).days
        if dias < 0:
            falha(f"{rotulo}: vencida em {validade}")
        elif dias > VALIDADE_MAXIMA_DIAS:
            falha(f"{rotulo}: validade acima de {VALIDADE_MAXIMA_DIAS} dias")
        elif dias <= AVISO_DIAS:
            avisos.append(f"{arquivo}: {rotulo} (ruleId {item['ruleId']}) expira em {dias} dia(s)")
    return erros, avisos


def validar(args):
    hoje = dt.date.fromisoformat(args.hoje) if args.hoje else dt.date.today()
    texto = especificacao.ler(args.raiz, args.relatorio)
    try:
        dados = json.loads(texto, object_pairs_hook=_sem_duplicatas)
    except ValueError as falha:
        return [especificacao.erro(args.relatorio, 0, "estabilizacao", f"JSON inválido: {falha}")]
    erros, avisos = validar_relatorio(args.relatorio, dados, hoje, args.etapa)
    for aviso in avisos:
        print(f"aviso: {aviso}", file=sys.stderr)
    return erros


def _sem_duplicatas(pares):
    chaves = [k for k, _ in pares]
    if len(chaves) != len(set(chaves)):
        raise ValueError("chave repetida")
    return dict(pares)


if __name__ == "__main__":
    sys.exit(especificacao.executar(__doc__.splitlines()[0], [
        ("relatorio", {}),
        ("--hoje", {"help": "data de referência AAAA-MM-DD (testes)"}),
        ("--etapa", {"choices": tuple(ATE_ETAPA), "default": "aceitar", "help": "seções exigidas até esta etapa"})],
        validar))
