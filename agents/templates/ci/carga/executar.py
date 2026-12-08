#!/usr/bin/env python3
"""Mede carga HTTP de um serviço sintético no loopback do ambiente descartável."""
import argparse
import json
import math
import re
import signal
import socket
import sys
import time


HOST = "127.0.0.1"
PRAZO_REQUISICAO = 2
LIMITE_CABECALHO = 16 * 1024
CAMINHO = re.compile(r"/(?:[a-zA-Z0-9._~-][a-zA-Z0-9/._~-]{0,254})?")
STATUS_2XX = re.compile(rb"HTTP/1\.[01] 2[0-9]{2}(?: [\x20-\x7e]*)?")


def enviar(conexao, porta, caminho, prazo):
    conexao.settimeout(max(0, prazo - time.monotonic()))
    conexao.connect((HOST, porta))
    conexao.settimeout(max(0, prazo - time.monotonic()))
    requisicao = f"GET {caminho} HTTP/1.1\r\nHost: {HOST}:{porta}\r\nConnection: close\r\n\r\n"
    conexao.sendall(requisicao.encode("ascii"))


def consultar(porta, caminho, prazo):
    cabecalho = bytearray()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as conexao:
            enviar(conexao, porta, caminho, prazo)
            while (restante := prazo - time.monotonic()) > 0 and len(cabecalho) < LIMITE_CABECALHO:
                conexao.settimeout(restante)
                trecho = conexao.recv(min(4096, LIMITE_CABECALHO - len(cabecalho)))
                if not trecho:
                    break
                cabecalho.extend(trecho)
                if b"\r\n\r\n" in cabecalho:
                    status, _, _ = cabecalho.partition(b"\r\n")
                    return time.monotonic() <= prazo and STATUS_2XX.fullmatch(status) is not None
    except OSError:
        return False
    return False


def percentil(latencias, percentual):
    return latencias[math.ceil(len(latencias) * percentual / 100) - 1] if latencias else None


def medir(porta, caminho, duracao, taxa):
    slots = duracao * taxa
    inicio = time.monotonic()
    fim = inicio + duracao
    disponivel = inicio
    falhas = 0
    perdidas = 0
    latencias = []
    for slot in range(slots):
        previsto = inicio + slot / taxa
        if disponivel > previsto:
            perdidas += 1
            continue
        espera = previsto - time.monotonic()
        if espera > 0:
            time.sleep(espera)
        partida = time.monotonic()
        if partida >= inicio + (slot + 1) / taxa:
            disponivel = partida
            perdidas += 1
            continue
        sucesso = consultar(porta, caminho, min(fim, partida + PRAZO_REQUISICAO))
        disponivel = time.monotonic()
        if sucesso:
            latencias.append((disponivel - partida) * 1000)
        else:
            falhas += 1
    latencias.sort()
    return {
        "previstas": slots, "sucessos": len(latencias), "falhas": falhas, "perdidas": perdidas,
        "erros_pct": (falhas + perdidas) * 100 / slots,
        "p95_ms": percentil(latencias, 95), "p99_ms": percentil(latencias, 99),
    }


def interromper(_sinal, _quadro):
    raise KeyboardInterrupt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--porta", type=int, required=True)
    parser.add_argument("--caminho", required=True)
    parser.add_argument("--duracao", type=int, default=1800, help="segundos, de 1 a 1800 (padrão: 1800)")
    parser.add_argument("--taxa", type=int, required=True, help="requisições por segundo, de 1 a 20")
    parser.add_argument("--p95-ms", type=float, required=True)
    parser.add_argument("--p99-ms", type=float, required=True)
    parser.add_argument("--erros-pct", type=float, required=True)
    args = parser.parse_args(argv)
    if not 1 <= args.porta <= 65535 or not CAMINHO.fullmatch(args.caminho):
        parser.error("informe a porta local e um caminho HTTP literal, sem query ou credenciais")
    if not 1 <= args.duracao <= 1800 or not 1 <= args.taxa <= 20:
        parser.error("duração ou taxa fora dos limites")
    if not (0 < args.p95_ms <= args.p99_ms < math.inf and 0 <= args.erros_pct <= 100):
        parser.error("informe metas finitas: 0 < p95 <= p99 e erro entre 0 e 100")

    metas = {"p95_ms": args.p95_ms, "p99_ms": args.p99_ms, "erros_pct": args.erros_pct}
    anterior = signal.signal(signal.SIGTERM, interromper)
    try:
        medicoes = medir(args.porta, args.caminho, args.duracao, args.taxa)
    except KeyboardInterrupt:
        print("Ensaio de carga interrompido.", file=sys.stderr)
        return 2
    finally:
        signal.signal(signal.SIGTERM, anterior)
    aprovado = medicoes["sucessos"] > 0 and all(medicoes[metrica] <= meta for metrica, meta in metas.items())
    print(json.dumps({
        "versao_esquema": 1,
        "cenario": {"porta": args.porta, "caminho": args.caminho,
                    "duracao_s": args.duracao, "taxa_rps": args.taxa},
        "metas": metas,
        "medicoes": medicoes,
        "resultado": "aprovado" if aprovado else "reprovado",
    }, sort_keys=True))
    return 0 if aprovado else 1


if __name__ == "__main__":
    sys.exit(main())
