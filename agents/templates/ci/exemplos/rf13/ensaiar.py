#!/usr/bin/env python3
"""Roda o ensaio RF13 e a carga opcional RP08 com um consumidor SQLite local."""
import argparse
from contextlib import contextmanager
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid


EXEMPLO = Path(__file__).resolve().parent
AGENTS = EXEMPLO.parents[3]
METAS = {"rpo_ms": 5000, "rto_ms": 30000}
DURACAO_CARGA = 1800
IMAGEM = re.compile(r"sha256:[0-9a-f]{64}")
AMBIENTE_GIT = {"PATH": os.defpath, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}


def rodar(*comando, dados=None, pasta=None, prazo=60, ambiente=None):
    return subprocess.run(
        comando, cwd=pasta, env=ambiente, input=dados, stdout=subprocess.PIPE,
        check=True, timeout=prazo,
    ).stdout


def hash_relatorio(relatorio):
    serializado = json.dumps(relatorio, sort_keys=True, separators=(",", ":"))
    return sha256(serializado.encode()).hexdigest()


def ferramenta(scripts, nome, *argumentos, entrada=None):
    dados = json.dumps(entrada).encode() if entrada is not None else b""
    saida = rodar(sys.executable, "-IB", scripts / f"{nome}.py", *argumentos, dados=dados, prazo=240)
    relatorio = json.loads(saida)
    return relatorio, hash_relatorio(relatorio)


def preparar_consumidor(repo, base, *, com_carga=False):
    fonte = repo / "aplicacao"
    fonte.mkdir(parents=True)
    shutil.copyfile(EXEMPLO / "app.py", fonte / "app.py")
    for fase in ("migrar", "servir", "saude", "e2e"):
        script = fonte / fase
        script.write_text(f"#!/bin/sh\nexec /usr/local/bin/python -IB /puck-estabilidade/app.py {fase}\n")
        script.chmod(0o755)
    (fonte / "Dockerfile").write_text(f"FROM {base}\nCOPY . /puck-estabilidade/\n")
    rodar("git", "init", "-q", "--template=", pasta=repo, ambiente=AMBIENTE_GIT)
    rodar(sys.executable, "-IB", AGENTS / "scripts/aplicar-template-projeto.py", repo,
          "--versao", "v1.10.0", "--com-estabilidade", pasta=repo)
    if com_carga:
        shutil.copyfile(repo / "scripts/ci/carga.py", fonte / "carga.py")
    return fonte


def commitar(repo, fonte, versao):
    (fonte / "versao").write_text(str(versao))
    rodar("git", "add", "aplicacao", pasta=repo, ambiente=AMBIENTE_GIT)
    rodar("git", "-c", "user.name=Fixture RF13", "-c", "user.email=fixture@example.invalid",
          "commit", "-qm", f"Revisão {versao} do ensaio {uuid.uuid4().hex}", pasta=repo, ambiente=AMBIENTE_GIT)
    return rodar("git", "rev-parse", "HEAD", pasta=repo, ambiente=AMBIENTE_GIT).decode().strip()


@contextmanager
def construir(executor, binario, config, fonte, commit):
    docker = executor.Docker(binario, config, 30)
    revision = f"org.opencontainers.image.revision={commit}"
    imagem = rodar(*docker.prefixo, "build", "--network=none", "--pull=false", "--quiet",
                   "--label", revision, fonte, prazo=180, ambiente=docker.ambiente).decode().strip()
    if not IMAGEM.fullmatch(imagem):
        raise RuntimeError("O Docker não retornou um ID de imagem local válido.")
    try:
        if not docker.imagem_valida(imagem, commit):
            raise RuntimeError("Imagem local sem a identidade OCI esperada.")
        yield {"commit": commit, "imagem": imagem}
    finally:
        if docker.rodar("image", "rm", imagem).returncode:
            raise RuntimeError(f"Remoção da imagem do ensaio não confirmada: {imagem}")


@contextmanager
def iniciar(executor, binario, config, identidade):
    docker = executor.Docker(binario, config, 30)
    subida_confirmada = False
    try:
        subida_confirmada = docker.subir(identidade["imagem"])
        if not subida_confirmada:
            raise RuntimeError("Falha ao subir a aplicação consumidora.")
        yield docker
    finally:
        if not docker.limpar(subida_incerta=not subida_confirmada):
            raise RuntimeError(f"Limpeza não confirmada para a execução {docker.nome}.")


def subir_aplicacao(docker):
    if not (docker.executar("migrar") and docker.executar("servir", destacado=True) and docker.saudavel()):
        raise RuntimeError("Migração, subida ou saúde da aplicação reprovada.")


def executar_app(docker, acao):
    saida = rodar(*docker.prefixo, "exec", docker.nome, "/usr/local/bin/python", "-IB",
                  "/puck-estabilidade/app.py", acao, ambiente=docker.ambiente)
    return json.loads(saida)


def observar_recuperacao(executor, binario, config, candidato):
    with iniciar(executor, binario, config, candidato) as docker:
        subir_aplicacao(docker)
        recuperavel, ultima, perda, pronto, checksum_esperado, checksum_observado = executar_app(docker, "restaurar")
        banco = rodar(*docker.prefixo, "exec", docker.nome, "/bin/cat", "/dados/app.sqlite",
                      ambiente=docker.ambiente)
    return banco, {
        "versao_esquema": 1,
        **candidato,
        "ultima_confirmada": {"sequencia": 2, "instante_ms": ultima},
        "ponto_recuperado": {"sequencia": 1, "instante_ms": recuperavel, "sha256": checksum_esperado},
        "perda_ms": perda,
        "pronto_ms": pronto,
        "sha256_restaurado": checksum_observado,
        "metas": METAS,
    }


def observar_troca(executor, binario, config, candidato, anterior, banco):
    with iniciar(executor, binario, config, anterior) as docker:
        rodar(*docker.prefixo, "exec", "-i", docker.nome, "/bin/sh", "-c", "cat > /dados/app.sqlite",
              dados=banco, ambiente=docker.ambiente)
        subir_aplicacao(docker)
        saida = rodar(*docker.prefixo, "container", "inspect", "--format",
                      '[{{json .Image}},{{json (index .Config.Labels "org.opencontainers.image.revision")}}]',
                      docker.nome, ambiente=docker.ambiente)
        imagem, commit = json.loads(saida)
        observacoes = executar_app(docker, "rollback")
    return {
        "versao_esquema": 1, "candidato": candidato, "anterior": anterior,
        "observado": {"commit": commit, "imagem": imagem},
        "estrategia_dados": "manter", **observacoes,
    }


def ensaiar(scripts, executor, binario, config, anterior, candidato):
    ambiente, hash_ambiente = ferramenta(scripts, "ambiente-efemero", "--commit", candidato["commit"],
                                        "--imagem", candidato["imagem"], "--prazo", "30")
    banco, recuperacao = observar_recuperacao(executor, binario, config, candidato)
    restauracao, hash_restauracao = ferramenta(scripts, "medir-restauracao", entrada=recuperacao)
    troca = observar_troca(executor, binario, config, candidato, anterior, banco)
    rollback, hash_rollback = ferramenta(scripts, "conferir-rollback", entrada=troca)
    pacote = {"ambiente": ambiente, "restauracao": restauracao, "rollback": rollback,
              "codigos": {"ambiente": 0, "restauracao": 0, "rollback": 0}}
    resumo, hash_resumo = ferramenta(
        scripts, "conferir-evidencias", "--commit", candidato["commit"], "--imagem", candidato["imagem"],
        "--rpo-ms", str(METAS["rpo_ms"]), "--rto-ms", str(METAS["rto_ms"]), entrada=pacote,
    )
    return {"pacote": pacote, "resumo": resumo, "sha256": {
        "ambiente": hash_ambiente, "restauracao": hash_restauracao, "rollback": hash_rollback, "resumo": hash_resumo,
    }}


def ensaiar_carga(executor, binario, config, candidato, duracao):
    with iniciar(executor, binario, config, candidato) as docker:
        subir_aplicacao(docker)
        if not docker.executar("e2e"):
            raise RuntimeError("Falha ao semear e conferir o dado sintético da carga.")
        medicao = docker.rodar(
            "exec", docker.nome, "/usr/local/bin/python", "-IB", "/puck-estabilidade/carga.py",
            "--porta", "8080", "--caminho", "/registros", "--duracao", str(duracao), "--taxa", "5",
            "--p95-ms", "40", "--p99-ms", "80", "--erros-pct", "1", capturar=True, prazo=duracao + 30,
        )
        resultados = {0: "aprovado", 1: "reprovado"}
        if medicao.returncode not in resultados:
            raise RuntimeError(f"O medidor RP08 encerrou sem evidência (saída {medicao.returncode}).")
        relatorio = json.loads(medicao.stdout)
        if relatorio["resultado"] != resultados[medicao.returncode]:
            raise RuntimeError("Resultado do relatório RP08 diverge do código de saída.")
    return {"candidato": candidato, "codigo": medicao.returncode, "limpeza": "ok", "relatorio": relatorio}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--base", required=True, help="Imagem local python@sha256:<digest>")
    parser.add_argument("--carga", metavar="SEGUNDOS", nargs="?", type=int, const=DURACAO_CARGA,
                        help="Executa RP08 com 1800 s por padrão. Use de 1 a 1800 s para um ensaio curto.")
    args = parser.parse_args()
    if args.carga is not None and not 1 <= args.carga <= DURACAO_CARGA:
        parser.error("A duração da carga deve estar entre 1 e 1800 segundos.")
    binario = shutil.which("docker")
    if not binario or not args.base.startswith("python@") or not IMAGEM.fullmatch(args.base.removeprefix("python@")):
        parser.error("Informe uma imagem oficial Python por digest e instale Docker.")
    with tempfile.TemporaryDirectory(prefix="puck-rf13-") as pasta:
        raiz = Path(pasta)
        config = raiz / "docker"
        config.mkdir()
        repo = raiz / "consumidor"
        fonte = preparar_consumidor(repo, args.base, com_carga=args.carga is not None)
        scripts = repo / "scripts/ci"
        spec = importlib.util.spec_from_file_location("ambiente_efemero", scripts / "ambiente-efemero.py")
        executor = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(executor)
        docker = executor.Docker(os.path.abspath(binario), config, 30)
        if docker.rodar("image", "inspect", args.base).returncode:
            parser.error("Carregue a imagem base no Docker local antes do ensaio.")
        anterior = commitar(repo, fonte, 1)
        with construir(executor, docker.prefixo[0], config, fonte, anterior) as imagem_anterior:
            candidato = commitar(repo, fonte, 2)
            with construir(executor, docker.prefixo[0], config, fonte, candidato) as imagem_candidata:
                resultado = ensaiar(scripts, executor, docker.prefixo[0], config, imagem_anterior, imagem_candidata)
                if args.carga is not None:
                    carga = ensaiar_carga(executor, docker.prefixo[0], config, imagem_candidata, args.carga)
                    resultado["carga"] = carga
                    resultado["sha256"]["carga"] = hash_relatorio(carga)
    print(json.dumps(resultado, ensure_ascii=False, indent=2, sort_keys=True))
    return resultado.get("carga", {}).get("codigo", 0)


if __name__ == "__main__":
    sys.exit(main())
