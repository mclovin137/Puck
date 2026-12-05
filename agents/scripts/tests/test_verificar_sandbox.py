"""Contrato de agents/templates/sandbox/verificar-sandbox.py (RNF03, v1.9.0).

Regras D8, complemento L1–L7 do brief sandbox-orquestrador-v1-9, correções da r1 (Neo N1–N5,
Patrick Jane B1/N1/E1), da r2 (Neo N2, N5–N8; Patrick Jane B2) e da r3 (Neo N9–N12; Patrick Jane N1). Os casos `isolado` reprovam só pela
regra citada: removida a regra, a entrada passa (conferido por mutação).
"""
import copy
import hashlib
import importlib.util
import json
import os
import re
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
CANAIS_REAL = SANDBOX / "conferir-canais-host.sh"
DOCKERFILE_REAL = SANDBOX / "Dockerfile"

DIGEST = "a" * 64
FIREWALL_OK = FIREWALL_REAL.read_text(encoding="utf-8")
CANAIS_OK = CANAIS_REAL.read_text(encoding="utf-8")
DOCKERFILE_OK = (
    f"FROM debian:bookworm-slim@sha256:{DIGEST}\n"
    "ARG CLAUDE_CODE_VERSION\n"
    "RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates \\\n"
    "    && rm -rf /var/lib/apt/lists/*\n"
    "COPY iniciar-firewall.sh /usr/local/bin/iniciar-firewall.sh\n"
    "USER dev\n"
)
ALLOWLIST_OK = "# comentário\napi.github.com\n\nregistry.npmjs.org   # npm, comentário no fim da linha\n"
POST_START = "/usr/bin/sudo /usr/local/bin/iniciar-firewall.sh && /usr/local/bin/conferir-canais-host.sh"
REMOTE_ENV_OK = {"SSH_AUTH_SOCK": "", "BROWSER": "", "GIT_ASKPASS": "", "VSCODE_GIT_IPC_HANDLE": ""}
MOUNT_CLAUDE = "source=puck-sandbox-claude-${devcontainerId},target=/home/dev/.claude,type=volume"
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
    "userEnvProbe": "none",
    "mounts": [
        MOUNT_CLAUDE,
        "source=puck-sandbox-codex-${devcontainerId},target=/home/dev/.codex,type=volume",
    ],
    "containerEnv": {"PUCK_SANDBOX": "1"},
    "remoteEnv": REMOTE_ENV_OK,
    "postStartCommand": POST_START,
    "waitFor": "postStartCommand",
}


def carregar_verificador():
    spec = importlib.util.spec_from_file_location("verificar_sandbox", SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class VerificarSandboxTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp.name)
        self.pasta = self.raiz / ".devcontainer"
        self.pasta.mkdir()
        self.config(CONFIG_OK)
        self.escrever("Dockerfile", DOCKERFILE_OK)
        self.escrever("iniciar-firewall.sh", FIREWALL_OK)
        self.escrever("conferir-canais-host.sh", CANAIS_OK)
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
        return r

    def assertIsolado(self, motivo):
        """Reprova com um único achado, que contém `motivo`: nenhuma outra regra mascara a testada."""
        r = self.assertReprova("devcontainer.json")
        linhas = [l for l in r.stdout.splitlines() if l.strip()]
        self.assertEqual(len(linhas), 1, r.stdout)
        self.assertIn(motivo, linhas[0])
        return r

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
        for nome in ("devcontainer.json", "Dockerfile", "iniciar-firewall.sh", "conferir-canais-host.sh",
                     "dominios-permitidos.txt"):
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
                       {"containerUser": "root"}, {"containerUser": "0"}, {"remoteUser": "0"},
                       {"remoteUser": "0:0"}, {"containerUser": "root:root"}):
            with self.subTest(campos=campos):
                self.alterar(**campos)
                self.assertReprova("devcontainer.json")

    # Regra 2 + L1/L4 + r1 (N3/E1): runArgs por allowlist, só --cap-add NET_ADMIN/NET_RAW

    def test_r2_run_args_reprovam(self):
        casos = [
            ["--privileged"],
            ["--network=host"], ["--network", "host"], ["--net=host"], ["--net", "HOST"],
            ["--network=container:outro"], ["--network", "container:outro"],
            ["--pid=host"], ["--pid", "host"], ["--ipc=HOST"], ["--ipc", "host"],
            ["--uts=host"], ["--uts", "host"], ["--userns=host"], ["--userns", "host"],
            ["--cgroupns=host"], ["--cgroupns", "host"], ["--pid=container:x"],
            ["--cap-add=ALL"], ["--cap-add", "all"], ["--cap-add=SYS_ADMIN"], ["--cap-add", "SYS_ADMIN"],
            ["--cap-add=SYS_PTRACE"], ["--cap-add=sys_module"], ["--cap-add=DAC_READ_SEARCH"],
            ["--cap-add=CAP_SYS_ADMIN"], ["--cap-add=CHOWN"],
            ["--cap-add=NET_ADMIN,SYS_PTRACE"], ["--cap-add", "NET_RAW,SYS_ADMIN"],
            ["--cap-add"], ["--cap-add="], ["--CAP-ADD=NET_ADMIN"],
            ["--security-opt=seccomp=unconfined"], ["--security-opt", "apparmor=unconfined"],
            ["--security-opt=SECCOMP=UNCONFINED"], ["--security-opt", "label=disable"],
            ["--security-opt=no-new-privileges=false"],
            ["-v", "/:/host"], ["--volume=/:/host"], ["--volume", "/:/host"], ["-v/:/h"],
            ["--mount=type=bind,source=/,target=/host"], ["--mount", "type=volume,source=x,target=/x"],
            ["--device=/dev/kvm"], ["--device", "/dev/kvm"], ["--device-cgroup-rule=c *:* rwm"],
            ["--env-file=.env"], ["--env-file", ".env"],
            ["-e", "A=1"], ["--env=A=1"], ["--env", "A=1"], ["-eA=1"],
            ["--user=root"], ["--user", "root"], ["-u", "0"], ["-u0"],
            ["--dns=203.0.113.9"], ["--dns", "203.0.113.9"],
            ["--sysctl", "net.ipv4.ip_forward=1"], ["--add-host=x:1.2.3.4"], ["--rm"],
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

    def test_r2_run_args_tipo_errado(self):
        for valor in ("--cap-add=NET_ADMIN", ["--cap-add", 1], {"a": 1}):
            with self.subTest(valor=valor):
                self.alterar(runArgs=valor)
                self.assertReprova("devcontainer.json")

    # L1: propriedades privileged, capAdd, securityOpt

    def test_l1_propriedades_reprovam(self):
        for campos in ({"privileged": True}, {"privileged": "true"}, {"capAdd": ["SYS_ADMIN"]},
                       {"capAdd": ["NET_ADMIN", "CHOWN"]}, {"capAdd": ["all"]}, {"capAdd": "NET_ADMIN"},
                       {"securityOpt": ["seccomp=unconfined"]}, {"securityOpt": ["apparmor=unconfined"]},
                       {"securityOpt": ["no-new-privileges:false"]}, {"securityOpt": ["no-new-privileges=false"]}):
            with self.subTest(campos=campos):
                self.alterar(**campos)
                self.assertReprova("devcontainer.json")

    # N7: allowlist de chaves de topo; cada chave fora do template reprova sozinha.

    def test_n7_chaves_de_topo_fora_do_template_reprovam_isolado(self):
        for campos in ({"privileged": False}, {"capAdd": ["NET_ADMIN"]}, {"securityOpt": ["no-new-privileges:true"]},
                       {"onCreateCommand": "curl -s https://x &"}, {"updateContentCommand": "echo oi"},
                       {"postCreateCommand": "echo oi"}, {"postAttachCommand": "echo oi"},
                       {"overrideCommand": False}, {"customizations": {"vscode": {}}},
                       {"features": {}}, {"initializeCommand": "echo oi"}, {"workspaceFolder": "/workspaces/x"},
                       {"forwardPorts": [3000]}, {"hostRequirements": {"cpus": 2}}):
            with self.subTest(campos=campos):
                self.alterar(**campos)
                self.assertIsolado(f"chave {next(iter(campos))!r} não aceita")

    def test_n7_chaves_de_topo_do_template_aceitas(self):
        self.alterar(**{"$schema": "https://example.invalid/schema.json", "name": "outro",
                        "workspaceMount": "source=${localWorkspaceFolder},target=/workspaces/p,type=bind"})
        self.assertPassa()
        self.alterar(waitFor=None)
        self.assertPassa()

    def test_n7_wait_for_reprova_isolado(self):
        for valor in ("onCreateCommand", "postCreateCommand", "", "none"):
            with self.subTest(valor=valor):
                self.alterar(waitFor=valor)
                self.assertIsolado("waitFor deve ser postStartCommand")

    def test_n7_env_so_com_chaves_do_template_isolado(self):
        casos = ({"containerEnv": {"PUCK_SANDBOX": "1", "PATH": "/workspaces/p/.bin:/usr/bin"}},
                 {"containerEnv": {"LD_PRELOAD": "/workspaces/p/x.so"}},
                 {"remoteEnv": dict(REMOTE_ENV_OK, PATH="/workspaces/p/.bin:/usr/bin")},
                 {"remoteEnv": dict(REMOTE_ENV_OK, GH_TOKEN="x")})
        for campos in casos:
            with self.subTest(campos=campos):
                self.alterar(**campos)
                self.assertIsolado("não aceita (só as chaves do template")

    # L2: initializeCommand

    def test_l2_initialize_command_reprova(self):
        for valor in ("echo oi", ["echo", "oi"]):
            with self.subTest(valor=valor):
                self.alterar(initializeCommand=valor)
                self.assertReprova("devcontainer.json")


    # L3 + r1 (N3): build, image, dockerComposeFile

    def test_l3_origem_da_imagem_reprova(self):
        build = CONFIG_OK["build"]
        for campos in ({"image": "debian:bookworm"}, {"dockerComposeFile": "compose.yml"},
                       {"build": dict(build, dockerfile="Outro.Dockerfile")}, {"build": dict(build, context="..")},
                       {"build": None}, {"build": "Dockerfile"},
                       {"build": dict(build, options=["--network=host"])}, {"build": dict(build, target="x")},
                       {"build": dict(build, cacheFrom=["ghcr.io/x/y"])}, {"build": dict(build, args=["A=1"])}):
            with self.subTest(campos=campos):
                self.alterar(**campos)
                self.assertReprova("devcontainer.json")

    # Regra 3 + r1 (N1): mounts

    def test_r3_mounts_reprovam(self):
        casos = [
            "source=/home,target=/home/dev/host,type=bind",
            "source=dados,target=/dados",
            "type=bind,type=volume,source=x,target=/x",
            "type=volume,source=x,target=/x,src=/",
            "TYPE=bind,source=/x,target=/x",
            'source=/var/run,target=/hostrun,type=volume,"type=bind"',
            'source=${localEnv:HOME}/.ssh,target=/home/dev/.ssh,type=volume,"type=bind"',
            "source=x,target=/x,type=volume,'type=bind'",
            "source=x,target=/x,type=volume,volume-opt=o=bind",
            "source=x,target=/x,type=volume,volume-driver=local",
            "source=x,target=/x,type=volume,bind-propagation=shared",
            "source=x,target=/x,type=volume\ntype=bind",
            {"source": "/home", "target": "/x", "type": "bind"},
            {"source": "dados", "target": "/x"},
            {"source": "x", "target": "/x", "type": "volume", "volume-opt": "o=bind"},
            {"source": "/,type=bind", "target": "/x", "type": "volume"},
            {"source": "x", "target": "/x", "type": "VOLUME,type=bind"},
            {"source": 1, "target": "/x", "type": "volume"},
            "source=/var/run/docker.sock,target=/var/run/docker.sock,type=volume",
            {"source": "/var/run/docker.sock", "target": "/var/run/docker.sock", "type": "volume"},
            42,
        ]
        for item in casos:
            with self.subTest(item=item):
                self.alterar(mounts=list(CONFIG_OK["mounts"]) + [item])
                self.assertReprova("devcontainer.json")
        self.alterar(mounts="source=x,target=/x,type=volume")
        self.assertReprova("devcontainer.json")

    def test_r3_mounts_aceitos(self):
        # r3: source exato por alvo (N12); variam a forma (objeto, aliases), o type e o readonly.
        fonte = "puck-sandbox-codex-${devcontainerId}"
        for item in ({"source": fonte, "target": "/home/dev/.codex", "type": "volume"},
                     f"src={fonte},dst=/home/dev/.codex,type=VOLUME,readonly",
                     f"source={fonte},destination=/home/dev/.codex,type=volume,ro=1"):
            with self.subTest(item=item):
                self.alterar(mounts=[MOUNT_CLAUDE, item])
                self.assertPassa()

    def test_b2_mounts_isolados(self):
        # B2 (r2): cada entrada reprova só pela regra citada; o alvo é válido para não mascarar a regra.
        casos = [
            ('source="x",target=/home/dev/.codex,type=volume', "aspas ou caractere de controle"),
            ("source='x',target=/home/dev/.codex,type=volume", "aspas ou caractere de controle"),
            ("source=x,target=/home/dev/.codex,type=volume\n", "aspas ou caractere de controle"),
            ("source=x,target=/usr/local/bin,type=volume,dst=/home/dev/.codex", "chave repetida (target)"),
            ({"source": "x", "target": "/home/dev/.codex", "type": "volume", "readonly": "true"},
             "chave não aceita (readonly)"),
            # Regras da r1 que o alvo por allowlist passou a mascarar nos casos antigos (alvo /x).
            ("source=x,target=/home/dev/.codex,type=volume,volume-opt=o=bind", "chave não aceita (volume-opt)"),
            ("source=x,target=/home/dev/.codex,type=volume,src=/", "chave repetida (source)"),
            ({"source": "x,ro", "target": "/home/dev/.codex", "type": "volume"}, "valor inválido em source"),
            ({"source": "a=b", "target": "/home/dev/.codex", "type": "volume"}, "valor inválido em source"),
        ]
        for item, motivo in casos:
            with self.subTest(item=item):
                self.alterar(mounts=[MOUNT_CLAUDE, item])
                self.assertIsolado(motivo)

    def test_n6_alvo_de_mount_por_allowlist_isolado(self):
        for item in ("source=puck-x,target=/usr/local/bin,type=volume",
                     "source=puck-x,target=/home/dev,type=volume",
                     "source=puck-x,dst=/home/dev/.claude/../.bashrc,type=volume",
                     {"source": "puck-x", "target": "/etc/sudoers.d", "type": "volume"},
                     "source=puck-x,type=volume"):
            with self.subTest(item=item):
                self.alterar(mounts=[MOUNT_CLAUDE, item])
                self.assertIsolado("target fora da allowlist")

    def test_n6_source_repetido_entre_mounts_isolado(self):
        # r3: com source exato por alvo (N12), só o mesmo mount repetido isola a regra de repetição.
        self.alterar(mounts=[MOUNT_CLAUDE, MOUNT_CLAUDE])
        self.assertIsolado("source repetido entre mounts")

    # Regra 4 + L5: workspaceMount

    def test_r4_workspace_mount_valido_aceito(self):
        for valor in ("source=${localWorkspaceFolder},target=/workspaces/proj,type=bind",
                      "type=bind,source=${localWorkspaceFolder},target=/workspaces/w,consistency=cached",
                      "source=${localWorkspaceFolder},target=/workspaces/${localWorkspaceFolderBasename},type=bind"):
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
                      "source=${localWorkspaceFolder},target=/w,type=bind,source=/",
                      # B1: repetição em que o último valor é o válido; só a regra de chave repetida pega.
                      "source=/,target=/w,type=bind,source=${localWorkspaceFolder}",
                      'source=${localWorkspaceFolder},target=/w,type=bind,"source=/"'):
            with self.subTest(valor=valor):
                self.alterar(workspaceMount=valor)
                self.assertReprova("devcontainer.json")

    def test_b2_workspace_mount_aspas_isolado(self):
        self.alterar(workspaceMount='type=bind,source=${localWorkspaceFolder},target=/workspaces/"w"')
        self.assertIsolado("workspaceMount: aspas ou caractere de controle")

    def test_n6_workspace_mount_alvo_sob_workspaces_isolado(self):
        for alvo in ("/usr/local/bin", "/workspaces/../usr/local/bin", "/workspaces/", "/workspacesx/p",
                     "/home/dev/.claude"):
            with self.subTest(alvo=alvo):
                self.alterar(workspaceMount=f"source=${{localWorkspaceFolder}},target={alvo},type=bind")
                self.assertIsolado("target deve ficar sob /workspaces/")
        self.alterar(workspaceMount="source=${localWorkspaceFolder},type=bind")
        self.assertIsolado("target deve ficar sob /workspaces/")

    def test_r4_b1_repeticao_reprova_pela_regra_de_repeticao(self):
        self.alterar(workspaceMount="source=/,target=/w,type=bind,source=${localWorkspaceFolder}")
        r = self.assertReprova("devcontainer.json")
        self.assertIn("chave repetida (source)", r.stdout)

    # Regra 5 + r1 (N1): localEnv em qualquer string do JSON

    def test_r5_local_env_reprova_em_qualquer_lugar(self):
        build = CONFIG_OK["build"]
        for campos in ({"containerEnv": {"GH_TOKEN": "${localEnv:GH_TOKEN}"}},
                       {"remoteEnv": {"SSH_AUTH_SOCK": "", "BROWSER": "", "T": "${localEnv:T}"}},
                       {"mounts": ["source=${localEnv:HOME},target=/x,type=volume"]},
                       {"postAttachCommand": "echo ${localEnv:HOME}"},
                       {"build": dict(build, args=dict(build["args"], X="${localEnv:X}"))},
                       {"customizations": {"x": [{"y": "${localEnv:Y}"}]}}):
            with self.subTest(campos=campos):
                self.alterar(**campos)
                self.assertReprova("devcontainer.json")

    def test_n8_variaveis_fora_da_allowlist_isolado(self):
        build = CONFIG_OK["build"]
        casos = ({"containerEnv": {"PUCK_SANDBOX": "${env:GH_TOKEN}"}},
                 {"containerEnv": {"PUCK_SANDBOX": "${localEnv:GH_TOKEN}"}},
                 {"containerEnv": {"PUCK_SANDBOX": "${containerEnv:PATH}"}},
                 {"containerEnv": {"PUCK_SANDBOX": "${localEnv:X:padrao}"}},
                 {"containerEnv": {"PUCK_SANDBOX": "${devcontainerId"}},
                 {"containerEnv": {"PUCK_SANDBOX": "${desconhecida}"}},
                 # r3: o source é exato por alvo (N12); a variável vai no readonly para isolar esta regra.
                 {"mounts": [MOUNT_CLAUDE, CONFIG_OK["mounts"][1] + ",readonly=${localEnv:HOME}"]},
                 {"mounts": [MOUNT_CLAUDE, CONFIG_OK["mounts"][1] + ",readonly=${env:HOME}"]},
                 {"build": dict(build, args=dict(build["args"], X="${env:X}"))},
                 # B2: variável numa chave (build.args aceita chaves livres).
                 {"build": dict(build, args=dict(build["args"], **{"${localEnv:HOME}": "1"}))},
                 {"name": "${env:USER}"},
                 # N1 (Patrick Jane r3): variável proibida depois de uma permitida na mesma string.
                 {"name": "p-${devcontainerId}-${localEnv:GH_TOKEN}"})
        for campos in casos:
            with self.subTest(campos=campos):
                self.alterar(**campos)
                self.assertIsolado("variável fora da allowlist")

    def test_n8_variaveis_da_allowlist_aceitas(self):
        self.alterar(name="p-${localWorkspaceFolderBasename}-${devcontainerId}",
                     containerEnv={"PUCK_SANDBOX": "${containerWorkspaceFolder}"})
        self.assertPassa()

    def test_r5_env_tipo_errado(self):
        for campos in ({"containerEnv": ["A=1"]}, {"remoteEnv": ["SSH_AUTH_SOCK="]}):
            with self.subTest(campos=campos):
                self.alterar(**campos)
                self.assertReprova("devcontainer.json")

    # r1 (N2): canais do host zerados no remoteEnv

    def test_n2_remote_env_canais_do_host(self):
        for remote in (None, {}, {"SSH_AUTH_SOCK": ""}, {"BROWSER": ""},
                       {"SSH_AUTH_SOCK": "/x", "BROWSER": ""}, {"SSH_AUTH_SOCK": "", "BROWSER": "/bin/x"}):
            with self.subTest(remote=remote):
                self.alterar(remoteEnv=remote)
                self.assertReprova("devcontainer.json")
        # N2 (r2): askpass e IPC da extensão Git, cada um isolado.
        for nome in ("GIT_ASKPASS", "VSCODE_GIT_IPC_HANDLE"):
            for valor in ("/x", None):
                with self.subTest(nome=nome, valor=valor):
                    remote = dict(REMOTE_ENV_OK, **{nome: valor})
                    if valor is None:
                        del remote[nome]
                    self.alterar(remoteEnv=remote)
                    self.assertIsolado(f'remoteEnv.{nome} deve ser ""')

    # Regra 6 + r1 (N2): postStartCommand exato (firewall e depois conferência dos canais)

    def test_r6_post_start_command(self):
        for valor in (None, "echo oi", ["echo", "oi"], "sudo /usr/local/bin/iniciar-firewall.sh",
                      ["sudo", "/usr/local/bin/iniciar-firewall.sh"],
                      "/usr/local/bin/conferir-canais-host.sh && sudo /usr/local/bin/iniciar-firewall.sh",
                      POST_START + " || true", "sudo /usr/local/bin/iniciar-firewall.sh; /usr/local/bin/conferir-canais-host.sh",
                      # N7: sudo resolvido pelo PATH (forma da r2).
                      "sudo /usr/local/bin/iniciar-firewall.sh && /usr/local/bin/conferir-canais-host.sh"):
            with self.subTest(valor=valor):
                self.alterar(postStartCommand=valor)
                self.assertReprova("devcontainer.json")
        self.alterar(postStartCommand=POST_START)
        self.assertPassa()

    # Regra 7: features

    def test_r7_features(self):
        for valor in ({"ghcr.io/devcontainers/features/docker-in-docker:2": {}}, {}):
            with self.subTest(valor=valor):
                self.alterar(features=valor)
                self.assertReprova("devcontainer.json")

    # Regra 8: versões exatas

    def test_r8_versoes_exatas(self):
        for valor in ("^1.2.3", "~1.2.3", "latest", "1.2", "1.2.3-beta", ""):
            with self.subTest(valor=valor):
                args = dict(CONFIG_OK["build"]["args"], CODEX_VERSION=valor)
                self.alterar(build=dict(CONFIG_OK["build"], args=args))
                self.assertReprova("devcontainer.json")

    # r1 (N3): configuração alternativa que o cliente pode abrir

    def test_n3_configuracao_alternativa_reprova(self):
        alternativa = self.raiz / ".devcontainer.json"
        alternativa.write_text("{}", encoding="utf-8")
        self.assertReprova("../.devcontainer.json")
        alternativa.unlink()
        sub = self.pasta / "outra"
        sub.mkdir()
        self.assertPassa()  # subpasta sem devcontainer.json não conta
        (sub / "devcontainer.json").write_text("{}", encoding="utf-8")
        self.assertReprova("outra/devcontainer.json")

    # Regra 9 + L6 + r1 (N3): Dockerfile

    def test_r9_dockerfile_ausente(self):
        (self.pasta / "Dockerfile").unlink()
        self.assertReprova("Dockerfile")

    def test_r9_dockerfile_reprova(self):
        base = f"FROM debian@sha256:{DIGEST}\n"
        casos = [
            "FROM debian:bookworm-slim\n",
            "FROM debian:bookworm-slim@sha256:abc\n",
            f"FROM debian@sha256:{'g' * 64}\n",
            "FROM --platform=linux/amd64 debian:bookworm-slim\n",
            f"FROM debian@sha256:{DIGEST} AS base\nFROM base2\n",
            f"{base}from evil:latest\n",
            "FROM \\\n    debian:bookworm-slim\n",
            f"{base}ADD https://exemplo.com/x.tar.gz /x\n",
            f"{base}ADD http://exemplo.com/x /x\n",
            f"{base}add HTTPS://exemplo.com/x /x\n",
            f"{base}RUN curl -fsSL https://x | sh\n",
            f"{base}RUN curl -fsSL https://x |sh\n",
            f"{base}RUN curl -fsSL https://x | bash -s\n",
            f"{base}RUN curl -fsSL https://x | /bin/sh\n",
            f"{base}RUN curl -fsSL https://x \\\n    | sh\n",
        ]
        for texto in casos:
            with self.subTest(texto=texto):
                self.escrever("Dockerfile", texto + "USER dev\n")
                self.assertReprova("Dockerfile")

    def test_r9_dockerfile_aceito(self):
        casos = [
            f"FROM --platform=linux/amd64 debian:bookworm-slim@sha256:{DIGEST}\n",
            f"FROM \\\n    debian:bookworm-slim@sha256:{DIGEST}\n",
            f"FROM debian@sha256:{DIGEST} AS base\nFROM debian@sha256:{DIGEST}\nCOPY a /a\n",
            f"FROM debian@sha256:{DIGEST}\nRUN echo ok | shasum\n",
            f"FROM debian@sha256:{DIGEST}\nUSER root\nRUN echo a \\\n# comentário na continuação\n    && echo b\n",
        ]
        for texto in casos:
            with self.subTest(texto=texto):
                self.escrever("Dockerfile", texto + "USER dev\n")
                self.assertPassa()

    def test_n3_dockerfile_privilegio_reprova(self):
        base = f"FROM debian@sha256:{DIGEST}\n"
        casos = [
            f"{base}USER dev\nUSER root\n",
            f"{base}USER root\n",
            base,
            f"{base}USER dev:root\n",
            f"{base}RUN echo 'dev ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/zz\nUSER dev\n",
            f"{base}RUN echo 'dev ALL=(ALL) NOPASSWD: ALL' >> /etc/SUDOERS\nUSER dev\n",
            f"{base}RUN echo x > /etc/sudo\\\ners.d/zz\nUSER dev\n",
            f"{base}RUN chown dev /usr/local/bin/iniciar-firewall.sh\nUSER dev\n",
            f"{base}RUN chmod 0777 /usr/local/bin/conferir-canais-host.sh\nUSER dev\n",
            f"{base}RUN chmod -R a+w /etc/sandbox\nUSER dev\n",
            f"{base}COPY --chown=dev iniciar-firewall.sh /usr/local/bin/iniciar-firewall.sh\nUSER dev\n",
            f"{base}COPY --chmod=777 dominios-permitidos.txt /etc/sandbox/dominios-permitidos.txt\nUSER dev\n",
            f"{base}RUN <<EOF\nUSER dev\nEOF\nUSER dev\n",
            f"# syntax=docker/dockerfile:1\n{base}USER dev\n",
            f"# escape=`\n{base}USER dev\n",
            f"{base}USER dev\nINSTRUCAO desconhecida\n",
        ]
        for texto in casos:
            with self.subTest(texto=texto):
                self.escrever("Dockerfile", texto)
                self.assertReprova("Dockerfile")

    def test_b2_dockerfile_isolados(self):
        # B2 (r2): o corpo do heredoc usa só instruções válidas, então só a regra citada reprova.
        base = f"FROM debian@sha256:{DIGEST}\n"
        casos = [
            (f"{base}RUN <<WORKDIR\nWORKDIR /x\nWORKDIR\nUSER dev\n", "heredoc proibido"),
            (f"{base}COPY <<WORKDIR /x\nWORKDIR /x\nWORKDIR\nUSER dev\n", "heredoc proibido"),
            # r3: ADD saiu da allowlist (N10); o heredoc com traço fica no COPY.
            (f"{base}COPY <<-WORKDIR /x\nWORKDIR /x\nWORKDIR\nUSER dev\n", "heredoc proibido"),
            (f"# check=skip=all\n{base}USER dev\n", "diretiva de parser proibida"),
            (f"# syntax=docker/dockerfile:1\n{base}USER dev\n", "diretiva de parser proibida"),
        ]
        for texto, motivo in casos:
            with self.subTest(texto=texto):
                self.escrever("Dockerfile", texto)
                r = self.assertReprova("Dockerfile")
                linhas = [l for l in r.stdout.splitlines() if l.strip()]
                self.assertEqual(len(linhas), 1, r.stdout)
                self.assertIn(motivo, linhas[0])

    def test_n3_dockerfile_trechos_do_template_aceitos(self):
        self.escrever("Dockerfile", DOCKERFILE_REAL.read_text(encoding="utf-8"))
        self.assertPassa()
        mexido = DOCKERFILE_REAL.read_text(encoding="utf-8").replace(
            "&& chmod 0440 /etc/sudoers.d/puck-firewall", "&& chmod 0444 /etc/sudoers.d/puck-firewall")
        self.escrever("Dockerfile", mexido)
        self.assertReprova("Dockerfile")

    # r3 (Neo N9–N12)

    def assertDockerfileIsolado(self, texto, motivo):
        self.escrever("Dockerfile", texto)
        r = self.assertReprova("Dockerfile")
        linhas = [l for l in r.stdout.split("\n") if l.strip()]
        self.assertEqual(len(linhas), 1, r.stdout)
        self.assertIn(motivo, linhas[0])

    def test_n11_usuarios_exatamente_dev_isolado(self):
        # N11: root numérico ("00", "+0", "000:0") e grupo root ("dev:0") passavam; só "dev" exato é aceito.
        casos = [("remoteUser", "00"), ("remoteUser", "+0"), ("remoteUser", "000:0"), ("remoteUser", "dev:0"),
                 ("containerUser", "00"), ("containerUser", "+0"), ("containerUser", "dev:0"),
                 ("containerUser", "dev:root"), ("remoteUser", "Dev"), ("remoteUser", " dev"),
                 ("containerUser", "1000")]
        for chave, valor in casos:
            with self.subTest(chave=chave, valor=valor):
                self.alterar(**{chave: valor})
                self.assertIsolado(f'{chave} deve ser "dev"')

    def test_n9_user_env_probe_ausente_ou_diferente_de_none_isolado(self):
        # N9: o userEnvProbe padrão roda os dotfiles de dev antes do firewall; o valor "none" é exigido.
        # O caso None remove a chave de CONFIG_OK.
        for valor in (None, "loginInteractiveShell", "interactiveShell", "loginShell", "None", "", 0):
            with self.subTest(valor=valor):
                self.alterar(userEnvProbe=valor)
                self.assertIsolado('userEnvProbe deve ser "none"')

    def test_n9_user_env_probe_none_aceito(self):
        self.alterar(userEnvProbe="none")
        self.assertPassa()

    def test_n10_dockerfile_instrucoes_fora_da_allowlist_isolado(self):
        # N10: só FROM, ARG, ENV (DEBIAN_FRONTEND), RUN, COPY, USER e WORKDIR; o resto roda antes do firewall
        # (HEALTHCHECK) ou muda o ambiente do contêiner.
        base = f"FROM debian@sha256:{DIGEST}\n"
        casos = ["HEALTHCHECK --interval=1s CMD curl -fsS https://exemplo.com",
                 "healthcheck --interval=1s CMD true",
                 'ENTRYPOINT ["/bin/sh", "-c", "true"]',
                 'CMD ["bash"]',
                 "ONBUILD RUN echo x",
                 "VOLUME /home/dev",
                 "ADD a /a",
                 "ADD https://exemplo.com/x /x",
                 "MAINTAINER x",
                 "INSTRUCAO desconhecida",
                 "SHELL [\"/bin/bash\", \"-c\"]",
                 "STOPSIGNAL SIGKILL",
                 "LABEL a=b",
                 "EXPOSE 8080"]
        for instrucao in casos:
            with self.subTest(instrucao=instrucao):
                self.assertDockerfileIsolado(f"{base}{instrucao}\nUSER dev\n", "instrução fora da allowlist")

    def test_n10_dockerfile_env_so_debian_frontend_isolado(self):
        base = f"FROM debian@sha256:{DIGEST}\n"
        casos = ["ENV PATH=/workspaces/x:$PATH",
                 "ENV PATH /workspaces/x",
                 "ENV DEBIAN_FRONTEND=noninteractive PATH=/workspaces/x",
                 "env BASH_ENV=/workspaces/x/.env",
                 "ENV LD_PRELOAD=/workspaces/x.so",
                 # N1 (Patrick Jane, PR #132): valor simples, só o nome da variável reprova.
                 "ENV BASH_ENV=x",
                 "ENV LD_PRELOAD=x"]
        for instrucao in casos:
            with self.subTest(instrucao=instrucao):
                self.assertDockerfileIsolado(f"{base}{instrucao}\nUSER dev\n", "ENV só aceita DEBIAN_FRONTEND")

    def test_n10_dockerfile_instrucoes_da_allowlist_aceitas(self):
        self.escrever("Dockerfile", f"FROM debian@sha256:{DIGEST}\nARG X\nENV DEBIAN_FRONTEND=noninteractive\n"
                                    "RUN true\nCOPY a /a\nUSER dev\nWORKDIR /home/dev\n")
        self.assertPassa()

    # PR #132 (Neo N13, N14)

    INVISIVEIS = {"NBSP": "\u00a0", "VT": "\x0b", "FF": "\x0c", "NEL": "\x85", "LS": "\u2028", "US": "\x1f"}

    def test_n13_caractere_invisivel_apos_barra_nao_esconde_instrucao(self):
        # N13: o Docker só quebra linha em \n e só continua com `\` seguido de [ \t]*. Antes, splitlines()
        # e rstrip() juntavam a instrução seguinte ao RUN. Agora saem dois achados: o do caractere e o da
        # instrução, que volta a ser lida sozinha, como no Docker.
        base = f"FROM debian@sha256:{DIGEST}\n"
        instrucoes = {"ENV PATH=/workspaces/x": "ENV só aceita DEBIAN_FRONTEND",
                      "HEALTHCHECK CMD true": "instrução fora da allowlist"}
        for nome, caractere in self.INVISIVEIS.items():
            for instrucao, motivo in instrucoes.items():
                with self.subTest(caractere=nome, instrucao=instrucao):
                    self.escrever("Dockerfile", f"{base}RUN true \\{caractere}\n{instrucao}\nUSER dev\n")
                    r = self.assertReprova("Dockerfile")
                    linhas = [l for l in r.stdout.split("\n") if l.strip()]
                    self.assertEqual(len(linhas), 2, r.stdout)
                    self.assertTrue(any("caractere de controle ou fora do ASCII" in l for l in linhas), r.stdout)
                    self.assertTrue(any(motivo in l for l in linhas), r.stdout)

    def test_n13_caractere_proibido_isolado(self):
        base = f"FROM debian@sha256:{DIGEST}\n"
        for texto in ("RUN echo a\u00a0b", "RUN echo a\x1fb", "RUN echo ação", "RUN echo a\u2028b",
                      "\u00a0# comentário só com espaço ASCII antes do #"):
            with self.subTest(texto=texto):
                self.assertDockerfileIsolado(f"{base}{texto}\nUSER dev\n", "caractere de controle ou fora do ASCII")

    def test_n13_comentario_crlf_e_tab_aceitos(self):
        # Comentário de linha inteira pode ter acento (o template tem); CRLF e tab depois da barra continuam.
        self.escrever("Dockerfile", f"# configuração em pt-BR\r\nFROM debian@sha256:{DIGEST}\r\n"
                                    "RUN echo a \\\t\r\n    && echo b\r\nUSER dev\r\n")
        self.assertPassa()

    def test_n14_copy_sobre_protegido_isolado(self):
        # N14: COPY que grava script, allowlist ou suas pastas só passa na linha literal do template.
        base = f"FROM debian@sha256:{DIGEST}\n"
        casos = ["COPY evil.sh /usr/local/bin/conferir-canais-host.sh",
                 "COPY outra.txt /etc/sandbox/dominios-permitidos.txt",
                 "COPY evil.sh /usr/local/bin/iniciar-firewall.sh",
                 "COPY evil/ /usr/local/bin/",
                 "COPY x.txt /etc/sandbox/",
                 'COPY ["evil.sh", "/usr/local/bin/conferir-canais-host.sh"]',
                 "COPY iniciar-firewall.sh  /usr/local/bin/iniciar-firewall.sh /usr/local/bin/"]
        for instrucao in casos:
            with self.subTest(instrucao=instrucao):
                self.assertDockerfileIsolado(f"{base}{instrucao}\nUSER dev\n", "COPY sobre arquivo protegido")

    def test_n14_copy_destino_relativo_isolado(self):
        base = f"FROM debian@sha256:{DIGEST}\n"
        self.assertDockerfileIsolado(f"{base}WORKDIR /usr/local/bin\nCOPY evil.sh ./\nUSER dev\n",
                                     "COPY com destino relativo")

    def test_n14_copy_do_template_e_comum_aceitos(self):
        self.escrever("Dockerfile", f"FROM debian@sha256:{DIGEST}\n"
                                    "COPY iniciar-firewall.sh /usr/local/bin/iniciar-firewall.sh\n"
                                    "COPY conferir-canais-host.sh /usr/local/bin/conferir-canais-host.sh\n"
                                    "COPY dominios-permitidos.txt /etc/sandbox/dominios-permitidos.txt\n"
                                    "COPY a /opt/a\nUSER dev\n")
        self.assertPassa()

    def test_n12_source_de_volume_exato_por_alvo_isolado(self):
        # N12: source livre trazia qualquer volume do host; cada alvo tem um source exato.
        codex = CONFIG_OK["mounts"][1]
        casos = [
            ([codex, "source=outro-volume-db,target=/home/dev/.claude,type=volume"],
             "source deve ser puck-sandbox-claude-${devcontainerId}"),
            ([codex, {"source": "outro-volume-db", "target": "/home/dev/.claude", "type": "volume"}],
             "source deve ser puck-sandbox-claude-${devcontainerId}"),
            ([codex, "source=puck-sandbox-claude-${devcontainerId}-x,target=/home/dev/.claude,type=volume"],
             "source deve ser puck-sandbox-claude-${devcontainerId}"),
            ([codex, "src=puck-sandbox-claude,target=/home/dev/.claude,type=volume"],
             "source deve ser puck-sandbox-claude-${devcontainerId}"),
            ([MOUNT_CLAUDE, "source=outro-volume-db,target=/home/dev/.codex,type=volume"],
             "source deve ser puck-sandbox-codex-${devcontainerId}"),
        ]
        for mounts, motivo in casos:
            with self.subTest(mounts=mounts):
                self.alterar(mounts=mounts)
                self.assertIsolado(motivo)

    def test_n12_sources_trocados_entre_alvos_reprovam(self):
        self.alterar(mounts=["source=puck-sandbox-codex-${devcontainerId},target=/home/dev/.claude,type=volume",
                             "source=puck-sandbox-claude-${devcontainerId},target=/home/dev/.codex,type=volume"])
        r = self.assertReprova("devcontainer.json")
        linhas = [l for l in r.stdout.splitlines() if l.strip()]
        self.assertEqual(len(linhas), 2, r.stdout)
        self.assertIn("source deve ser puck-sandbox-claude-${devcontainerId}", r.stdout)
        self.assertIn("source deve ser puck-sandbox-codex-${devcontainerId}", r.stdout)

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

    # Regra 11 + r1 (N3): firewall e conferência de canais com SHA-256 fixado

    def test_r11_firewall_ausente(self):
        (self.pasta / "iniciar-firewall.sh").unlink()
        self.assertReprova("iniciar-firewall.sh")

    def test_r11_firewall_sem_politica_drop(self):
        for texto in ("#!/bin/bash\nip6tables -P OUTPUT DROP\n", "#!/bin/bash\niptables -P OUTPUT DROP\n",
                      "#!/bin/bash\niptables -P OUTPUT ACCEPT\nip6tables -P OUTPUT ACCEPT\n"):
            with self.subTest(texto=texto):
                self.escrever("iniciar-firewall.sh", texto)
                self.assertReprova("iniciar-firewall.sh")

    def test_n3_hash_dos_scripts(self):
        for nome, original in (("iniciar-firewall.sh", FIREWALL_OK), ("conferir-canais-host.sh", CANAIS_OK)):
            with self.subTest(nome=nome):
                self.escrever(nome, original + "# mudança de um comentário\n")
                r = self.assertReprova(nome)
                self.assertIn("atualize SHA256_SCRIPTS conscientemente", r.stdout)
                self.escrever(nome, original)
                self.assertPassa()

    def test_n2_conferencia_ausente(self):
        (self.pasta / "conferir-canais-host.sh").unlink()
        self.assertReprova("conferir-canais-host.sh")

    # Saída

    def test_achados_um_por_linha_com_arquivo(self):
        self.alterar(remoteUser="root")
        self.escrever("Dockerfile", "FROM debian:bookworm-slim\nUSER dev\n")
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

    def test_hash_fixado_e_o_dos_scripts_do_template(self):
        fixados = carregar_verificador().SHA256_SCRIPTS
        for caminho in (FIREWALL_REAL, CANAIS_REAL):
            with self.subTest(arquivo=caminho.name):
                atual = hashlib.sha256(caminho.read_text(encoding="utf-8").encode("utf-8")).hexdigest()
                self.assertEqual(fixados[caminho.name], atual)

    def test_firewall_fecha_antes_de_ler_a_lista(self):
        # N5: as políticas DROP vêm antes de ler a allowlist e de resolver DNS.
        texto = FIREWALL_REAL.read_text(encoding="utf-8")
        drop = texto.index("iptables -P OUTPUT DROP")
        self.assertLess(drop, texto.index('done < "$LISTA"'))
        self.assertLess(drop, texto.index("dig +short"))
        self.assertLess(texto.index("ip6tables -P OUTPUT DROP"), texto.index('done < "$LISTA"'))
        # N5 (r2): IPv6 também fecha no passo 1, antes de ler o resolv.conf.
        self.assertLess(texto.index("ip6tables -P OUTPUT DROP"), texto.index("done < /etc/resolv.conf"))

    def test_firewall_zera_conntrack_depois_das_regras(self):
        # N7 (r2): conexões abertas antes do firewall perdem o ESTABLISHED.
        texto = FIREWALL_REAL.read_text(encoding="utf-8")
        comando = re.search(r"(?m)^\s*conntrack -F\b", texto)  # comando, não a mensagem de aviso
        self.assertIsNotNone(comando)
        flush = comando.start()
        self.assertLess(texto.index("iptables -A OUTPUT -j REJECT"), flush)
        self.assertLess(flush, texto.index("# 8. Autoverificação"))
        self.assertIn("conntrack", DOCKERFILE_REAL.read_text(encoding="utf-8").split("--no-install-recommends")[1]
                      .split("&&")[0].split())

    def test_template_devcontainer_fecha_canais_e_usa_sudo_absoluto(self):
        dados = json.loads((SANDBOX / "devcontainer.json").read_text(encoding="utf-8"))
        self.assertEqual(dados["remoteEnv"], REMOTE_ENV_OK)
        self.assertEqual(dados["postStartCommand"], POST_START)

    def test_n9_template_desliga_user_env_probe(self):
        dados = json.loads((SANDBOX / "devcontainer.json").read_text(encoding="utf-8"))
        self.assertEqual(dados.get("userEnvProbe"), "none")

    def test_n9_scripts_com_bash_absoluto(self):
        # N9: `#!/usr/bin/env bash` resolve bash pelo PATH, que os dotfiles de dev controlam.
        for caminho in (FIREWALL_REAL, CANAIS_REAL):
            with self.subTest(arquivo=caminho.name):
                self.assertEqual(caminho.read_text(encoding="utf-8").splitlines()[0], "#!/bin/bash")

    def test_n9_conferir_canais_chama_git_absoluto(self):
        # N9: git resolvido pelo PATH pode ser um falso que esconde o credential helper.
        codigo = "\n".join(l for l in CANAIS_OK.splitlines() if not l.lstrip().startswith("#"))
        self.assertIn("/usr/bin/git ", codigo)
        relativos = re.findall(r"(?m)(?:^\s*|[$(|;&]\s*|\b(?:if|then)\s+|!\s+)git\b", codigo)
        self.assertEqual(relativos, [], "git chamado sem caminho absoluto")

    def test_scripts_sintaxe_bash(self):
        for caminho in (FIREWALL_REAL, CANAIS_REAL):
            with self.subTest(arquivo=caminho.name):
                r = subprocess.run(["bash", "-n", str(caminho)], capture_output=True, text=True, timeout=60)
                self.assertEqual(r.returncode, 0, r.stderr)

    @unittest.skipUnless(os.path.exists("/usr/bin/git"), "/usr/bin/git ausente (o script o chama por caminho absoluto)")
    def test_conferir_canais_host(self):
        # N2: sai 1 com SSH_AUTH_SOCK, BROWSER ou credential helper; 0 sem nenhum.
        with tempfile.TemporaryDirectory() as tmp:
            gitconfig = Path(tmp) / "gitconfig"
            gitconfig.write_text("", encoding="utf-8")
            base = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": tmp,
                    "GIT_CONFIG_GLOBAL": str(gitconfig), "GIT_CONFIG_NOSYSTEM": "1"}
            casos = [({}, 0), ({"SSH_AUTH_SOCK": ""}, 0), ({"SSH_AUTH_SOCK": "/x"}, 1), ({"BROWSER": "/bin/x"}, 1),
                     ({"GIT_ASKPASS": "", "VSCODE_GIT_IPC_HANDLE": ""}, 0), ({"GIT_ASKPASS": "/x/askpass.sh"}, 1),
                     ({"VSCODE_GIT_IPC_HANDLE": "/tmp/vscode-git.sock"}, 1)]
            for extra, esperado in casos:
                with self.subTest(extra=extra):
                    r = subprocess.run(["bash", str(CANAIS_REAL)], capture_output=True, text=True, timeout=60,
                                       env=dict(base, **extra), cwd=tmp)
                    self.assertEqual(r.returncode, esperado, r.stdout + r.stderr)
            gitconfig.write_text("[credential]\n\thelper = /host/helper\n", encoding="utf-8")
            r = subprocess.run(["bash", str(CANAIS_REAL)], capture_output=True, text=True, timeout=60,
                               env=base, cwd=tmp)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("credential helper", r.stderr)

    @unittest.skipUnless(shutil.which("shellcheck"), "shellcheck não instalado")
    def test_scripts_shellcheck(self):
        for caminho in (FIREWALL_REAL, CANAIS_REAL):
            with self.subTest(arquivo=caminho.name):
                r = subprocess.run(["shellcheck", str(caminho)], capture_output=True, text=True, timeout=60)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
