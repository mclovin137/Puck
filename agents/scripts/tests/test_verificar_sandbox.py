"""Contrato de agents/templates/sandbox/verificar-sandbox.py (RNF03, v1.9.0).

Regras D8 e complemento L1–L7 do brief sandbox-orquestrador-v1-9.
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ_PUCK = Path(__file__).resolve().parents[3]
SANDBOX = RAIZ_PUCK / "agents" / "templates" / "sandbox"
SCRIPT = SANDBOX / "verificar-sandbox.py"
FIREWALL_REAL = SANDBOX / "iniciar-firewall.sh"

DIGEST = "a" * 64
FIREWALL_OK = "#!/usr/bin/env bash\nset -euo pipefail\niptables -P OUTPUT DROP\nip6tables -P OUTPUT DROP\n"
DOCKERFILE_OK = (
    f"FROM debian:bookworm-slim@sha256:{DIGEST}\n"
    "ARG CLAUDE_CODE_VERSION\n"
    "RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates \\\n"
    "    && rm -rf /var/lib/apt/lists/*\n"
    "COPY iniciar-firewall.sh /usr/local/bin/iniciar-firewall.sh\n"
    "USER dev\n"
)
ALLOWLIST_OK = "# comentário\napi.github.com\n\nregistry.npmjs.org   # npm, comentário no fim da linha\n"
CONFIG_OK = {
    "name": "puck-sandbox",
    "build": {
        "dockerfile": "Dockerfile",
        "context": ".",
        "args": {"CLAUDE_CODE_VERSION": "1.2.3", "CODEX_VERSION": "0.45.0"},
    },
    "runArgs": ["--cap-add=NET_ADMIN", "--cap-add=NET_RAW"],
    "remoteUser": "dev",
    "containerUser": "dev",
    "mounts": [
        "source=puck-sandbox-claude-${devcontainerId},target=/home/dev/.claude,type=volume",
        "source=puck-sandbox-codex-${devcontainerId},target=/home/dev/.codex,type=volume",
    ],
    "containerEnv": {"PUCK_SANDBOX": "1"},
    "postStartCommand": "sudo /usr/local/bin/iniciar-firewall.sh",
}


class VerificarSandboxTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp.name)
        self.pasta = self.raiz / ".devcontainer"
        self.pasta.mkdir()
        self.config(CONFIG_OK)
        self.escrever("Dockerfile", DOCKERFILE_OK)
        self.escrever("iniciar-firewall.sh", FIREWALL_OK)
        self.escrever("dominios-permitidos.txt", ALLOWLIST_OK)

    def tearDown(self):
        self._tmp.cleanup()

    def escrever(self, nome, texto):
        (self.pasta / nome).write_text(texto, encoding="utf-8")

    def config(self, dados):
        self.escrever("devcontainer.json", json.dumps(dados, indent=2))

    def alterar(self, **campos):
        dados = copy.deepcopy(CONFIG_OK)
        for chave, valor in campos.items():
            if valor is None:
                dados.pop(chave, None)
            else:
                dados[chave] = valor
        self.config(dados)

    def rodar(self, *args, cwd=None):
        # Sem o script, o python sai 2 e os casos de exit 2 passariam por engano.
        self.assertTrue(SCRIPT.is_file(), f"script ausente: {SCRIPT}")
        argv = [sys.executable, "-I", "-B", str(SCRIPT), *args]
        return subprocess.run(argv, capture_output=True, text=True, timeout=60, cwd=cwd)

    def rodar_pasta(self, *args):
        return self.rodar(str(self.pasta), *args)

    def assertPassa(self):
        r = self.rodar_pasta()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def assertReprova(self, arquivo):
        r = self.rodar_pasta()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(f"{arquivo}: ", r.stdout)

    def assertErro(self, *args):
        r = self.rodar_pasta(*args)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        return r

    # Base, pasta e opções

    def test_pasta_valida_passa(self):
        self.assertPassa()

    def test_pasta_padrao_e_devcontainer(self):
        r = self.rodar(cwd=self.raiz)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_pasta_ausente_sem_se_existir_sai_2(self):
        r = self.rodar(str(self.raiz / "nao-existe"))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)

    def test_pasta_ausente_com_se_existir_sai_0(self):
        r = self.rodar(str(self.raiz / "nao-existe"), "--se-existir")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_opcao_desconhecida_sai_2(self):
        self.assertErro("--opcao-que-nao-existe")

    # Erros de leitura e JSON (exit 2)

    def test_json_com_comentario_sai_2(self):
        self.escrever("devcontainer.json", '{\n  // comentário\n' + json.dumps(CONFIG_OK)[1:])
        self.assertErro()

    def test_json_invalido_sai_2(self):
        self.escrever("devcontainer.json", "{ nao é json")
        self.assertErro()

    def test_link_simbolico_sai_2(self):
        for nome in ("devcontainer.json", "Dockerfile", "iniciar-firewall.sh", "dominios-permitidos.txt"):
            with self.subTest(nome=nome):
                alvo = self.raiz / f"real-{nome}"
                original = self.pasta / nome
                shutil.copy(original, alvo)
                original.unlink()
                try:
                    os.symlink(alvo, original)
                except OSError as exc:
                    self.skipTest(f"link simbólico indisponível: {exc}")
                self.assertErro()
                original.unlink()
                shutil.copy(alvo, original)

    def test_erro_prevalece_sobre_achados_l7(self):
        (self.pasta / "Dockerfile").unlink()  # achado (regra 9)
        self.escrever("devcontainer.json", "{ invalido")  # erro
        self.assertErro()

    def test_link_prevalece_sobre_achados_l7(self):
        self.escrever("iniciar-firewall.sh", "#!/bin/bash\n")  # achado (regra 11)
        alvo = self.raiz / "lista"
        alvo.write_text(ALLOWLIST_OK, encoding="utf-8")
        (self.pasta / "dominios-permitidos.txt").unlink()
        try:
            os.symlink(alvo, self.pasta / "dominios-permitidos.txt")
        except OSError as exc:
            self.skipTest(f"link simbólico indisponível: {exc}")
        self.assertErro()

    # Regra 1: objeto e usuários

    def test_r1_json_nao_objeto_reprova(self):
        self.escrever("devcontainer.json", "[]")
        self.assertReprova("devcontainer.json")

    def test_r1_usuarios(self):
        for campos in ({"remoteUser": None}, {"containerUser": None}, {"remoteUser": "root"},
                       {"containerUser": "root"}, {"containerUser": "0"}, {"remoteUser": "0"}):
            with self.subTest(campos=campos):
                self.alterar(**campos)
                self.assertReprova("devcontainer.json")

    # Regra 2 + L1/L4: runArgs

    def test_r2_run_args_reprovam(self):
        casos = [
            ["--privileged"],
            ["--network=host"], ["--network", "host"], ["--net=host"], ["--net", "HOST"],
            ["--network=container:outro"], ["--network", "container:outro"],
            ["--pid=host"], ["--pid", "host"], ["--ipc=HOST"], ["--ipc", "host"],
            ["--uts=host"], ["--uts", "host"], ["--userns=host"], ["--userns", "host"],
            ["--cgroupns=host"], ["--cgroupns", "host"],
            ["--cap-add=ALL"], ["--cap-add", "all"], ["--cap-add=SYS_ADMIN"], ["--cap-add", "SYS_ADMIN"],
            ["--cap-add=SYS_PTRACE"], ["--cap-add=sys_module"], ["--cap-add=DAC_READ_SEARCH"],
            ["--cap-add=CAP_SYS_ADMIN"], ["--cap-add=CHOWN"],
            ["--cap-add=NET_ADMIN,SYS_PTRACE"], ["--cap-add", "NET_RAW,SYS_ADMIN"],
            ["--security-opt=seccomp=unconfined"], ["--security-opt", "apparmor=unconfined"],
            ["--security-opt=SECCOMP=UNCONFINED"],
            ["-v", "/:/host"], ["--volume=/:/host"], ["--volume", "/:/host"],
            ["--mount=type=bind,source=/,target=/host"], ["--mount", "type=volume,source=x,target=/x"],
            ["--device=/dev/kvm"], ["--device", "/dev/kvm"],
            ["--env-file=.env"], ["--env-file", ".env"],
            ["-e", "A=1"], ["--env=A=1"], ["--env", "A=1"],
        ]
        for extra in casos:
            with self.subTest(extra=extra):
                self.alterar(runArgs=list(CONFIG_OK["runArgs"]) + extra)
                self.assertReprova("devcontainer.json")

    def test_r2_caps_permitidas_aceitas(self):
        for run_args in (["--cap-add", "net_admin", "--cap-add", "NET_RAW"],
                         ["--cap-add=CAP_NET_ADMIN", "--cap-add=cap_net_raw"],
                         ["--cap-add=NET_ADMIN,NET_RAW"], ["--cap-add", "NET_ADMIN,NET_RAW"], []):
            with self.subTest(run_args=run_args):
                self.alterar(runArgs=run_args)
                self.assertPassa()

    # L1: propriedades privileged, capAdd, securityOpt

    def test_l1_propriedades_reprovam(self):
        for campos in ({"privileged": True}, {"capAdd": ["SYS_ADMIN"]}, {"capAdd": ["NET_ADMIN", "CHOWN"]},
                       {"capAdd": ["all"]}, {"securityOpt": ["seccomp=unconfined"]},
                       {"securityOpt": ["apparmor=unconfined"]}, {"securityOpt": ["no-new-privileges:false"]}):
            with self.subTest(campos=campos):
                self.alterar(**campos)
                self.assertReprova("devcontainer.json")

    def test_l1_propriedades_aceitas(self):
        for campos in ({"privileged": False}, {"capAdd": ["NET_ADMIN", "cap_net_raw"]},
                       {"securityOpt": ["no-new-privileges:true"]}):
            with self.subTest(campos=campos):
                self.alterar(**campos)
                self.assertPassa()

    # L2: initializeCommand

    def test_l2_initialize_command_reprova(self):
        for valor in ("echo oi", ["echo", "oi"]):
            with self.subTest(valor=valor):
                self.alterar(initializeCommand=valor)
                self.assertReprova("devcontainer.json")

    def test_l2_comandos_do_conteiner_aceitos(self):
        for chave in ("onCreateCommand", "postCreateCommand", "updateContentCommand", "postAttachCommand"):
            with self.subTest(chave=chave):
                self.alterar(**{chave: "echo oi"})
                self.assertPassa()

    # L3: build, image, dockerComposeFile

    def test_l3_origem_da_imagem_reprova(self):
        build_outro = dict(CONFIG_OK["build"], dockerfile="Outro.Dockerfile")
        contexto_outro = dict(CONFIG_OK["build"], context="..")
        for campos in ({"image": "debian:bookworm"}, {"dockerComposeFile": "compose.yml"},
                       {"build": build_outro}, {"build": contexto_outro}):
            with self.subTest(campos=campos):
                self.alterar(**campos)
                self.assertReprova("devcontainer.json")

    # Regra 3: mounts

    def test_r3_mounts_reprovam(self):
        casos = [
            "source=/home,target=/home/dev/host,type=bind",
            "source=dados,target=/dados",
            {"source": "/home", "target": "/x", "type": "bind"},
            {"source": "dados", "target": "/x"},
            "source=/var/run/docker.sock,target=/var/run/docker.sock,type=volume",
            {"source": "/var/run/docker.sock", "target": "/var/run/docker.sock", "type": "volume"},
        ]
        for item in casos:
            with self.subTest(item=item):
                self.alterar(mounts=list(CONFIG_OK["mounts"]) + [item])
                self.assertReprova("devcontainer.json")

    def test_r3_mount_objeto_volume_aceito(self):
        self.alterar(mounts=[{"source": "puck-x", "target": "/home/dev/.claude", "type": "volume"}])
        self.assertPassa()

    # Regra 4 + L5: workspaceMount

    def test_r4_workspace_mount_valido_aceito(self):
        for valor in ("source=${localWorkspaceFolder},target=/workspaces/proj,type=bind",
                      "type=bind,source=${localWorkspaceFolder},target=/w,consistency=cached"):
            with self.subTest(valor=valor):
                self.alterar(workspaceMount=valor)
                self.assertPassa()

    def test_r4_workspace_mount_reprova(self):
        for valor in ("source=/,target=/workspaces/proj,type=bind",
                      "source=${localWorkspaceFolder}/..,target=/w,type=bind",
                      "source=${localWorkspaceFolder},type=bind",
                      "source=${localWorkspaceFolder},target=/w",
                      "source=${localWorkspaceFolder},target=/w,type=volume",
                      "source=${localWorkspaceFolder},target=/w,type=bind,readonly=false",
                      "source=${localWorkspaceFolder},target=/w,type=bind,source=/"):
            with self.subTest(valor=valor):
                self.alterar(workspaceMount=valor)
                self.assertReprova("devcontainer.json")

    # Regra 5: localEnv

    def test_r5_local_env_reprova(self):
        for chave in ("containerEnv", "remoteEnv"):
            with self.subTest(chave=chave):
                self.alterar(**{chave: {"GH_TOKEN": "${localEnv:GH_TOKEN}"}})
                self.assertReprova("devcontainer.json")

    # Regra 6: postStartCommand

    def test_r6_post_start_command(self):
        for valor in (None, "echo oi", ["echo", "oi"]):
            with self.subTest(valor=valor):
                self.alterar(postStartCommand=valor)
                self.assertReprova("devcontainer.json")
        self.alterar(postStartCommand=["sudo", "/usr/local/bin/iniciar-firewall.sh"])
        self.assertPassa()

    # Regra 7: features

    def test_r7_features(self):
        self.alterar(features={"ghcr.io/devcontainers/features/docker-in-docker:2": {}})
        self.assertReprova("devcontainer.json")
        self.alterar(features={})
        self.assertPassa()

    # Regra 8: versões exatas

    def test_r8_versoes_exatas(self):
        for valor in ("^1.2.3", "~1.2.3", "latest", "1.2", "1.2.3-beta", ""):
            with self.subTest(valor=valor):
                args = dict(CONFIG_OK["build"]["args"], CODEX_VERSION=valor)
                self.alterar(build=dict(CONFIG_OK["build"], args=args))
                self.assertReprova("devcontainer.json")

    # Regra 9 + L6: Dockerfile

    def test_r9_dockerfile_ausente(self):
        (self.pasta / "Dockerfile").unlink()
        self.assertReprova("Dockerfile")

    def test_r9_dockerfile_reprova(self):
        casos = [
            "FROM debian:bookworm-slim\n",
            "FROM debian:bookworm-slim@sha256:abc\n",
            f"FROM debian@sha256:{'g' * 64}\n",
            f"FROM --platform=linux/amd64 debian:bookworm-slim\n",
            f"FROM debian@sha256:{DIGEST} AS base\nFROM base2\n",
            "FROM \\\n    debian:bookworm-slim\n",
            f"FROM debian@sha256:{DIGEST}\nADD https://exemplo.com/x.tar.gz /x\n",
            f"FROM debian@sha256:{DIGEST}\nADD http://exemplo.com/x /x\n",
            f"FROM debian@sha256:{DIGEST}\nRUN curl -fsSL https://x | sh\n",
            f"FROM debian@sha256:{DIGEST}\nRUN curl -fsSL https://x |sh\n",
            f"FROM debian@sha256:{DIGEST}\nRUN curl -fsSL https://x | bash -s\n",
            f"FROM debian@sha256:{DIGEST}\nRUN curl -fsSL https://x \\\n    | sh\n",
        ]
        for texto in casos:
            with self.subTest(texto=texto):
                self.escrever("Dockerfile", texto)
                self.assertReprova("Dockerfile")

    def test_r9_dockerfile_aceito(self):
        casos = [
            f"FROM --platform=linux/amd64 debian:bookworm-slim@sha256:{DIGEST}\n",
            f"FROM \\\n    debian:bookworm-slim@sha256:{DIGEST}\n",
            f"FROM debian@sha256:{DIGEST} AS base\nFROM debian@sha256:{DIGEST}\nCOPY a /a\n",
            f"FROM debian@sha256:{DIGEST}\nRUN echo ok | shasum\n",
        ]
        for texto in casos:
            with self.subTest(texto=texto):
                self.escrever("Dockerfile", texto)
                self.assertPassa()

    # Regra 10 + L6: allowlist

    def test_r10_allowlist_ausente(self):
        (self.pasta / "dominios-permitidos.txt").unlink()
        self.assertReprova("dominios-permitidos.txt")

    def test_r10_allowlist_reprova(self):
        for texto in ("", "# só comentário\n\n", "*.github.com\n", "1.2.3.4\n", "10.0.0.0/8\n",
                      "GitHub.com\n", "localhost\n", "-x.com\n", "a" * 64 + ".com\n", "api.github.com/x\n"):
            with self.subTest(texto=texto):
                self.escrever("dominios-permitidos.txt", texto)
                self.assertReprova("dominios-permitidos.txt")

    def test_r10_comentario_no_fim_e_espacos_aceitos(self):
        self.escrever("dominios-permitidos.txt", "  api.github.com  # api\npypi.org#pypi\n")
        self.assertPassa()

    # Regra 11: firewall

    def test_r11_firewall_ausente(self):
        (self.pasta / "iniciar-firewall.sh").unlink()
        self.assertReprova("iniciar-firewall.sh")

    def test_r11_firewall_sem_politica_drop(self):
        for texto in ("#!/bin/bash\nip6tables -P OUTPUT DROP\n", "#!/bin/bash\niptables -P OUTPUT DROP\n",
                      "#!/bin/bash\niptables -P OUTPUT ACCEPT\nip6tables -P OUTPUT ACCEPT\n"):
            with self.subTest(texto=texto):
                self.escrever("iniciar-firewall.sh", texto)
                self.assertReprova("iniciar-firewall.sh")

    # Saída

    def test_achados_um_por_linha_com_arquivo(self):
        self.alterar(remoteUser="root")
        self.escrever("Dockerfile", "FROM debian:bookworm-slim\n")
        r = self.rodar_pasta()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        linhas = [l for l in r.stdout.splitlines() if l.strip()]
        self.assertTrue(any("devcontainer.json: " in l for l in linhas), r.stdout)
        self.assertTrue(any("Dockerfile: " in l for l in linhas), r.stdout)


class TemplateRealTest(unittest.TestCase):
    def test_template_do_puck_passa(self):
        r = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), str(SANDBOX)],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_firewall_sintaxe_bash(self):
        self.assertTrue(FIREWALL_REAL.is_file(), FIREWALL_REAL)
        r = subprocess.run(["bash", "-n", str(FIREWALL_REAL)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)

    @unittest.skipUnless(shutil.which("shellcheck"), "shellcheck não instalado")
    def test_firewall_shellcheck(self):
        r = subprocess.run(["shellcheck", str(FIREWALL_REAL)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
