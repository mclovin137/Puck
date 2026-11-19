#!/usr/bin/env python3
"""Roda testes com a saída completa em arquivo e imprime só um resumo curto (stdlib).

Uso: testar-resumido.py [--falhas 5] [--linhas 15] [--timeout 600] [--log ARQ] [-- COMANDO...]
Sem comando: pytest se houver pyproject.toml/pytest.ini/tox.ini/setup.cfg, senão unittest discover.
O código de saída é o do comando (124 em timeout, 127 se o executável não existe)."""
import argparse
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

MAX_LEITURA = 20 * 1024 * 1024
MAX_LINHA = 200
CFG_PYTEST = ("pytest.ini", "pyproject.toml", "tox.ini", "setup.cfg")


def comando_padrao(raiz):
    if any((raiz / nome).exists() for nome in CFG_PYTEST):
        return [sys.executable, "-m", "pytest", "-q"]
    return [sys.executable, "-m", "unittest", "discover"]


def abrir_log(raiz, caminho=None):
    """Cria o log com 0600 em diretório 0700; .contexto/testes/.gitignore ignora tudo."""
    if caminho:
        arq = Path(caminho)
        faltando = []
        for p in (arq.parent, *arq.parent.parents):
            if p.exists():
                break
            faltando.append(p)
        for p in reversed(faltando):
            p.mkdir(mode=0o700)
            os.chmod(p, 0o700)
    else:
        pasta = raiz / ".contexto" / "testes"
        for p in (raiz / ".contexto", pasta):
            if p.is_symlink():
                sys.exit(f"recusado: {p} é symlink")
        for p in (raiz / ".contexto", pasta):
            p.mkdir(mode=0o700, exist_ok=True)
        os.chmod(pasta, 0o700)
        ign = pasta / ".gitignore"
        if not ign.exists():
            ign.write_text("*\n", encoding="utf-8")
        carimbo = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        arq = pasta / f"{carimbo}.log"
    fd = os.open(arq, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    return arq, os.fdopen(fd, "wb")


def executar(cmd, cwd, saida, timeout):
    """Retorna (código, expirou). Saída e erro vão para o arquivo; sem shell, sem stdin."""
    try:
        proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=saida,
                                stderr=subprocess.STDOUT, start_new_session=True)
    except FileNotFoundError:
        saida.write(f"executável não encontrado: {cmd[0]}\n".encode())
        return 127, False
    try:
        return proc.wait(timeout=timeout), False
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, 9)
        except OSError:
            proc.kill()
        proc.wait()
        return 124, True


def ler_texto(arq):
    with open(arq, "rb") as f:
        dados = f.read(MAX_LEITURA)
    return dados.decode("utf-8", errors="replace")


def contagens(texto):
    c = {"passou": 0, "falhou": 0, "erro": 0, "ignorado": 0}
    m = re.search(r"^Ran (\d+) tests? in", texto, re.M)
    if m:
        total = int(m.group(1))
        fim = re.search(r"^(?:OK|FAILED)\s*(?:\((.*?)\))?\s*$", texto, re.M)
        extra = {}
        if fim and fim.group(1):
            for k, v in re.findall(r"(\w+(?: \w+)?)=(\d+)", fim.group(1)):
                extra[k] = int(v)
        c["falhou"] = extra.get("failures", 0) + extra.get("unexpected successes", 0)
        c["erro"] = extra.get("errors", 0)
        c["ignorado"] = extra.get("skipped", 0)
        c["passou"] = max(total - c["falhou"] - c["erro"] - c["ignorado"], 0)
        return c
    linhas = [l for l in texto.splitlines() if re.search(r"\b(passed|failed|errors?|skipped)\b.* in [\d.]+s", l)]
    if linhas:
        for n, k in re.findall(r"(\d+) (passed|failed|errors?|skipped)", linhas[-1]):
            chave = {"passed": "passou", "failed": "falhou", "skipped": "ignorado"}.get(k, "erro")
            c[chave] += int(n)
        return c
    return None


def cortar(linha):
    linha = linha.rstrip()
    return linha if len(linha) <= MAX_LINHA else linha[:MAX_LINHA] + "..."


def falhas_unittest(texto):
    blocos = re.split(r"^={70}\n", texto, flags=re.M)[1:]
    saida = []
    for b in blocos:
        linhas = b.splitlines()
        if not linhas or not re.match(r"(FAIL|ERROR): ", linhas[0]):
            continue
        corpo = []
        for l in linhas[2:]:
            if not l.strip():
                continue
            if l.startswith("-" * 70):
                break
            corpo.append(l)
        saida.append((linhas[0], corpo))
    return saida


def falhas_pytest(texto):
    saida = []
    cab = re.compile(r"^_{3,} (.+?) _{3,}$")
    atual = None
    for l in texto.splitlines():
        m = cab.match(l)
        if m:
            atual = (m.group(1), [])
            saida.append(atual)
        elif re.match(r"^={3,} ", l):
            atual = None
        elif atual is not None:
            atual[1].append(l)
    resultado = []
    for nome, corpo in saida:
        relevantes = [l for l in corpo if l.startswith(("E ", ">"))]
        resultado.append((nome, relevantes or [l for l in corpo if l.strip()]))
    return resultado


def extrair_falhas(texto):
    if re.search(r"^Ran \d+ tests? in", texto, re.M):
        return falhas_unittest(texto)
    return falhas_pytest(texto)


def resumo(cmd, codigo, expirou, duracao, texto, log, max_falhas, max_linhas):
    out = ["comando: " + " ".join(cmd)]
    c = contagens(texto)
    if c:
        out.append("resultado: " + ", ".join(f"{v} {k}" for k, v in c.items()))
    else:
        out.append("resultado: contagens não reconhecidas na saída")
    out.append(f"duração: {duracao:.1f}s | código de saída: {codigo}" + (" (timeout)" if expirou else ""))
    falhas = extrair_falhas(texto)
    for nome, corpo in falhas[:max_falhas]:
        out.append(f"-- {nome}")
        out.extend("   " + cortar(l) for l in corpo[:max_linhas])
        if len(corpo) > max_linhas:
            out.append(f"   ... (+{len(corpo) - max_linhas} linhas no log)")
    if len(falhas) > max_falhas:
        out.append(f"... mais {len(falhas) - max_falhas} falhas no log")
    if codigo not in (0,) and not falhas:
        cauda = [cortar(l) for l in texto.splitlines() if l.strip()][-max_linhas:]
        out.append("-- fim da saída")
        out.extend("   " + l for l in cauda)
    out.append(f"log completo: {log}")
    return "\n".join(out)


def principal(argv=None, cwd=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    comando = []
    if "--" in argv:
        i = argv.index("--")
        argv, comando = argv[:i], argv[i + 1:]
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--falhas", type=int, default=5, help="máximo de falhas mostradas (5)")
    p.add_argument("--linhas", type=int, default=15, help="linhas por falha (15)")
    p.add_argument("--timeout", type=float, default=600, help="segundos (600)")
    p.add_argument("--log", help="caminho do log (padrão .contexto/testes/<timestamp>.log)")
    args = p.parse_args(argv)
    raiz = Path(cwd or os.getcwd())
    cmd = comando or comando_padrao(raiz)
    log, saida = abrir_log(raiz, args.log)
    inicio = time.monotonic()
    with saida:
        codigo, expirou = executar(cmd, raiz, saida, args.timeout)
    duracao = time.monotonic() - inicio
    print(resumo(cmd, codigo, expirou, duracao, ler_texto(log), log, args.falhas, args.linhas))
    return codigo


if __name__ == "__main__":
    sys.exit(principal())
