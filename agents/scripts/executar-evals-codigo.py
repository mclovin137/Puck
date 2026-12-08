#!/usr/bin/env python3
"""Executa avaliações de código em fixtures descartáveis via Docker local."""
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import selectors
import subprocess
import sys
import tempfile
import time
import uuid


MAX_ARQUIVOS = 32
MAX_BYTES_ARQUIVO = 1024 * 1024
MAX_BYTES_TOTAL = 4 * 1024 * 1024
MAX_JSON = 8 * 1024 * 1024
TIMEOUT_CLIENTE = 120
TIMEOUT_DOCKER = 30
LIMITE_SAIDA = 1024 * 1024
SEM_ENTRADA = object()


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
    with caminho.open("rb") as arquivo:
        bruto = arquivo.read(MAX_JSON + 1)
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
        with caminho.open("rb") as arquivo:
            conteudo = arquivo.read(MAX_BYTES_ARQUIVO + 1)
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


def conferir_aceite_externo(caminho, raiz_fixture, arquivos):
    caminho = Path(caminho)
    raiz_fixture = Path(raiz_fixture).resolve(strict=True)
    if caminho.is_symlink():
        raise ValueError("aceite não pode ser link simbólico")
    aceite = caminho.resolve(strict=True)
    if aceite.is_relative_to(raiz_fixture):
        raise ValueError("aceite deve ficar fora da fixture")
    candidatos = [raiz_fixture / "fixture.json"] + [
        raiz_fixture.joinpath(*PurePosixPath(nome).parts) for nome in arquivos
    ]
    if any(os.path.samefile(aceite, candidato) for candidato in candidatos):
        raise ValueError("aceite compartilha arquivo declarado da fixture")


def validar_diretorio_temporario():
    entrada = Path(os.environ.get("TMPDIR", tempfile.gettempdir()))
    raiz = entrada.resolve(strict=True)
    if any(caractere in os.fspath(raiz) for caractere in ',"\r\n'):
        raise ValueError("diretório temporário incompatível com a sintaxe CSV do Docker")
    if not raiz.is_dir() or not os.access(raiz, os.W_OK | os.X_OK):
        raise ValueError("diretório temporário deve existir e ser gravável")
    return raiz


def json_igual(esperado, recebido):
    numero_esperado = isinstance(esperado, (int, float)) and not isinstance(esperado, bool)
    numero_recebido = isinstance(recebido, (int, float)) and not isinstance(recebido, bool)
    if numero_esperado or numero_recebido:
        return numero_esperado and numero_recebido and esperado == recebido
    if type(esperado) is not type(recebido):
        return False
    if isinstance(esperado, dict):
        return (esperado.keys() == recebido.keys()
                and all(json_igual(esperado[chave], recebido[chave]) for chave in esperado))
    if isinstance(esperado, list):
        return (len(esperado) == len(recebido)
                and all(json_igual(e, r) for e, r in zip(esperado, recebido)))
    return esperado == recebido


def executar_limitado(comando, entrada, timeout, env, cwd):
    """Executa processo sem acumular stdout/stderr acima do limite em memória."""
    processo = subprocess.Popen(comando, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, env=env, cwd=cwd)
    seletor = selectors.DefaultSelector()
    saidas = {processo.stdout: bytearray(), processo.stderr: bytearray()}
    enviados = memoryview(entrada)
    prazo = time.monotonic() + timeout
    try:
        for fluxo in (processo.stdout, processo.stderr):
            os.set_blocking(fluxo.fileno(), False)
            seletor.register(fluxo, selectors.EVENT_READ)
        if enviados:
            os.set_blocking(processo.stdin.fileno(), False)
            seletor.register(processo.stdin, selectors.EVENT_WRITE)
        else:
            processo.stdin.close()

        while seletor.get_map() or processo.poll() is None:
            restante = prazo - time.monotonic()
            if restante <= 0:
                raise subprocess.TimeoutExpired(comando, timeout)
            eventos = seletor.select(min(restante, 0.1))
            if not eventos and not seletor.get_map() and processo.poll() is None:
                continue
            for chave, mascara in eventos:
                fluxo = chave.fileobj
                if fluxo is processo.stdin:
                    try:
                        tamanho = os.write(fluxo.fileno(), enviados[:65536])
                    except BrokenPipeError:
                        tamanho = len(enviados)
                    enviados = enviados[tamanho:]
                    if not enviados:
                        seletor.unregister(fluxo)
                        fluxo.close()
                    continue
                trecho = os.read(fluxo.fileno(), min(65536, LIMITE_SAIDA + 1 - len(saidas[fluxo])))
                if not trecho:
                    seletor.unregister(fluxo)
                    fluxo.close()
                    continue
                saidas[fluxo].extend(trecho)
                if len(saidas[fluxo]) > LIMITE_SAIDA:
                    raise ValueError("stdout/stderr excede limite de 1 MiB")
        codigo = processo.wait(timeout=max(0, prazo - time.monotonic()))
        return subprocess.CompletedProcess(comando, codigo,
                                            bytes(saidas[processo.stdout]),
                                            bytes(saidas[processo.stderr]))
    except BaseException:
        if processo.poll() is None:
            processo.kill()
        processo.wait()
        raise
    finally:
        seletor.close()
        for fluxo in (processo.stdin, processo.stdout, processo.stderr):
            if not fluxo.closed:
                fluxo.close()


def executar_cliente(cliente, tarefa, arquivos, editaveis):
    caminho_cliente = Path(cliente).resolve(strict=True)
    if caminho_cliente.is_symlink() or not caminho_cliente.is_file():
        raise ValueError("cliente deve ser executável regular")
    pedido = json.dumps({"tarefa": tarefa, "arquivos": arquivos}, ensure_ascii=False)
    env = {"PATH": os.environ.get("PATH", "")}
    proc = executar_limitado([str(caminho_cliente)], pedido.encode("utf-8"), TIMEOUT_CLIENTE,
                             env, Path("/"))
    if proc.returncode != 0:
        raise ValueError("cliente falhou")
    resposta = json.loads(proc.stdout.decode("utf-8"), object_pairs_hook=json_unico)
    if not isinstance(resposta, dict) or set(resposta) != {"arquivos"} or not isinstance(resposta["arquivos"], dict):
        raise ValueError("resposta do cliente deve propor substituições estruturadas")
    if not resposta["arquivos"] or not set(resposta["arquivos"]) <= editaveis:
        raise ValueError("resposta tenta editar arquivo fora da allowlist")
    for nome, conteudo in resposta["arquivos"].items():
        if not isinstance(conteudo, str) or len(conteudo.encode("utf-8")) > MAX_BYTES_ARQUIVO:
            raise ValueError("substituição inválida ou acima do limite")
    return resposta["arquivos"]


def chamar_docker(docker, args, entrada=SEM_ENTRADA):
    dados = b"" if entrada is SEM_ENTRADA else json.dumps(entrada).encode("utf-8")
    proc = executar_limitado([str(docker), *args], dados, TIMEOUT_DOCKER,
                             {"PATH": os.environ.get("PATH", "")}, Path("/"))
    if proc.returncode:
        raise ValueError("Docker local falhou")
    return proc.stdout.decode("utf-8")


def rodar_caso(docker, imagem, copia, entrada):
    mount = f"type=bind,source={copia},target=/workspace,readonly"
    nome = "puck-eval-" + uuid.uuid4().hex
    args = ["run", "--interactive", "--name", nome, "--pull=never", "--network=none", "--read-only",
            "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pids-limit=64",
            "--memory=256m", "--cpus=1", "--user=65532:65532", "--workdir=/workspace",
            "--mount", mount, imagem]
    try:
        bruto = chamar_docker(docker, args, entrada)
    finally:
        chamar_docker(docker, ["rm", "--force", "--volumes", nome])
    return json.loads(bruto, object_pairs_hook=json_unico)


def conferir_imagem(docker, imagem):
    bruto = chamar_docker(docker, ["image", "inspect", imagem])
    inspecao = json.loads(bruto, object_pairs_hook=json_unico)
    if (not isinstance(inspecao, list) or len(inspecao) != 1
            or not isinstance(inspecao[0], dict)
            or not isinstance(inspecao[0].get("Config"), dict)
            or inspecao[0]["Config"].get("Volumes")):
        raise ValueError("imagem inválida ou declara volumes automáticos")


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
        conferir_aceite_externo(args.aceite, args.fixture, arquivos)
        casos = carregar_aceite(args.aceite)
        raiz_workspace = validar_diretorio_temporario()
        alteracoes_por_rodada = [executar_cliente(args.cliente, tarefa, arquivos, editaveis)
                                 for _ in range(args.rodadas)]
        conferir_imagem(args.docker, args.imagem)
        aprovadas = 0
        for alteracoes in alteracoes_por_rodada:
            with tempfile.TemporaryDirectory(prefix="eval-codigo-", dir=raiz_workspace) as temporario:
                copia = Path(temporario)
                copia.chmod(0o755)
                for nome, conteudo in arquivos.items():
                    destino = copia.joinpath(*PurePosixPath(nome).parts)
                    destino.parent.mkdir(parents=True, exist_ok=True)
                    destino.write_text(alteracoes.get(nome, conteudo), encoding="utf-8")
                    destino.chmod(0o644)
                    pai = destino.parent
                    while pai != copia:
                        pai.chmod(0o755)
                        pai = pai.parent
                passou = True
                for caso in casos:
                    saida = rodar_caso(args.docker, args.imagem, copia, caso["entrada"])
                    if not json_igual(caso["esperado"], saida):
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
