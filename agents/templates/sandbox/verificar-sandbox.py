#!/usr/bin/env python3
"""Verifica estaticamente o devcontainer do sandbox da sessão orquestradora (RNF03).

Uso: python3 -I verificar-sandbox.py [pasta] [--se-existir]

`pasta` (padrão `.devcontainer`) contém devcontainer.json, Dockerfile, iniciar-firewall.sh,
conferir-canais-host.sh e dominios-permitidos.txt. Saída: 0 sem achados; 1 com achados (um por linha,
`arquivo: motivo`); 2 em erro de uso, de leitura, link simbólico ou JSON inválido (o devcontainer.json é
JSON estrito, sem comentário). Erro prevalece sobre achados. `--se-existir`: pasta ausente sai 0 com aviso.

Trabalha por allowlist onde dá: chaves de topo do devcontainer.json e de containerEnv/remoteEnv são as
do template; remoteUser e containerUser são exatamente "dev"; userEnvProbe é exatamente "none"; runArgs só
aceita --cap-add NET_ADMIN/NET_RAW; mounts só volume com chaves conhecidas, alvo em ~/.claude ou ~/.codex e
source exato do template para cada alvo; `${...}` só com as variáveis do template; os dois scripts têm
SHA-256 fixado; o Dockerfile só usa FROM, ARG, ENV (só DEBIAN_FRONTEND), RUN, COPY, USER e WORKDIR, e as
linhas de chown/chmod/sudoers são as do template. Configuração alternativa
(`../.devcontainer.json`, `<sub>/devcontainer.json`) reprova.

Limite: conferência textual da configuração; não executa a imagem nem prova o firewall em uso. Um
Dockerfile ofuscado (glob, variável, outro mecanismo de privilégio) pode escapar: mudanças em
`.devcontainer/**` exigem revisão do dono antes do rebuild. Somente biblioteca padrão (Python >= 3.10).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import posixpath
import re
import stat
import sys
from pathlib import Path

CONFIG = "devcontainer.json"
DOCKERFILE = "Dockerfile"
FIREWALL = "iniciar-firewall.sh"
CANAIS = "conferir-canais-host.sh"
LISTA = "dominios-permitidos.txt"
SCRIPT_FIREWALL = "/usr/local/bin/iniciar-firewall.sh"
SCRIPT_CANAIS = "/usr/local/bin/conferir-canais-host.sh"
POST_START = f"/usr/bin/sudo {SCRIPT_FIREWALL} && {SCRIPT_CANAIS}"
# Canais do host que o cliente pode repassar ao contêiner: todos zerados no remoteEnv.
REMOTE_ENV_VAZIAS = ("SSH_AUTH_SOCK", "BROWSER", "GIT_ASKPASS", "VSCODE_GIT_IPC_HANDLE")
CONTAINER_ENV_CHAVES = {"PUCK_SANDBOX"}
# Chaves de topo aceitas: as do template (mais $schema e workspaceMount, conferido abaixo). Qualquer outra
# reprova: comandos de ciclo de vida que rodam antes do firewall, overrideCommand, privileged, capAdd,
# securityOpt, initializeCommand, image, dockerComposeFile, features, customizations etc. userEnvProbe é
# aceita só com o valor "none": o padrão roda os dotfiles de dev (bash -lic) antes do firewall.
CHAVES_TOPO = {"$schema", "name", "build", "runArgs", "remoteUser", "containerUser", "mounts", "containerEnv",
               "remoteEnv", "postStartCommand", "waitFor", "workspaceMount", "userEnvProbe"}
USUARIO = "dev"
USER_ENV_PROBE = "none"
# Alvo aceito -> source exato (volume nomeado do template); outro volume traria dado de fora do sandbox.
SOURCE_POR_ALVO = {"/home/dev/.claude": "puck-sandbox-claude-${devcontainerId}",
                   "/home/dev/.codex": "puck-sandbox-codex-${devcontainerId}"}
ALVOS_MOUNT = set(SOURCE_POR_ALVO)
PREFIXO_WORKSPACE = "/workspaces/"
# Variáveis `${...}` aceitas em qualquer string do JSON; localEnv/env/containerEnv levam dado do host ou PATH.
VARIAVEIS = {"devcontainerId", "localWorkspaceFolder", "localWorkspaceFolderBasename", "containerWorkspaceFolder"}

# Mudou um dos scripts? Revise a mudança e só então atualize o hash (sha256sum <arquivo>).
SHA256_SCRIPTS = {
    FIREWALL: "de2207ac3d0df8f5e90ca64080febfdd80ccbc0bea6c3ac15e842eb65297b40f",
    CANAIS: "e56ebee01c657867d7b94c7e0e2ab3a78e725a3c2e4a641332704577aaaefe20",
}

CAPS_PERMITIDAS = {"NET_ADMIN", "NET_RAW"}
# Chave aceita em mount na forma string -> nome canônico (aliases do Docker contam como repetição).
CHAVES_MOUNT = {"type": "type", "source": "source", "src": "source", "target": "target", "dst": "target",
                "destination": "target", "readonly": "readonly", "ro": "readonly"}
CHAVES_MOUNT_OBJETO = {"type", "source", "target"}
CHAVES_WORKSPACE = {"type", "source", "target", "consistency"}
BUILD_PROIBIDAS = ("options", "target", "cacheFrom")

# Trechos exatos do Dockerfile do template que podem citar sudoers ou mudar dono/modo dos scripts.
TRECHOS_DOCKERFILE = (
    "RUN chown root:root /usr/local/bin/iniciar-firewall.sh /usr/local/bin/conferir-canais-host.sh "
    "/etc/sandbox/dominios-permitidos.txt",
    "&& chmod 0755 /usr/local/bin/iniciar-firewall.sh /usr/local/bin/conferir-canais-host.sh",
    "&& chmod 0644 /etc/sandbox/dominios-permitidos.txt",
    "&& printf 'dev ALL=(root) NOPASSWD: /usr/local/bin/iniciar-firewall.sh \"\"\\n' > /etc/sudoers.d/puck-firewall",
    "&& chmod 0440 /etc/sudoers.d/puck-firewall",
    "&& visudo -cf /etc/sudoers.d/puck-firewall",
)
PROTEGIDOS = ("iniciar-firewall.sh", "conferir-canais-host.sh", "/etc/sandbox")
COPIAS_TEMPLATE = {
    f"COPY {FIREWALL} {SCRIPT_FIREWALL}",
    f"COPY {CANAIS} {SCRIPT_CANAIS}",
    f"COPY {LISTA} /etc/sandbox/{LISTA}",
}
DESTINOS_PROTEGIDOS = (SCRIPT_FIREWALL, SCRIPT_CANAIS, "/etc/sandbox")
# Instruções aceitas no Dockerfile. Fora dela: HEALTHCHECK (roda antes do firewall), ENTRYPOINT, CMD, ONBUILD,
# VOLUME, SHELL, ADD (URL e extração), LABEL, EXPOSE, STOPSIGNAL, MAINTAINER e instrução inexistente.
INSTRUCOES = {"FROM", "ARG", "ENV", "RUN", "COPY", "USER", "WORKDIR"}

RE_VERSAO = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
RE_DIGEST = re.compile(r"\S+@sha256:[0-9a-f]{64}")
RE_PIPE_SHELL = re.compile(r"\|\s*(\S*/)?(sh|bash|dash|zsh)\b")
RE_HOST = re.compile(r"(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", re.ASCII)
RE_DROP4 = re.compile(r"(?m)^[^#\n]*(?<![\w6])iptables\s+-P\s+OUTPUT\s+DROP\b")
RE_DROP6 = re.compile(r"(?m)^[^#\n]*\bip6tables\s+-P\s+OUTPUT\s+DROP\b")
RE_DIRETIVA = re.compile(r"^\s*#\s*(syntax|escape|check)\s*=", re.IGNORECASE)
RE_HEREDOC = re.compile(r"<<-?\s*[\"']?[A-Za-z_]")
RE_DONO_MODO = re.compile(r"\bch(own|mod)\b|--ch(own|mod)", re.IGNORECASE)
RE_CONTROLE = re.compile(r"[\x00-\x1f\x7f]")
RE_CONTROLE_DOCKERFILE = re.compile(r"[\x00-\x08\x0a-\x1f\x7f-\x9f]")
RE_DESTINO_COPY = re.compile(r"[A-Za-z0-9_./-]+")
RE_VARIAVEL = re.compile(r"\$\{([A-Za-z]+)\}")
# ENV só define DEBIAN_FRONTEND: PATH, BASH_ENV, LD_PRELOAD etc. chegariam ao postStartCommand.
RE_ENV_OK = re.compile(r"DEBIAN_FRONTEND(=|\s+)([\"']?)[A-Za-z]+\2")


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
        with open(caminho, encoding="utf-8", newline="" if nome == DOCKERFILE else None) as fh:
            return fh.read()
    except (OSError, UnicodeDecodeError) as exc:
        raise ErroLeitura(f"{nome}: leitura falhou ({exc})") from exc


def normalizar_cap(valor: str) -> str:
    cap = valor.strip().upper()
    return cap[4:] if cap.startswith("CAP_") else cap


def caps_invalidas(valor: str) -> list[str]:
    return [c for c in (normalizar_cap(v) for v in valor.split(",")) if c not in CAPS_PERMITIDAS]


def verificar_run_args(run_args, achados: list[str]) -> None:
    """Allowlist: só `--cap-add=X` ou `--cap-add X` com X em NET_ADMIN/NET_RAW; o resto reprova."""
    if not isinstance(run_args, list) or not all(isinstance(a, str) for a in run_args):
        achados.append("runArgs deve ser lista de strings")
        return
    i = 0
    while i < len(run_args):
        arg = run_args[i]
        if arg.startswith("--cap-add="):
            valor = arg[len("--cap-add="):]
        elif arg == "--cap-add" and i + 1 < len(run_args):
            i += 1
            valor = run_args[i]
        else:
            achados.append(f"runArgs: {arg!r} não aceito (só --cap-add NET_ADMIN/NET_RAW)")
            i += 1
            continue
        ruins = caps_invalidas(valor)
        if ruins:
            achados.append(f"runArgs: --cap-add fora da allowlist NET_ADMIN/NET_RAW: {', '.join(ruins)}")
        i += 1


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


def texto_inseguro(texto: str) -> bool:
    """Aspas mudam a leitura CSV do Docker; controle (quebra de linha) corta o registro."""
    return '"' in texto or "'" in texto or bool(RE_CONTROLE.search(texto))


def mount_texto(item: str) -> tuple[dict[str, str] | None, str]:
    """Forma string: só chaves conhecidas, sem aspas, sem repetição (aliases contam)."""
    if texto_inseguro(item):
        return None, "aspas ou caractere de controle"
    dados: dict[str, str] = {}
    for parte in item.split(","):
        chave, _, valor = parte.partition("=")
        canonica = CHAVES_MOUNT.get(chave.strip().lower())
        if canonica is None:
            return None, f"chave não aceita ({chave.strip()})"
        if canonica in dados:
            return None, f"chave repetida ({canonica})"
        dados[canonica] = valor.strip()
    return dados, ""


def mount_objeto(item: dict) -> tuple[dict[str, str] | None, str]:
    """Forma objeto: só type, source e target, valores string sem separador do --mount."""
    extras = sorted(set(item) - CHAVES_MOUNT_OBJETO)
    if extras:
        return None, f"chave não aceita ({', '.join(map(str, extras))})"
    for chave, valor in item.items():
        if not isinstance(valor, str) or texto_inseguro(valor) or "," in valor or "=" in valor:
            return None, f"valor inválido em {chave}"
    return dict(item), ""


def verificar_mounts(mounts, achados: list[str]) -> None:
    if not isinstance(mounts, list):
        achados.append("mounts deve ser lista")
        return
    fontes: set[str] = set()
    for item in mounts:
        if "docker.sock" in json.dumps(item):
            achados.append(f"mounts: socket do Docker proibido: {item}")
            continue
        if isinstance(item, str):
            dados, motivo = mount_texto(item)
        elif isinstance(item, dict):
            dados, motivo = mount_objeto(item)
        else:
            dados, motivo = None, "item inválido"
        if dados is None:
            achados.append(f"mounts: {motivo}: {item!r}")
            continue
        tipo = dados.get("type")
        if not isinstance(tipo, str) or tipo.strip().lower() != "volume":
            achados.append(f"mounts: só type=volume é aceito (bind ou tipo ausente reprova): {item}")
        alvo = dados.get("target")
        if alvo not in ALVOS_MOUNT:
            achados.append(f"mounts: target fora da allowlist {sorted(ALVOS_MOUNT)}: {item}")
        elif dados.get("source") != SOURCE_POR_ALVO[alvo]:
            achados.append(f"mounts: source deve ser {SOURCE_POR_ALVO[alvo]} para {alvo}: {item}")
        fonte = dados.get("source")
        if fonte in fontes:
            achados.append(f"mounts: source repetido entre mounts ({fonte})")
        fontes.add(fonte)


def verificar_workspace_mount(valor, achados: list[str]) -> None:
    if not isinstance(valor, str):
        achados.append("workspaceMount deve ser string k=v")
        return
    if texto_inseguro(valor):
        achados.append("workspaceMount: aspas ou caractere de controle")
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
    alvo = dados.get("target", "")
    if not alvo.startswith(PREFIXO_WORKSPACE) or alvo == PREFIXO_WORKSPACE or ".." in alvo:
        achados.append(f"workspaceMount: target deve ficar sob {PREFIXO_WORKSPACE}, sem ..")


def textos_json(valor):
    """Todas as strings do JSON (chaves e valores, recursivo)."""
    if isinstance(valor, str):
        yield valor
    elif isinstance(valor, list):
        for v in valor:
            yield from textos_json(v)
    elif isinstance(valor, dict):
        for k, v in valor.items():
            yield str(k)
            yield from textos_json(v)


def variaveis_proibidas(texto: str) -> list[str]:
    """Cada `${` tem de abrir uma variável da allowlist; `${localEnv:X}`, `${env:X}`, `${containerEnv:X}`,
    variável desconhecida ou `${` sem fechamento reprovam."""
    ruins, inicio = [], texto.find("${")
    while inicio != -1:
        m = RE_VARIAVEL.match(texto, inicio)
        if not m or m.group(1) not in VARIAVEIS:
            ruins.append(texto[inicio:inicio + 40])
        inicio = texto.find("${", inicio + 2)
    return ruins


def verificar_build(build, achados: list[str]) -> None:
    if not isinstance(build, dict):
        achados.append("build ausente: a imagem vem do Dockerfile do sandbox")
        return
    if build.get("dockerfile") != DOCKERFILE:
        achados.append(f"build.dockerfile deve ser {DOCKERFILE}")
    if build.get("context") != ".":
        achados.append("build.context deve ser .")
    for chave in BUILD_PROIBIDAS:
        if chave in build:
            achados.append(f"build.{chave} proibido (muda a construção da imagem)")
    args = build.get("args", {})
    if not isinstance(args, dict):
        achados.append("build.args deve ser objeto")
        return
    for chave, valor in args.items():
        if chave.endswith("_VERSION") and not (isinstance(valor, str) and RE_VERSAO.fullmatch(valor)):
            achados.append(f"build.args.{chave} deve ser versão exata X.Y.Z, não {valor!r}")


def verificar_config(dados) -> list[str]:
    achados: list[str] = []
    if not isinstance(dados, dict):
        return ["não é objeto JSON"]
    for chave in sorted(set(dados) - CHAVES_TOPO):
        achados.append(f"chave {chave!r} não aceita (allowlist de chaves de topo do template)")
    for chave in ("remoteUser", "containerUser"):
        usuario = dados.get(chave)
        if usuario != USUARIO:
            # Exato: "00", "+0", "000:0" e "dev:0" também dão root (uid ou grupo) no Docker.
            achados.append(f'{chave} deve ser "{USUARIO}" (exato, como no template; encontrado: {usuario!r})')
    if dados.get("userEnvProbe") != USER_ENV_PROBE:
        achados.append(f'userEnvProbe deve ser "{USER_ENV_PROBE}" (o padrão roda os dotfiles de dev antes do '
                       f'firewall; encontrado: {dados.get("userEnvProbe")!r})')
    if "runArgs" in dados:
        verificar_run_args(dados["runArgs"], achados)
    verificar_build(dados.get("build"), achados)
    if "mounts" in dados:
        verificar_mounts(dados["mounts"], achados)
    if "workspaceMount" in dados:
        verificar_workspace_mount(dados["workspaceMount"], achados)
    for chave, aceitas in (("containerEnv", CONTAINER_ENV_CHAVES), ("remoteEnv", set(REMOTE_ENV_VAZIAS))):
        if chave not in dados:
            continue
        if not isinstance(dados[chave], dict):
            achados.append(f"{chave} deve ser objeto")
            continue
        for nome in sorted(set(dados[chave]) - aceitas):
            achados.append(f"{chave}.{nome} não aceita (só as chaves do template: {', '.join(sorted(aceitas))})")
    remote_env = dados.get("remoteEnv")
    for nome in REMOTE_ENV_VAZIAS:
        if not isinstance(remote_env, dict) or remote_env.get(nome) != "":
            achados.append(f'remoteEnv.{nome} deve ser "" (canal do host)')
    for texto in textos_json(dados):
        for trecho in variaveis_proibidas(texto):
            achados.append(f"variável fora da allowlist {sorted(VARIAVEIS)}: {trecho!r}")
    if dados.get("postStartCommand") != POST_START:
        achados.append(f"postStartCommand deve ser exatamente {POST_START!r}")
    if dados.get("waitFor", "postStartCommand") != "postStartCommand":
        achados.append("waitFor deve ser postStartCommand (a sessão só começa depois do firewall)")
    return achados


def caractere_proibido_dockerfile(linha: str) -> bool:
    return bool(RE_CONTROLE_DOCKERFILE.search(linha)) or (
        not linha.lstrip(" \t").startswith("#") and not linha.isascii()
    )


def linhas_logicas(linhas_fisicas: list[str]) -> list[str]:
    """Junta continuações como o Docker: tira a barra invertida e a quebra, sem inserir espaço.

    Comentário e linha vazia dentro de uma continuação são descartados, como no Docker.
    """
    linhas, atual = [], ""
    for linha in linhas_fisicas:
        sem_espacos = linha.rstrip(" \t")
        if not sem_espacos or sem_espacos.lstrip(" \t").startswith("#"):
            continue
        if (sem_espacos.endswith("\\") and not sem_espacos.endswith("\\\\")
                and not caractere_proibido_dockerfile(linha)):
            atual += sem_espacos[:-1]
            continue
        linhas.append(atual + linha)
        atual = ""
    if atual:
        linhas.append(atual)
    return linhas


def verificar_copy(linha: str, argumentos: str) -> str | None:
    if linha in COPIAS_TEMPLATE:
        return None
    while argumentos.startswith("--"):
        partes = argumentos.split(maxsplit=1)
        argumentos = partes[1] if len(partes) == 2 else ""
    if argumentos.startswith("["):
        try:
            caminhos = json.loads(argumentos)
        except json.JSONDecodeError:
            caminhos = []
    else:
        caminhos = argumentos.split()
        if any('"' in parte or "'" in parte or "\\" in parte for parte in caminhos):
            caminhos = []
    if not isinstance(caminhos, list) or len(caminhos) < 2 or not all(isinstance(p, str) for p in caminhos):
        return "COPY exige origem e destino em formato reconhecido"
    destino = caminhos[-1]
    if not RE_DESTINO_COPY.fullmatch(destino):
        return "COPY exige destino literal"
    if not destino.startswith("/"):
        return "COPY com destino relativo proibido"
    destino = posixpath.normpath("/" + destino.lstrip("/"))
    if any(destino == p or destino.startswith(p + "/") or p.startswith(destino.rstrip("/") + "/")
           for p in DESTINOS_PROTEGIDOS):
        return "COPY sobre arquivo protegido ou diretório relacionado fora da linha do template"
    return None


def sem_trechos_do_template(linha: str) -> str:
    for trecho in TRECHOS_DOCKERFILE:
        linha = linha.replace(trecho, " ")
    return linha


def verificar_dockerfile(texto: str) -> list[str]:
    achados: list[str] = []
    tem_from = False
    ultimo_user: str | None = None
    linhas_fisicas = [linha.removesuffix("\r") for linha in texto.split("\n")]
    for numero, linha in enumerate(linhas_fisicas, 1):
        if caractere_proibido_dockerfile(linha):
            achados.append(f"linha {numero}: caractere de controle ou fora do ASCII")
        if RE_DIRETIVA.match(linha):
            achados.append(f"diretiva de parser proibida (muda a leitura do arquivo): {linha.strip()!r}")
    for linha in linhas_logicas(linhas_fisicas):
        if caractere_proibido_dockerfile(linha):
            continue
        conteudo = linha.strip()
        if not conteudo or conteudo.startswith("#"):
            continue
        partes = conteudo.split()
        instrucao = partes[0].upper()
        if instrucao not in INSTRUCOES:
            achados.append(f"instrução fora da allowlist {sorted(INSTRUCOES)}: {conteudo}")
            continue
        if instrucao == "FROM":
            tem_from = True
            imagem = next((p for p in partes[1:] if not p.startswith("--")), "")
            if not RE_DIGEST.fullmatch(imagem):
                achados.append(f"FROM sem digest @sha256 de 64 hex: {conteudo}")
        elif instrucao == "ENV" and not RE_ENV_OK.fullmatch(conteudo[len(partes[0]):].strip()):
            achados.append(f"ENV só aceita DEBIAN_FRONTEND: {conteudo}")
        elif instrucao == "USER":
            ultimo_user = " ".join(partes[1:])
        if instrucao in ("RUN", "COPY") and RE_HEREDOC.search(conteudo):
            achados.append(f"heredoc proibido: {conteudo}")
        elif instrucao == "COPY":
            erro = verificar_copy(linha, conteudo[len(partes[0]):].strip())
            if erro:
                achados.append(f"{erro}: {conteudo}")
        if RE_PIPE_SHELL.search(conteudo):
            achados.append(f"pipe para shell proibido: {conteudo}")
        resto = sem_trechos_do_template(conteudo)
        if "sudoers" in resto.lower():
            achados.append(f"sudoers fora da linha do template: {conteudo}")
        if RE_DONO_MODO.search(resto) and any(p in resto for p in PROTEGIDOS):
            achados.append(f"chown/chmod sobre script ou allowlist fora da linha do template: {conteudo}")
    if not tem_from:
        achados.append("nenhuma instrução FROM")
    if ultimo_user != "dev":
        achados.append(f"a última instrução USER deve ser 'USER dev' (encontrado: {ultimo_user!r})")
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


def hash_diverge(nome: str, texto: str) -> list[str]:
    atual = hashlib.sha256(texto.encode("utf-8")).hexdigest()
    if atual == SHA256_SCRIPTS[nome]:
        return []
    return [f"SHA-256 {atual} diverge do fixado no verificador; revise a mudança no script e, se aceita, "
            f"atualize SHA256_SCRIPTS conscientemente"]


def verificar_firewall(texto: str) -> list[str]:
    achados = []
    if not RE_DROP4.search(texto):
        achados.append("falta 'iptables -P OUTPUT DROP'")
    if not RE_DROP6.search(texto):
        achados.append("falta 'ip6tables -P OUTPUT DROP'")
    return achados + hash_diverge(FIREWALL, texto)


def verificar_canais(texto: str) -> list[str]:
    return hash_diverge(CANAIS, texto)


def configs_alternativas(pasta: Path) -> list[str]:
    """O cliente oferece abrir `../.devcontainer.json` e `<pasta>/<sub>/devcontainer.json`: reprova."""
    achados = []
    if os.path.lexists(pasta / ".." / ".devcontainer.json"):
        achados.append("../.devcontainer.json: configuração alternativa proibida (o cliente pode abri-la)")
    for item in sorted(pasta.iterdir()):
        if item.is_dir() and os.path.lexists(item / CONFIG):
            achados.append(f"{item.name}/{CONFIG}: configuração alternativa proibida (o cliente pode abri-la)")
    return achados


def verificar_pasta(pasta: Path) -> tuple[list[str], list[str]]:
    """Devolve (erros, achados). Erros vêm de leitura, link simbólico e JSON inválido."""
    erros: list[str] = []
    achados: list[str] = []
    textos: dict[str, str | None] = {}
    for nome in (CONFIG, DOCKERFILE, FIREWALL, CANAIS, LISTA):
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
    regras = ((DOCKERFILE, verificar_dockerfile), (LISTA, verificar_lista), (FIREWALL, verificar_firewall),
              (CANAIS, verificar_canais))
    for nome, regra in regras:
        texto = textos[nome]
        if texto is None:
            if not any(e.startswith(f"{nome}:") for e in erros):
                achados.append(f"{nome}: ausente")
            continue
        achados += [f"{nome}: {a}" for a in regra(texto)]
    try:
        achados += configs_alternativas(pasta)
    except OSError as exc:
        erros.append(f"{pasta}: listagem falhou ({exc})")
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
