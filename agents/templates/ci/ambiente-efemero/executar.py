#!/usr/bin/env python3
"""Verifica migração, aplicação e E2E em uma imagem local descartável."""
import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid


SOCKET = "unix:///var/run/docker.sock"
ROTULO = "org.puck.estabilidade.execucao"
INSPECAO = ('[{{json .Id}},{{json (index .Config.Labels "org.opencontainers.image.revision")}},'
            '{{json (index .Config "Volumes")}}]')
ETAPAS = ("imagem", "subida", "migracao", "aplicacao", "saude", "e2e", "limpeza")
SINAIS = (signal.SIGINT, signal.SIGTERM)
IMAGEM = re.compile(r"sha256:[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


class Interrompido(Exception):
    """Encerrar as etapas e executar a limpeza."""


def interromper(_sinal, _quadro):
    raise Interrompido


class Docker:
    def __init__(self, binario, pasta, prazo):
        self.prefixo = [binario, "--host", SOCKET, "--config", pasta]
        self.ambiente = {"PATH": os.defpath}
        self.prazo = prazo
        self.nome = f"puck-estab-{uuid.uuid4().hex}"

    def rodar(self, *comando, capturar=False, prazo=None):
        return subprocess.run(
            [*self.prefixo, *comando], env=self.ambiente, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE if capturar else subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=self.prazo if prazo is None else prazo,
            text=True, encoding="utf-8", errors="replace", check=False,
        )

    def imagem_valida(self, imagem, commit):
        execucao = self.rodar("image", "inspect", "--format", INSPECAO, imagem, capturar=True)
        if execucao.returncode:
            return False
        try:
            dados = json.loads(execucao.stdout)
        except (ValueError, RecursionError):
            return False
        return dados in ([imagem, commit, None], [imagem, commit, {}])

    def subir(self, imagem):
        return self.rodar(
            "run", "-d", f"--name={self.nome}", f"--label={ROTULO}={self.nome}",
            "--pull=never", "--network=none", "--user=65532:65532", "--read-only",
            "--cap-drop=ALL", "--security-opt=no-new-privileges", "--no-healthcheck",
            "--pids-limit=128", "--cpus=1", "--memory=512m", "--memory-swap=512m",
            "--log-driver=none",
            "--tmpfs=/tmp:rw,nosuid,nodev,noexec,size=32m,mode=1777",
            "--tmpfs=/dados:rw,nosuid,nodev,noexec,size=128m,uid=65532,gid=65532,mode=0700",
            "--entrypoint=/bin/sleep", imagem, "infinity",
        ).returncode == 0

    def executar(self, fase, *, destacado=False, prazo=None):
        modo = ["-d"] if destacado else []
        return self.rodar("exec", *modo, self.nome, f"/puck-estabilidade/{fase}", prazo=prazo).returncode == 0

    def saudavel(self):
        limite = time.monotonic() + self.prazo
        while (restante := limite - time.monotonic()) > 0:
            if self.executar("saude", prazo=restante):
                return True
            time.sleep(max(0, min(0.25, limite - time.monotonic())))
        raise subprocess.TimeoutExpired("saude", self.prazo)

    def listar_conteineres(self):
        return self.rodar("ps", "-aq", "--no-trunc", "--filter", f"label={ROTULO}={self.nome}", capturar=True)

    def limpar(self, subida_incerta):
        busca = self.listar_conteineres()
        if busca.returncode:
            return False
        ids = busca.stdout.split()
        if not ids:
            return not subida_incerta
        if len(ids) != 1 or not re.fullmatch(r"[0-9a-f]{64}", ids[0]):
            return False
        if self.rodar("rm", "-f", ids[0]).returncode:
            return False
        confirmacao = self.listar_conteineres()
        return confirmacao.returncode == 0 and not confirmacao.stdout.split()


def tentar(acao):
    try:
        return "ok" if acao() else "falhou"
    except subprocess.TimeoutExpired:
        return "tempo_esgotado"
    except Interrompido:
        return "interrompida"
    except OSError:
        return "erro_infraestrutura"


def validar(docker, imagem, commit, etapas):
    etapas["imagem"] = tentar(lambda: docker.imagem_valida(imagem, commit))
    if etapas["imagem"] != "ok":
        return 2

    acoes = {
        "subida": lambda: docker.subir(imagem),
        "migracao": lambda: docker.executar("migrar"),
        "aplicacao": lambda: docker.executar("servir", destacado=True),
        "saude": docker.saudavel,
        "e2e": lambda: docker.executar("e2e"),
    }
    codigo = 0
    try:
        for etapa, acao in acoes.items():
            estado = etapas[etapa] = tentar(acao)
            if estado != "ok":
                codigo = 1 if estado == "falhou" and etapa != "subida" else 2
                break
    except Interrompido:
        codigo = 2
    finally:
        sinal_limpeza = False

        def marcar_sinal(_sinal, _quadro):
            nonlocal sinal_limpeza
            sinal_limpeza = True

        for sinal in SINAIS:
            signal.signal(sinal, marcar_sinal)
        subida_incerta = etapas["subida"] in ("tempo_esgotado", "interrompida", "nao_executada")
        etapas["limpeza"] = tentar(lambda: docker.limpar(subida_incerta))
        if etapas["limpeza"] != "ok":
            print(f"Limpeza não confirmada para a execução {docker.nome}.", file=sys.stderr)
    return 2 if sinal_limpeza or etapas["limpeza"] != "ok" else codigo


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--imagem", required=True, help="ID local sha256 completo da imagem")
    parser.add_argument("--commit", required=True, help="SHA completo esperado na revisão OCI")
    parser.add_argument("--prazo", type=int, default=60, help="segundos por etapa, de 1 a 300")
    args = parser.parse_args(argv)
    imagem = args.imagem if IMAGEM.fullmatch(args.imagem) else None
    commit = args.commit if COMMIT.fullmatch(args.commit) else None
    etapas = dict.fromkeys(ETAPAS, "nao_executada")
    codigo = 2
    binario = shutil.which("docker")
    if imagem and commit and 1 <= args.prazo <= 300 and binario:
        anteriores = {sinal: signal.signal(sinal, interromper) for sinal in SINAIS}
        try:
            with tempfile.TemporaryDirectory(prefix="puck-docker-") as pasta:
                codigo = validar(Docker(os.path.abspath(binario), pasta, args.prazo), imagem, commit, etapas)
        except (Interrompido, OSError):
            codigo = 2
        finally:
            for sinal, anterior in anteriores.items():
                signal.signal(sinal, anterior)
    else:
        print("Confira o ID local da imagem, o SHA, o prazo e a instalação do Docker.", file=sys.stderr)
    print(json.dumps({"versao_esquema": 1, "commit": commit, "imagem": imagem, "etapas": etapas}, sort_keys=True))
    return codigo


if __name__ == "__main__":
    sys.exit(main())
