#!/usr/bin/env python3
"""Modelo: verifica casos PÚBLICOS de contrato contra a API/CLI local (somente biblioteca padrão).

Uso: verificar-contrato.py casos.json [--base-url URL] [--permitir-remoto] [--timeout S]
Saída: uma linha por caso (OK/FALHA) e resumo; exit 0 se todos passam, 1 se algum falha, 2 se o arquivo é inválido.

Caso HTTP: {"nome", "metodo", "caminho", "corpo" (JSON, opcional), "cabecalhos" (opcional), "espera": {...}}
Caso CLI:  {"nome", "comando": ["prog", "arg"], "entrada" (stdin, opcional), "espera": {...}}
Chaves de "espera" (todas opcionais): status (HTTP) | codigo (CLI), content_type_contem, campos_obrigatorios
(lista de chaves no JSON; "a.b" desce níveis), json_igual ({"caminho": valor}), texto_contem (lista),
utf8 (true: corpo decodifica em UTF-8 estrito, sem mojibake como "Ã©" e charset, se declarado, é utf-8).

Só alvos locais por padrão (host exato localhost/127.0.0.1/::1, validado na URL final); base_url obrigatória,
caminho começa com "/", redirects não são seguidos, proxy do ambiente é ignorado; corpo/saída limitados (--limite, 2 MiB)
e prazo total por caso (--timeout). Nenhum avaliador privado aqui: só o que o contrato publica.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

LOCAIS = {"localhost", "127.0.0.1", "::1"}
LIMITE_PADRAO = 2 * 1024 * 1024
MOJIBAKE = ("Ã", "Â", "â€")


def obter(dado, caminho):
    for parte in caminho.split("."):
        if not isinstance(dado, dict) or parte not in dado:
            raise KeyError(caminho)
        dado = dado[parte]
    return dado


def checar_utf8(bruto, content_type):
    erros = []
    if "charset=" in content_type.lower():
        charset = content_type.lower().split("charset=")[1].split(";")[0].strip().strip('"')
        if charset not in ("utf-8", "utf8"):
            erros.append(f"charset declarado {charset}, esperado utf-8")
    try:
        texto = bruto.decode("utf-8")
    except UnicodeDecodeError:
        return erros + ["corpo não é UTF-8 válido"]
    if any(m in texto for m in MOJIBAKE):
        erros.append("corpo com sinais de dupla codificação (mojibake)")
    return erros


def avaliar(espera, status, content_type, bruto):
    """Devolve lista de falhas; vazia = passou. `status` é o código HTTP ou de saída."""
    falhas = []
    esperado = espera.get("status", espera.get("codigo"))
    if esperado is not None and status != esperado:
        falhas.append(f"status {status}, esperado {esperado}")
    if "content_type_contem" in espera and espera["content_type_contem"].lower() not in content_type.lower():
        falhas.append(f"content-type '{content_type}' sem '{espera['content_type_contem']}'")
    if espera.get("utf8"):
        falhas += checar_utf8(bruto, content_type)
    texto = bruto.decode("utf-8", errors="replace")
    for trecho in espera.get("texto_contem", []):
        if trecho not in texto:
            falhas.append(f"texto sem '{trecho}'")
    if "campos_obrigatorios" in espera or "json_igual" in espera:
        try:
            corpo = json.loads(texto)
        except ValueError:
            return falhas + ["corpo não é JSON"]
        for campo in espera.get("campos_obrigatorios", []):
            try:
                obter(corpo, campo)
            except KeyError:
                falhas.append(f"campo obrigatório ausente: {campo}")
        for campo, valor in espera.get("json_igual", {}).items():
            try:
                if obter(corpo, campo) != valor:
                    falhas.append(f"{campo} diferente do esperado")
            except KeyError:
                falhas.append(f"campo obrigatório ausente: {campo}")
    return falhas


class SemRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # 30x chega como resposta; nada é seguido nem reenvia cabeçalhos


ABRIDOR = urllib.request.build_opener(urllib.request.ProxyHandler({}), SemRedirect)


def limpar(texto):
    return "".join(c if c.isprintable() else "?" for c in str(texto))[:200]


def ler_limitado(leitor, limite, prazo):
    partes, total = [], 0
    while True:
        if time.monotonic() > prazo:
            raise TimeoutError("prazo do caso excedido")
        pedaco = leitor(min(8192, limite + 1 - total))
        if not pedaco:
            return b"".join(partes)
        partes.append(pedaco)
        total += len(pedaco)
        if total > limite:
            raise OverflowError(f"corpo acima do limite de {limite} bytes")


def montar_url(base, caminho, permitir_remoto):
    if not base:
        raise ValueError("base_url obrigatória para casos HTTP")
    if not isinstance(caminho, str) or not caminho.startswith("/") or not caminho.isprintable() or " " in caminho:
        raise ValueError(f"caminho inválido (deve começar com '/'): {limpar(caminho)}")
    url = base.rstrip("/") + caminho
    partes = urllib.parse.urlsplit(url)
    if partes.scheme not in ("http", "https") or partes.username or partes.password:
        raise ValueError(f"URL inválida: {limpar(url)}")
    if partes.hostname not in LOCAIS and not permitir_remoto:
        raise ValueError(f"alvo não local ({limpar(partes.hostname)}); use --permitir-remoto só com autorização")
    return url


def executar_http(caso, url, timeout, limite):
    prazo = time.monotonic() + timeout
    dados, cab = None, dict(caso.get("cabecalhos", {}))
    if "corpo" in caso:
        dados = json.dumps(caso["corpo"], ensure_ascii=False).encode("utf-8")
        cab.setdefault("Content-Type", "application/json; charset=utf-8")
    req = urllib.request.Request(url, data=dados, headers=cab, method=caso.get("metodo", "GET"))
    try:
        with ABRIDOR.open(req, timeout=timeout) as r:
            return r.status, limpar(r.headers.get("Content-Type", "")), ler_limitado(getattr(r, "read1", r.read), limite, prazo)
    except urllib.error.HTTPError as e:
        with e:
            leitor = getattr(e.fp, "read1", e.read) if e.fp else e.read
            return e.code, limpar(e.headers.get("Content-Type", "")), ler_limitado(leitor, limite, prazo)


def executar_cli(caso, timeout, limite):
    prazo = time.monotonic() + timeout
    with tempfile.TemporaryFile() as saida:
        proc = subprocess.Popen(caso["comando"], stdin=subprocess.PIPE, stdout=saida, stderr=subprocess.DEVNULL)
        try:
            proc.stdin.write(caso.get("entrada", "").encode("utf-8"))
            proc.stdin.close()
        except OSError:
            pass
        while proc.poll() is None:
            if time.monotonic() > prazo:
                proc.kill()
                proc.wait()
                raise TimeoutError("prazo do caso excedido")
            if os.fstat(saida.fileno()).st_size > limite:
                proc.kill()
                proc.wait()
                raise OverflowError(f"saída acima do limite de {limite} bytes")
            time.sleep(0.02)
        if os.fstat(saida.fileno()).st_size > limite:
            raise OverflowError(f"saída acima do limite de {limite} bytes")
        saida.seek(0)
        return proc.returncode, "", saida.read(limite)


def validar(config, base, permitir_remoto):
    """Valida tudo antes de executar qualquer caso; devolve as URLs (None para casos CLI)."""
    casos = config.get("casos") if isinstance(config, dict) else None
    if not isinstance(casos, list) or not casos:
        raise ValueError("lista de casos vazia ou ausente")
    urls = []
    for caso in casos:
        if not isinstance(caso, dict) or not isinstance(caso.get("espera"), dict) or not caso["espera"]:
            raise ValueError(f"caso sem 'espera': {limpar(caso.get('nome', '?') if isinstance(caso, dict) else caso)}")
        if "comando" in caso:
            c = caso["comando"]
            if not isinstance(c, list) or not c or not all(isinstance(x, str) for x in c):
                raise ValueError("'comando' deve ser uma lista de strings")
            urls.append(None)
        else:
            urls.append(montar_url(base, caso.get("caminho"), permitir_remoto))
    return urls


def rodar(config, base_url=None, timeout=10.0, permitir_remoto=False, limite=LIMITE_PADRAO):
    base = base_url or (config.get("base_url", "") if isinstance(config, dict) else "")
    urls = validar(config, base, permitir_remoto)
    resultados = []
    for caso, url in zip(config["casos"], urls):
        try:
            saida = executar_cli(caso, timeout, limite) if url is None else executar_http(caso, url, timeout, limite)
            falhas = avaliar(caso["espera"], *saida)
        except Exception as e:  # falha de conexão/execução é falha do caso, não do runner
            falhas = [f"erro ao executar: {type(e).__name__}: {limpar(e)}"]
        resultados.append((caso.get("nome", "?"), falhas))
    return resultados


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("casos")
    p.add_argument("--base-url")
    p.add_argument("--permitir-remoto", action="store_true")
    p.add_argument("--timeout", type=float, default=10.0, help="prazo total por caso, em segundos")
    p.add_argument("--limite", type=int, default=LIMITE_PADRAO, help="bytes máximos de corpo/saída por caso")
    a = p.parse_args(argv)
    try:
        with open(a.casos, encoding="utf-8") as f:
            config = json.load(f)
        resultados = rodar(config, a.base_url, a.timeout, a.permitir_remoto, a.limite)
    except (OSError, ValueError, KeyError) as e:
        print(f"entrada inválida: {e}", file=sys.stderr)
        return 2
    for nome, falhas in resultados:
        print(f"{'FALHA' if falhas else 'OK'} {nome}" + "".join(f"\n  - {x}" for x in falhas))
    ruins = sum(1 for _, f in resultados if f)
    print(f"{len(resultados) - ruins}/{len(resultados)} casos passaram")
    return 1 if ruins else 0


if __name__ == "__main__":
    sys.exit(main())
