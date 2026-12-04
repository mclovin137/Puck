#!/usr/bin/env python3
"""Verifica estaticamente o devcontainer do sandbox da sessão orquestradora (RNF03).

Uso: python3 -I verificar-sandbox.py [pasta] [--se-existir]

`pasta` (padrão `.devcontainer`) contém devcontainer.json, Dockerfile, iniciar-firewall.sh e
dominios-permitidos.txt. Saída: 0 sem achados; 1 com achados (um por linha, `arquivo: motivo`);
2 em erro de uso, de leitura, link simbólico ou JSON inválido (o devcontainer.json é JSON estrito,
sem comentário). Erro prevalece sobre achados. `--se-existir`: pasta ausente sai 0 com aviso.

Limite: conferência textual da configuração; não executa a imagem nem prova o firewall em uso.
Somente biblioteca padrão (Python >= 3.10).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
from pathlib import Path

CONFIG = "devcontainer.json"
DOCKERFILE = "Dockerfile"
FIREWALL = "iniciar-firewall.sh"
LISTA = "dominios-permitidos.txt"
SCRIPT_FIREWALL = "/usr/local/bin/iniciar-firewall.sh"

CAPS_PERMITIDAS = {"NET_ADMIN", "NET_RAW"}
FLAGS_COM_VALOR = {"--network", "--net", "--pid", "--ipc", "--uts", "--userns", "--cgroupns", "--cap-add",
                   "--security-opt", "-v", "--volume", "--mount", "--device", "--env-file", "-e", "--env",
                   "--volumes-from"}
NAMESPACES_HOST = {"--pid", "--ipc", "--uts", "--userns", "--cgroupns"}
FLAGS_PROIBIDAS = {"-v", "--volume", "--mount", "--device", "--env-file", "-e", "--env", "--volumes-from"}
CHAVES_WORKSPACE = {"type", "source", "target", "consistency"}

RE_VERSAO = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
RE_DIGEST = re.compile(r"\S+@sha256:[0-9a-f]{64}")
RE_URL = re.compile(r"https?://", re.IGNORECASE)
RE_PIPE_SHELL = re.compile(r"\|\s*(\S*/)?(sh|bash|dash|zsh)\b")
RE_HOST = re.compile(r"(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", re.ASCII)
RE_DROP4 = re.compile(r"(?m)^[^#\n]*(?<![\w6])iptables\s+-P\s+OUTPUT\s+DROP\b")
RE_DROP6 = re.compile(r"(?m)^[^#\n]*\bip6tables\s+-P\s+OUTPUT\s+DROP\b")


class ErroLeitura(Exception):
    pass


def ler(pasta: Path, nome: str) -> str | None:
    """Texto do arquivo, None se ausente. Link simbólico, não regular ou ilegível: ErroLeitura."""
    caminho = pasta / nome
    if caminho.is_symlink():
        raise ErroLeitura(f"{nome}: link simbólico recusado")
    if not os.path.lexists(caminho):
        return None
    if not stat.S_ISREG(os.lstat(caminho).st_mode):
        raise ErroLeitura(f"{nome}: não é arquivo regular")
    try:
        with open(caminho, encoding="utf-8") as fh:
            return fh.read()
    except (OSError, UnicodeDecodeError) as exc:
        raise ErroLeitura(f"{nome}: leitura falhou ({exc})") from exc


def normalizar_cap(valor: str) -> str:
    cap = valor.strip().upper()
    return cap[4:] if cap.startswith("CAP_") else cap


def caps_invalidas(valor: str) -> list[str]:
    return [c for c in (normalizar_cap(v) for v in valor.split(",")) if c not in CAPS_PERMITIDAS]


def security_opt_ruim(valor: str) -> bool:
    v = valor.strip().lower().replace("=", ":")
    return "unconfined" in v or v == "no-new-privileges:false"


def separar_args(run_args: list[str]) -> list[tuple[str, str | None]]:
    """Normaliza `--x=y`, `--x y`, `-e y` e `-eY` em pares (flag, valor)."""
    pares, i = [], 0
    while i < len(run_args):
        arg = run_args[i]
        if arg.startswith("--") and "=" in arg:
            nome, valor = arg.split("=", 1)
            pares.append((nome, valor))
        elif arg in FLAGS_COM_VALOR:
            valor = run_args[i + 1] if i + 1 < len(run_args) else ""
            pares.append((arg, valor))
            i += 1
        elif arg[:2] in ("-e", "-v") and not arg.startswith("--") and len(arg) > 2:
            pares.append((arg[:2], arg[2:]))
        else:
            pares.append((arg, None))
        i += 1
    return pares


def verificar_run_args(run_args, achados: list[str]) -> None:
    if not isinstance(run_args, list) or not all(isinstance(a, str) for a in run_args):
        achados.append("runArgs deve ser lista de strings")
        return
    for nome, valor in separar_args(run_args):
        flag = nome.lower()
        v = (valor or "").strip().lower()
        if flag == "--privileged":
            achados.append("runArgs: --privileged proibido")
        elif flag in ("--network", "--net") and (v == "host" or v.startswith("container:")):
            achados.append(f"runArgs: {nome}={valor} compartilha a rede de fora do contêiner")
        elif flag in NAMESPACES_HOST and (v == "host" or v.startswith("container:")):
            achados.append(f"runArgs: {nome}={valor} compartilha namespace de fora do contêiner")
        elif flag == "--cap-add":
            ruins = caps_invalidas(valor or "")
            if ruins:
                achados.append(f"runArgs: --cap-add fora da allowlist NET_ADMIN/NET_RAW: {', '.join(ruins)}")
        elif flag == "--security-opt" and security_opt_ruim(valor or ""):
            achados.append(f"runArgs: --security-opt {valor} enfraquece o isolamento")
        elif flag in FLAGS_PROIBIDAS:
            achados.append(f"runArgs: {nome} proibido (montagem, dispositivo ou variável do host)")


def pares_kv(texto: str) -> tuple[dict[str, str], list[str]]:
    """`k=v,k2=v2` em dicionário; devolve também as chaves repetidas."""
    dados, repetidas = {}, []
    for parte in texto.split(","):
        chave, _, valor = parte.partition("=")
        chave = chave.strip().lower()
        if chave in dados:
            repetidas.append(chave)
        dados[chave] = valor.strip()
    return dados, repetidas


def verificar_mounts(mounts, achados: list[str]) -> None:
    if not isinstance(mounts, list):
        achados.append("mounts deve ser lista")
        return
    for item in mounts:
        if "docker.sock" in json.dumps(item):
            achados.append(f"mounts: socket do Docker proibido: {item}")
            continue
        if isinstance(item, str):
            dados, repetidas = pares_kv(item)
            if repetidas:
                achados.append(f"mounts: chave repetida ({', '.join(repetidas)}): {item}")
                continue
        elif isinstance(item, dict):
            dados = {str(k).lower(): v for k, v in item.items()}
        else:
            achados.append(f"mounts: item inválido: {item!r}")
            continue
        tipo = dados.get("type")
        if not isinstance(tipo, str) or tipo.strip().lower() != "volume":
            achados.append(f"mounts: só type=volume é aceito (bind ou tipo ausente reprova): {item}")


def verificar_workspace_mount(valor, achados: list[str]) -> None:
    if not isinstance(valor, str):
        achados.append("workspaceMount deve ser string k=v")
        return
    dados, repetidas = pares_kv(valor)
    if repetidas:
        achados.append(f"workspaceMount: chave repetida ({', '.join(repetidas)})")
        return
    extras = sorted(set(dados) - CHAVES_WORKSPACE)
    if extras:
        achados.append(f"workspaceMount: chave não aceita ({', '.join(extras)})")
    if dados.get("type", "").lower() != "bind":
        achados.append("workspaceMount: type=bind obrigatório")
    if dados.get("source") != "${localWorkspaceFolder}":
        achados.append("workspaceMount: source deve ser exatamente ${localWorkspaceFolder}")
    if not dados.get("target"):
        achados.append("workspaceMount: target obrigatório")


def contem_texto(valor, texto: str) -> bool:
    if isinstance(valor, str):
        return texto in valor
    if isinstance(valor, list):
        return any(contem_texto(v, texto) for v in valor)
    if isinstance(valor, dict):
        return any(contem_texto(v, texto) for v in valor.values())
    return False


def verificar_config(dados) -> list[str]:
    achados: list[str] = []
    if not isinstance(dados, dict):
        return ["não é objeto JSON"]
    for chave in ("remoteUser", "containerUser"):
        usuario = dados.get(chave)
        if not isinstance(usuario, str) or not usuario.strip():
            achados.append(f"{chave} ausente")
        elif usuario.strip().split(":")[0].lower() in ("root", "0"):
            achados.append(f"{chave} não pode ser root")
    if "runArgs" in dados:
        verificar_run_args(dados["runArgs"], achados)
    if dados.get("privileged", False) is not False:
        achados.append("privileged deve estar ausente ou false")
    if "capAdd" in dados:
        caps = dados["capAdd"]
        if not isinstance(caps, list) or not all(isinstance(c, str) for c in caps):
            achados.append("capAdd deve ser lista de strings")
        else:
            ruins = [r for c in caps for r in caps_invalidas(c)]
            if ruins:
                achados.append(f"capAdd fora da allowlist NET_ADMIN/NET_RAW: {', '.join(ruins)}")
    if "securityOpt" in dados:
        opts = dados["securityOpt"]
        if not isinstance(opts, list) or not all(isinstance(o, str) for o in opts):
            achados.append("securityOpt deve ser lista de strings")
        else:
            for opt in opts:
                if security_opt_ruim(opt):
                    achados.append(f"securityOpt {opt} enfraquece o isolamento")
    if "initializeCommand" in dados:
        achados.append("initializeCommand proibido (roda no host)")
    for chave in ("image", "dockerComposeFile"):
        if chave in dados:
            achados.append(f"{chave} proibido: a imagem vem do Dockerfile do sandbox")
    build = dados.get("build")
    if not isinstance(build, dict):
        achados.append("build ausente: a imagem vem do Dockerfile do sandbox")
    else:
        if build.get("dockerfile") != DOCKERFILE:
            achados.append(f"build.dockerfile deve ser {DOCKERFILE}")
        if build.get("context") != ".":
            achados.append("build.context deve ser .")
        args = build.get("args", {})
        if not isinstance(args, dict):
            achados.append("build.args deve ser objeto")
        else:
            for chave, valor in args.items():
                if chave.endswith("_VERSION") and not (isinstance(valor, str) and RE_VERSAO.fullmatch(valor)):
                    achados.append(f"build.args.{chave} deve ser versão exata X.Y.Z, não {valor!r}")
    if "mounts" in dados:
        verificar_mounts(dados["mounts"], achados)
    if "workspaceMount" in dados:
        verificar_workspace_mount(dados["workspaceMount"], achados)
    for chave in ("containerEnv", "remoteEnv"):
        if chave not in dados:
            continue
        env = dados[chave]
        if not isinstance(env, dict):
            achados.append(f"{chave} deve ser objeto")
        elif any(contem_texto(v, "${localEnv:") for v in env.values()):
            achados.append(f"{chave}: ${{localEnv:...}} proibido (leva variável do host)")
    if not contem_texto(dados.get("postStartCommand"), SCRIPT_FIREWALL):
        achados.append(f"postStartCommand deve rodar {SCRIPT_FIREWALL}")
    if dados.get("features") not in (None, {}):
        achados.append("features proibido (instala código fora do Dockerfile)")
    return achados


def linhas_logicas(texto: str) -> list[str]:
    """Junta continuações com barra invertida no fim da linha."""
    linhas, atual = [], ""
    for linha in texto.splitlines():
        if linha.rstrip().endswith("\\"):
            atual += linha.rstrip()[:-1] + " "
            continue
        linhas.append(atual + linha)
        atual = ""
    if atual:
        linhas.append(atual)
    return linhas


def verificar_dockerfile(texto: str) -> list[str]:
    achados: list[str] = []
    tem_from = False
    for linha in linhas_logicas(texto):
        conteudo = linha.strip()
        if not conteudo or conteudo.startswith("#"):
            continue
        partes = conteudo.split()
        instrucao = partes[0].upper()
        if instrucao == "FROM":
            tem_from = True
            imagem = next((p for p in partes[1:] if not p.startswith("--")), "")
            if not RE_DIGEST.fullmatch(imagem):
                achados.append(f"FROM sem digest @sha256 de 64 hex: {conteudo}")
        elif instrucao == "ADD" and RE_URL.search(conteudo):
            achados.append(f"ADD de URL proibido: {conteudo}")
        if RE_PIPE_SHELL.search(conteudo):
            achados.append(f"pipe para shell proibido: {conteudo}")
    if not tem_from:
        achados.append("nenhuma instrução FROM")
    return achados


def verificar_lista(texto: str) -> list[str]:
    achados, uteis = [], 0
    for numero, linha in enumerate(texto.splitlines(), 1):
        dominio = linha.split("#", 1)[0].strip()
        if not dominio:
            continue
        uteis += 1
        if not RE_HOST.fullmatch(dominio):
            achados.append(f"linha {numero}: {dominio!r} não é hostname em minúsculas (sem curinga, IP ou CIDR)")
    if uteis == 0:
        achados.append("allowlist vazia")
    return achados


def verificar_firewall(texto: str) -> list[str]:
    achados = []
    if not RE_DROP4.search(texto):
        achados.append("falta 'iptables -P OUTPUT DROP'")
    if not RE_DROP6.search(texto):
        achados.append("falta 'ip6tables -P OUTPUT DROP'")
    return achados


def verificar_pasta(pasta: Path) -> tuple[list[str], list[str]]:
    """Devolve (erros, achados). Erros vêm de leitura, link simbólico e JSON inválido."""
    erros: list[str] = []
    achados: list[str] = []
    textos: dict[str, str | None] = {}
    for nome in (CONFIG, DOCKERFILE, FIREWALL, LISTA):
        try:
            textos[nome] = ler(pasta, nome)
        except ErroLeitura as exc:
            erros.append(str(exc))
            textos[nome] = None
    config = textos[CONFIG]
    if config is None:
        if not any(e.startswith(f"{CONFIG}:") for e in erros):
            achados.append(f"{CONFIG}: ausente")
    else:
        try:
            dados = json.loads(config)
        except json.JSONDecodeError as exc:
            erros.append(f"{CONFIG}: JSON inválido (o template é JSON estrito, sem comentário): {exc}")
        else:
            achados += [f"{CONFIG}: {a}" for a in verificar_config(dados)]
    regras = ((DOCKERFILE, verificar_dockerfile), (LISTA, verificar_lista), (FIREWALL, verificar_firewall))
    for nome, regra in regras:
        texto = textos[nome]
        if texto is None:
            if not any(e.startswith(f"{nome}:") for e in erros):
                achados.append(f"{nome}: ausente")
            continue
        achados += [f"{nome}: {a}" for a in regra(texto)]
    return erros, achados


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pasta", nargs="?", default=".devcontainer", type=Path)
    ap.add_argument("--se-existir", action="store_true", help="pasta ausente sai 0 com aviso")
    a = ap.parse_args(argv)
    if not os.path.lexists(a.pasta):
        if a.se_existir:
            print(f"AVISO: {a.pasta} ausente; nada a verificar", file=sys.stderr)
            return 0
        print(f"erro: pasta ausente: {a.pasta}", file=sys.stderr)
        return 2
    if a.pasta.is_symlink() or not a.pasta.is_dir():
        print(f"erro: {a.pasta} não é diretório (link simbólico é recusado)", file=sys.stderr)
        return 2
    erros, achados = verificar_pasta(a.pasta)
    for achado in achados:
        print(achado)
    if erros:
        for erro in erros:
            print(f"erro: {erro}", file=sys.stderr)
        return 2
    if achados:
        print(f"{len(achados)} achado(s) no sandbox em {a.pasta}", file=sys.stderr)
        return 1
    print(f"sandbox ok: {a.pasta}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
