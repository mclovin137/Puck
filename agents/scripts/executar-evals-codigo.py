#!/usr/bin/env python3
"""Executa avaliações de código em fixtures descartáveis via Docker local."""
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tempfile


MAX_ARQUIVOS = 32
MAX_BYTES_ARQUIVO = 1024 * 1024
MAX_BYTES_TOTAL = 4 * 1024 * 1024
MAX_JSON = 8 * 1024 * 1024
TIMEOUT_CLIENTE = 120
TIMEOUT_DOCKER = 30
LIMITE_SAIDA = 1024 * 1024


def json_unico(pares):
    obj = {}
    for chave, valor in pares:
        if chave in obj:
            raise ValueError("JSON contém chave duplicada")
        obj[chave] = valor
    return obj


def ler_json(caminho):
    caminho = Path(caminho)
    if caminho.is_symlink() or not caminho.is_file():
        raise ValueError("arquivo JSON deve ser regular e não ser link")
    bruto = caminho.read_bytes()
    if len(bruto) > MAX_JSON:
        raise ValueError("JSON excede limite de tamanho")
    return json.loads(bruto.decode("utf-8"), object_pairs_hook=json_unico,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError("constante JSON inválida")))


def caminho_relativo(nome):
    if not isinstance(nome, str) or not nome or "\\" in nome or "\x00" in nome:
        raise ValueError("caminho de fixture inválido")
    caminho = PurePosixPath(nome)
    if caminho.is_absolute() or any(parte in ("", ".", "..") for parte in caminho.parts):
        raise ValueError("caminho de fixture fora da raiz")
    if any(parte.startswith(".") for parte in caminho.parts):
        raise ValueError("metadado oculto não permitido na fixture")
    return caminho


def carregar_fixture(raiz):
    entrada = Path(raiz)
    if entrada.is_symlink():
        raise ValueError("fixture deve ser diretório regular")
    raiz = entrada.resolve(strict=True)
    if not raiz.is_dir():
        raise ValueError("fixture deve ser diretório regular")
    documento = ler_json(raiz / "fixture.json")
    if (not isinstance(documento, dict) or documento.get("versao_esquema") != 1
            or type(documento.get("versao_esquema")) is not int
            or not isinstance(documento.get("tarefa"), str) or not documento["tarefa"].strip()):
        raise ValueError("fixture inválida: versão e tarefa são obrigatórias")
    nomes, editaveis = documento.get("arquivos"), documento.get("editaveis")
    if not isinstance(nomes, list) or not nomes or len(nomes) > MAX_ARQUIVOS:
        raise ValueError("limite ou formato de arquivos da fixture inválido")
    if not isinstance(editaveis, list) or not editaveis:
        raise ValueError("lista de arquivos editáveis inválida")
    relativos = [caminho_relativo(nome) for nome in nomes]
    if len(set(relativos)) != len(relativos):
        raise ValueError("arquivo duplicado na fixture")
    relativos_editaveis = [caminho_relativo(nome) for nome in editaveis]
    if not set(relativos_editaveis) <= set(relativos) or len(set(relativos_editaveis)) != len(relativos_editaveis):
        raise ValueError("allowlist de edição deve ser subconjunto único dos arquivos")
    arquivos, total = {}, 0
    for relativo in relativos:
        caminho = raiz.joinpath(*relativo.parts)
        componentes = [raiz.joinpath(*relativo.parts[:indice])
                       for indice in range(1, len(relativo.parts) + 1)]
        if (any(parte.is_symlink() for parte in componentes) or not caminho.is_file()
                or not caminho.resolve(strict=True).is_relative_to(raiz)):
            raise ValueError("fixture contém link ou arquivo não regular")
        conteudo = caminho.read_bytes()
        if len(conteudo) > MAX_BYTES_ARQUIVO:
            raise ValueError("limite de tamanho por arquivo excedido")
        total += len(conteudo)
        if total > MAX_BYTES_TOTAL:
            raise ValueError("limite de tamanho total da fixture excedido")
        arquivos[relativo.as_posix()] = conteudo.decode("utf-8")
    return documento["tarefa"], arquivos, {p.as_posix() for p in relativos_editaveis}


def carregar_aceite(caminho):
    documento = ler_json(caminho)
    if (not isinstance(documento, dict) or set(documento) != {"versao_esquema", "casos"}
            or type(documento.get("versao_esquema")) is not int
            or documento["versao_esquema"] != 1 or not isinstance(documento.get("casos"), list)
            or not documento["casos"]):
        raise ValueError("aceite externo inválido")
    for caso in documento["casos"]:
        if not isinstance(caso, dict) or set(caso) != {"entrada", "esperado"}:
            raise ValueError("caso de aceite deve conter entrada e esperado")
    return documento["casos"]


def executar_cliente(cliente, tarefa, arquivos, editaveis):
    caminho_cliente = Path(cliente).resolve(strict=True)
    if caminho_cliente.is_symlink() or not caminho_cliente.is_file():
        raise ValueError("cliente deve ser executável regular")
    pedido = json.dumps({"tarefa": tarefa, "arquivos": arquivos}, ensure_ascii=False)
    env = {"PATH": os.environ.get("PATH", "")}
    proc = subprocess.run([str(caminho_cliente)], input=pedido, text=True, capture_output=True,
                          timeout=TIMEOUT_CLIENTE, env=env, cwd=Path("/"))
    if proc.returncode != 0 or len(proc.stdout.encode("utf-8")) > LIMITE_SAIDA:
        raise ValueError("cliente falhou ou excedeu limite de saída")
    resposta = json.loads(proc.stdout, object_pairs_hook=json_unico)
    if not isinstance(resposta, dict) or set(resposta) != {"arquivos"} or not isinstance(resposta["arquivos"], dict):
        raise ValueError("resposta do cliente deve propor substituições estruturadas")
    if not resposta["arquivos"] or not set(resposta["arquivos"]) <= editaveis:
        raise ValueError("resposta tenta editar arquivo fora da allowlist")
    for nome, conteudo in resposta["arquivos"].items():
        if not isinstance(conteudo, str) or len(conteudo.encode("utf-8")) > MAX_BYTES_ARQUIVO:
            raise ValueError("substituição inválida ou acima do limite")
    return resposta["arquivos"]


def chamar_docker(docker, args, entrada=None):
    proc = subprocess.run([str(docker), *args], input=(json.dumps(entrada) if entrada is not None else ""),
                          text=True, capture_output=True, timeout=TIMEOUT_DOCKER,
                          env={"PATH": os.environ.get("PATH", "")})
    if proc.returncode:
        raise ValueError("Docker local falhou")
    if len(proc.stdout.encode("utf-8")) > LIMITE_SAIDA:
        raise ValueError("saída do Docker excede limite")
    return proc.stdout


def rodar_caso(docker, imagem, copia, entrada):
    mount = f"type=bind,source={copia},target=/workspace,readonly"
    args = ["run", "--rm", "--pull=never", "--network=none", "--read-only",
            "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pids-limit=64",
            "--memory=256m", "--cpus=1", "--user=65532:65532", "--workdir=/workspace",
            "--mount", mount, imagem]
    bruto = chamar_docker(docker, args, entrada)
    return json.loads(bruto, object_pairs_hook=json_unico)


def cli(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", required=True, type=Path)
    parser.add_argument("--aceite", required=True, type=Path, help="aceite declarativo externo")
    parser.add_argument("--cliente", required=True, help="executável do cliente")
    parser.add_argument("--docker", default="docker", help="executável Docker local")
    parser.add_argument("--imagem", required=True, help="ID sha256 de imagem já local")
    parser.add_argument("--rodadas", type=int, default=2)
    parser.add_argument("--max-chamadas", type=int, required=True)
    parser.add_argument("--executar", action="store_true", help="confirma execução local")
    args = parser.parse_args(argv)
    try:
        if not args.executar:
            raise ValueError("informe --executar para iniciar")
        if not isinstance(args.imagem, str) or not __import__("re").fullmatch(r"sha256:[0-9a-f]{64}", args.imagem):
            raise ValueError("imagem deve ser fixada por digest sha256")
        if args.rodadas < 2 or args.max_chamadas < args.rodadas:
            raise ValueError("max-chamadas explícito deve cobrir ao menos duas rodadas")
        tarefa, arquivos, editaveis = carregar_fixture(args.fixture)
        casos = carregar_aceite(args.aceite)
        if args.max_chamadas < args.rodadas:
            raise ValueError("max-chamadas insuficiente para casos e rodadas")
        alteracoes_por_rodada = [executar_cliente(args.cliente, tarefa, arquivos, editaveis)
                                 for _ in range(args.rodadas)]
        chamar_docker(args.docker, ["image", "inspect", args.imagem])
        raiz_fixture = args.fixture.resolve(strict=True)
        raiz_workspace = Path(os.environ.get("TMPDIR", tempfile.gettempdir())).resolve()
        if not raiz_workspace.is_dir():
            raise ValueError("diretório temporário inválido")
        aprovadas = 0
        for alteracoes in alteracoes_por_rodada:
            with tempfile.TemporaryDirectory(prefix="eval-codigo-", dir=raiz_workspace) as temporario:
                copia = Path(temporario)
                for nome, conteudo in arquivos.items():
                    destino = copia.joinpath(*PurePosixPath(nome).parts)
                    destino.parent.mkdir(parents=True, exist_ok=True)
                    destino.write_text(alteracoes.get(nome, conteudo), encoding="utf-8")
                passou = True
                for caso in casos:
                    saida = rodar_caso(args.docker, args.imagem, copia, caso["entrada"])
                    if saida != caso["esperado"]:
                        passou = False
                aprovadas += int(passou)
        resultado = "aprovado" if aprovadas else "reprovado"
        print(json.dumps({"resultado": resultado, "rodadas": args.rodadas,
                          "rodadas_aprovadas": aprovadas}, ensure_ascii=False))
        return 0 if resultado == "aprovado" else 1
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError, RecursionError,
            subprocess.SubprocessError):
        print(json.dumps({"resultado": "incompleto"}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    sys.exit(cli())
