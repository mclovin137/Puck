#!/usr/bin/env python3
"""Gateway de IA do Puck: valida a política, gera a configuração do motor e faz o smoke local.

Etapa G1: só provedores locais (Ollama ou servidor compatível com OpenAI em loopback).
API paga é recusada até a etapa de orçamento (G5). Não chama modelo, exceto no subcomando
`smoke`, que envia uma requisição de 1 token ao gateway local.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request


VERSAO = 1
TIPOS = {
    "ollama": "ollama_chat",            # API nativa do Ollama (/api/chat)
    "openai-compativel": "openai",     # servidor local que fala /v1/chat/completions
}
ALIAS = re.compile(r"puck/[a-z0-9][a-z0-9-]{0,31}\Z")
ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}\Z")
ENV = re.compile(r"[A-Z][A-Z0-9_]{0,63}\Z")
CHAVE_ENV = "PUCK_GATEWAY_CHAVE"
CAMPOS_RAIZ = {"versao", "apis_pagas", "timeout_s", "provedores", "modelos", "aliases"}
CAMPOS_PROVEDOR = {"tipo", "base_url", "chave_env"}
CAMPOS_MODELO = {"provedor", "modelo"}
PADRAO_DIR = Path(os.environ.get("PUCK_GATEWAY_DIR", Path.home() / ".config" / "puck-gateway"))


SEM_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class ErroGateway(ValueError):
    pass


def eh_loopback(url: str) -> bool:
    host = urllib.parse.urlsplit(url).hostname or ""
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def validar_url(url: object, onde: str) -> str:
    if not isinstance(url, str):
        raise ErroGateway(f"{onde}: base_url deve ser texto.")
    partes = urllib.parse.urlsplit(url)
    if partes.scheme not in {"http", "https"} or not partes.hostname:
        raise ErroGateway(f"{onde}: base_url precisa ser http(s) com host.")
    if partes.username or partes.password or partes.query or partes.fragment:
        raise ErroGateway(f"{onde}: base_url não pode ter credencial, query ou fragmento.")
    return url.rstrip("/")


def ler_politica(caminho: Path) -> dict:
    try:
        dados = tomllib.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, tomllib.TOMLDecodeError) as erro:
        raise ErroGateway(f"Não foi possível ler {caminho}: {erro}") from erro
    return validar(dados)


def validar(dados: dict) -> dict:
    desconhecidos = set(dados) - CAMPOS_RAIZ
    if desconhecidos:
        raise ErroGateway(f"Chaves desconhecidas na raiz: {sorted(desconhecidos)}.")
    if dados.get("versao") != VERSAO:
        raise ErroGateway(f"versao deve ser {VERSAO}.")
    timeout = dados.get("timeout_s", 600)
    if not isinstance(timeout, int) or isinstance(timeout, bool) or not 1 <= timeout <= 3600:
        raise ErroGateway("timeout_s deve ser inteiro entre 1 e 3600.")
    if dados.get("apis_pagas", False) is not False:
        raise ErroGateway("apis_pagas só pode ser false até a etapa de orçamento (G5).")

    provedores = dados.get("provedores")
    if not isinstance(provedores, dict) or not provedores:
        raise ErroGateway("Declare ao menos um provedor em [provedores].")
    normais_prov = {}
    for nome, prov in provedores.items():
        onde = f"provedores.{nome}"
        if not ID.fullmatch(nome) or not isinstance(prov, dict):
            raise ErroGateway(f"{onde}: nome ou formato inválido.")
        extras = set(prov) - CAMPOS_PROVEDOR
        if extras:
            raise ErroGateway(f"{onde}: chaves desconhecidas {sorted(extras)} (segredos só por chave_env).")
        if prov.get("tipo") not in TIPOS:
            raise ErroGateway(f"{onde}: tipo deve ser um de {sorted(TIPOS)}.")
        url = validar_url(prov.get("base_url"), onde)
        if not eh_loopback(url):
            raise ErroGateway(f"{onde}: só provedores locais (loopback) nesta etapa; remoto é API paga.")
        chave_env = prov.get("chave_env")
        if chave_env is not None and (not isinstance(chave_env, str) or not ENV.fullmatch(chave_env)):
            raise ErroGateway(f"{onde}: chave_env deve ser o NOME de uma variável de ambiente.")
        normais_prov[nome] = {"tipo": prov["tipo"], "base_url": url, "chave_env": chave_env}

    modelos = dados.get("modelos")
    if not isinstance(modelos, dict) or not modelos:
        raise ErroGateway("Declare ao menos um modelo em [modelos].")
    normais_mod = {}
    for nome, mod in modelos.items():
        onde = f"modelos.{nome}"
        if not ID.fullmatch(nome) or not isinstance(mod, dict) or set(mod) != CAMPOS_MODELO:
            raise ErroGateway(f"{onde}: exige exatamente provedor e modelo.")
        if mod["provedor"] not in normais_prov:
            raise ErroGateway(f"{onde}: provedor {mod['provedor']!r} não declarado.")
        if not isinstance(mod["modelo"], str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}", mod["modelo"]):
            raise ErroGateway(f"{onde}: nome de modelo inválido.")
        normais_mod[nome] = dict(mod)

    aliases = dados.get("aliases")
    if not isinstance(aliases, dict) or "puck/local" not in aliases:
        raise ErroGateway("[aliases] deve existir e conter puck/local.")
    normais_ali = {}
    for alias, lista in aliases.items():
        if not ALIAS.fullmatch(alias):
            raise ErroGateway(f"Alias inválido: {alias!r} (use puck/<nome>).")
        if not isinstance(lista, list) or not lista or len(lista) > 3 or len(set(lista)) != len(lista):
            raise ErroGateway(f"{alias}: lista de 1 a 3 modelos, sem repetição.")
        for modelo in lista:
            if modelo not in normais_mod:
                raise ErroGateway(f"{alias}: modelo {modelo!r} não declarado.")
        normais_ali[alias] = list(lista)

    return {"versao": VERSAO, "timeout_s": timeout, "provedores": normais_prov,
            "modelos": normais_mod, "aliases": normais_ali}


def parametros(politica: dict, id_modelo: str) -> dict:
    modelo = politica["modelos"][id_modelo]
    prov = politica["provedores"][modelo["provedor"]]
    params = {"model": f"{TIPOS[prov['tipo']]}/{modelo['modelo']}", "api_base": prov["base_url"]}
    if prov["tipo"] == "openai-compativel":
        params["api_base"] = prov["base_url"] if prov["base_url"].endswith("/v1") else prov["base_url"] + "/v1"
        params["api_key"] = f"os.environ/{prov['chave_env']}" if prov["chave_env"] else "local-sem-chave"
    elif prov["chave_env"]:
        params["api_key"] = f"os.environ/{prov['chave_env']}"
    return params


def gerar_config(politica: dict) -> dict:
    """Config do LiteLLM. JSON é YAML válido, então dispensa dependência de YAML."""
    lista, fallbacks = [], []
    for alias, modelos in politica["aliases"].items():
        nomes = [alias] + [f"{alias}--reserva-{i}" for i in range(1, len(modelos))]
        for nome, id_modelo in zip(nomes, modelos):
            lista.append({"model_name": nome, "litellm_params": parametros(politica, id_modelo),
                          "model_info": {"id": f"{nome}={id_modelo}"}})
        if len(nomes) > 1:
            fallbacks.append({alias: nomes[1:]})
    return {
        "model_list": lista,
        "router_settings": {"num_retries": 1, "fallbacks": fallbacks, "timeout": politica["timeout_s"]},
        "litellm_settings": {
            "turn_off_message_logging": True,   # metadados sim, conteúdo nunca
            "redact_user_api_key_info": True,
            "drop_params": False,
            "json_logs": True,
            "request_timeout": politica["timeout_s"],
        },
        "general_settings": {"master_key": f"os.environ/{CHAVE_ENV}"},
    }


def escrever_privado(caminho: Path, texto: str) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(caminho, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as arquivo:
        arquivo.write(texto)
    os.chmod(caminho, 0o600)


def criar_chave(diretorio: Path) -> tuple[Path, bool]:
    arquivo = diretorio / "gateway.env"
    if arquivo.exists():
        modo = stat.S_IMODE(arquivo.stat().st_mode)
        if modo & 0o077:
            raise ErroGateway(f"{arquivo} tem permissão {oct(modo)}; use chmod 600.")
        return arquivo, False
    escrever_privado(arquivo, f"{CHAVE_ENV}=sk-puck-{secrets.token_urlsafe(32)}\n")
    return arquivo, True


def ler_chave(diretorio: Path) -> str:
    valor = os.environ.get(CHAVE_ENV)
    if valor:
        return valor
    arquivo = diretorio / "gateway.env"
    try:
        for linha in arquivo.read_text(encoding="utf-8").splitlines():
            if linha.startswith(f"{CHAVE_ENV}="):
                return linha.split("=", 1)[1].strip()
    except OSError:
        pass
    raise ErroGateway(f"Chave local não encontrada ({CHAVE_ENV} ou {arquivo}); rode o subcomando chave.")


def requisicao(url: str, corpo: dict | None = None, chave: str | None = None, timeout: float = 120):
    cabecalhos = {"content-type": "application/json"}
    if chave:
        cabecalhos["authorization"] = f"Bearer {chave}"
    dados = json.dumps(corpo).encode() if corpo is not None else None
    pedido = urllib.request.Request(url, data=dados, headers=cabecalhos, method="POST" if dados else "GET")
    inicio = time.monotonic()
    try:
        # Sem proxy: a chave local nunca deve sair da máquina.
        with SEM_PROXY.open(pedido, timeout=timeout) as resposta:
            return resposta.status, json.loads(resposta.read() or b"null"), time.monotonic() - inicio
    except urllib.error.HTTPError as erro:
        return erro.code, None, time.monotonic() - inicio


def smoke(url: str, chave: str, alias: str) -> dict:
    if not eh_loopback(url):
        raise ErroGateway("O smoke só roda contra o gateway local (loopback).")
    url = url.rstrip("/")
    corpo = {"model": alias, "max_tokens": 1, "messages": [{"role": "user", "content": "."}]}
    vivo, _, _ = requisicao(f"{url}/health/liveliness")
    sem_chave, _, _ = requisicao(f"{url}/v1/chat/completions", corpo)
    chave_errada, _, _ = requisicao(f"{url}/v1/chat/completions", corpo, "sk-puck-invalida")
    com_chave, resposta, duracao = requisicao(f"{url}/v1/chat/completions", corpo, chave)
    fora, _, _ = requisicao(f"{url}/v1/chat/completions", {**corpo, "model": "gpt-qualquer"}, chave)
    uso = (resposta or {}).get("usage") or {}
    checks = {
        "vivo": vivo == 200,
        # LiteLLM sem banco recusa com 500/400 em vez de 401; o que importa é não atender.
        "sem_chave_recusado": sem_chave >= 400,
        "chave_errada_recusada": chave_errada >= 400,
        "alias_responde": com_chave == 200,
        "modelo_fora_da_politica_recusado": fora >= 400,
    }
    return {"ok": all(checks.values()), "checks": checks, "alias": alias,
            "latencia_ms": round(duracao * 1000), "modelo_real": (resposta or {}).get("model"),
            "tokens": {"entrada": uso.get("prompt_tokens"), "saida": uso.get("completion_tokens")}}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="comando", required=True)
    p_val = sub.add_parser("validar", help="Valida a política TOML.")
    p_val.add_argument("--politica", default="infra/gateway/gateway.toml", type=Path)
    p_ger = sub.add_parser("gerar", help="Gera a configuração do motor (permissão 600).")
    p_ger.add_argument("--politica", default="infra/gateway/gateway.toml", type=Path)
    p_ger.add_argument("--saida", type=Path, help="Padrão: $PUCK_GATEWAY_DIR/config.yaml")
    p_ger.add_argument("--stdout", action="store_true", help="Imprime em vez de gravar.")
    p_ch = sub.add_parser("chave", help="Cria a chave local do gateway, se não existir.")
    p_ch.add_argument("--dir", type=Path, default=PADRAO_DIR)
    p_sm = sub.add_parser("smoke", help="Smoke contra o gateway local (1 token).")
    p_sm.add_argument("--url", default="http://127.0.0.1:4000")
    p_sm.add_argument("--alias", default="puck/local")
    p_sm.add_argument("--dir", type=Path, default=PADRAO_DIR)
    args = parser.parse_args(argv)
    try:
        if args.comando == "validar":
            politica = ler_politica(args.politica)
            print(json.dumps({"ok": True, "aliases": sorted(politica["aliases"])}, ensure_ascii=False))
        elif args.comando == "gerar":
            texto = json.dumps(gerar_config(ler_politica(args.politica)), indent=2, ensure_ascii=False) + "\n"
            if args.stdout:
                sys.stdout.write(texto)
            else:
                saida = args.saida or PADRAO_DIR / "config.yaml"
                escrever_privado(saida, texto)
                print(json.dumps({"ok": True, "config": str(saida)}, ensure_ascii=False))
        elif args.comando == "chave":
            arquivo, criada = criar_chave(args.dir)
            print(json.dumps({"ok": True, "arquivo": str(arquivo), "criada": criada}, ensure_ascii=False))
        elif args.comando == "smoke":
            resultado = smoke(args.url, ler_chave(args.dir), args.alias)
            print(json.dumps(resultado, ensure_ascii=False))
            return 0 if resultado["ok"] else 1
    except ErroGateway as erro:
        print(json.dumps({"ok": False, "erro": str(erro)}, ensure_ascii=False))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
