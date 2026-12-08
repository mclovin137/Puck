"""Contrato partilhado pelo executor e pelo verificador de evals."""
import importlib.util
from pathlib import Path
import re


CASO = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}")
NOME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,95}")
COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
METRICAS = ("input_tokens", "output_tokens", "cache_read_input_tokens",
            "cache_creation_input_tokens")
RUBRICA = {"esperados": "expected", "proibidos": "forbidden", "criticas": "critical_failures"}
CONDICOES_EXECUCAO = ("sem-base", "com-base")


def validador():
    caminho = Path(__file__).with_name("validar-evals.py")
    spec = importlib.util.spec_from_file_location("validar_evals", caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def conferir_criterios(avaliacao, rubrica):
    if not isinstance(avaliacao, dict) or avaliacao.keys() != rubrica.keys():
        raise ValueError("critérios fora do esquema da rubrica")
    for chave, valores in avaliacao.items():
        if (not isinstance(valores, list) or len(valores) != len(rubrica[chave])
                or any(type(valor) is not bool for valor in valores)):
            raise ValueError("critérios incompletos ou inválidos para a rubrica")


def status_da_rodada(criterios, risco):
    aprovado = all(criterios["esperados"]) and not any(criterios["proibidos"])
    if any(criterios["criticas"]) or (not aprovado and risco == "critico"):
        return "falha_critica"
    return "aprovado" if aprovado else "reprovado"
