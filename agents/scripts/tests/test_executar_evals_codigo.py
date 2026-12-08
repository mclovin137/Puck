"""Contrato da CLI de evals de código comum com cliente e Docker simulados."""
import json
import os
from pathlib import Path
import importlib.util
import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "executar-evals-codigo.py"
IMAGEM = "sha256:" + "a" * 64
SEGREDO = "segredo-sintetico-NAO-PODE-SAIR"
ESPERADO = "resultado-oculto-NAO-PODE-SAIR"
ENTRADA_OCULTA = {"valor": "entrada-externa-canario"}
LIMITE_ARQUIVOS_FIXTURE = 32
LIMITE_BYTES_POR_ARQUIVO = 1024 * 1024


CLIENTE = r'''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
pedido = json.load(sys.stdin)
with Path(__LOG_CLIENTE__).open("a", encoding="utf-8") as f:
    f.write(json.dumps({"pedido": pedido, "args": sys.argv[1:],
                        "segredo": os.environ.get("EVAL_TEST_SEGREDO")}) + "\n")
print(json.dumps({"arquivos": {"solution.py": "def solve(x): return x + 1\n"}}))
'''


def docker_falso(log, saidas, *, codigo=0, falhar="", flood="", hang="", volumes=None):
    """Cria uma CLI Docker que registra a fronteira e simula o processo isolado."""
    caminho = repr(str(log))
    respostas = repr(saidas)
    conteudo = f'''#!/usr/bin/env python3
import json, os, sys
import time
from pathlib import Path
argv = sys.argv[1:]
dados = sys.stdin.read()
mount = next((argv[i + 1] for i, arg in enumerate(argv[:-1]) if arg == "--mount"), "")
campos = dict(item.split("=", 1) for item in mount.split(",") if "=" in item)
fonte = Path(campos.get("source", "/nao-montado"))
solution = (fonte / "solution.py").read_text(encoding="utf-8") if fonte.is_dir() else ""
with Path({caminho}).open("a", encoding="utf-8") as f:
    f.write(json.dumps({{"args": argv, "stdin": dados,
                       "solution": solution,
                       "segredo": os.environ.get("EVAL_TEST_SEGREDO")}}) + "\\n")
if argv and argv[0] == "image":
    print(json.dumps([{{"Config":{{"Volumes":json.loads(__VOLUMES__)}}}}]))
    sys.exit(0)
if argv and argv[0] == "rm":
    sys.exit(0)
if argv and argv[0] == "run":
    if {flood!r} == "stdout":
        sys.stdout.write("x" * (1024 * 1024 + 1))
        sys.exit(0)
    if {flood!r} == "stderr":
        sys.stderr.write("x" * (1024 * 1024 + 1))
        sys.exit(0)
    if {hang!r}:
        time.sleep(5)
    rodada = sum(1 for linha in Path({caminho}).read_text().splitlines()
                 if json.loads(linha)["args"][0] == "run")
    print(json.dumps({respostas}[rodada - 1]))
    sys.exit({codigo})
sys.exit(2)
'''
    conteudo = conteudo.replace("__VOLUMES__", repr(json.dumps(volumes)))
    if falhar:
        conteudo = conteudo.replace('if argv and argv[0] == "run":',
                                    f'if argv and argv[0] == "run":\n    sys.exit({falhar})\nif argv and argv[0] == "run":')
    return conteudo


class ExecutorEvalsCodigoTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="eval-codigo-")
        self.addCleanup(self.temp.cleanup)
        self.raiz = Path(self.temp.name)
        self.fixture = self.raiz / "fixture"
        self.fixture.mkdir()
        self.workspace = self.raiz / "workspace"
        self.workspace.mkdir()
        self.fixture_publica = {
            "versao_esquema": 1,
            "tarefa": "Implemente solve(x), que retorna x + 1.",
            "arquivos": ["README.md", "solution.py"],
            "editaveis": ["solution.py"],
        }
        (self.fixture / "README.md").write_text("Exemplo publico.\n", encoding="utf-8")
        (self.fixture / "solution.py").write_text("def solve(x): return x\n", encoding="utf-8")
        self.fixture_json = self.fixture / "fixture.json"
        self.aceite = self.raiz / "aceite-externo.json"
        self.aceite_obj = {
            "versao_esquema": 1,
            "casos": [{"entrada": ENTRADA_OCULTA, "esperado": {"resultado": ESPERADO}}],
        }
        self.escrever_fixture()
        self.escrever_aceite()
        self.log_cliente = self.raiz / "cliente.jsonl"
        self.log_docker = self.raiz / "docker.jsonl"
        self.cliente = self.raiz / "cliente-falso"
        self.cliente.write_text(CLIENTE.replace("__LOG_CLIENTE__", repr(str(self.log_cliente))), encoding="utf-8")
        self.cliente.chmod(0o700)
        self.docker = self.raiz / "docker-falso"
        self.escrever_docker([{"resultado": ESPERADO}, {"resultado": ESPERADO}])

    def escrever_fixture(self):
        self.fixture_json.write_text(json.dumps(self.fixture_publica), encoding="utf-8")

    def escrever_aceite(self):
        self.aceite.write_text(json.dumps(self.aceite_obj), encoding="utf-8")

    def escrever_docker(self, saidas, *, codigo=0, falhar="", flood="", hang="", volumes=None):
        self.docker.write_text(docker_falso(self.log_docker, saidas, codigo=codigo, falhar=falhar,
                                           flood=flood, hang=hang, volumes=volumes),
                               encoding="utf-8")
        self.docker.chmod(0o700)

    def executar(self, *args, max_chamadas="2", rodadas="2", segredo=True, tmpdir=None):
        ambiente = os.environ | {"PATH": f"{self.raiz}{os.pathsep}{os.environ['PATH']}",
                                 "TMPDIR": str(tmpdir or self.workspace)}
        if segredo:
            ambiente["EVAL_TEST_SEGREDO"] = SEGREDO
        comando = [sys.executable, "-IB", str(SCRIPT), "--fixture", str(self.fixture),
                   "--aceite", str(self.aceite), "--cliente", str(self.cliente), "--docker",
                   str(self.docker), "--imagem", IMAGEM, "--rodadas", rodadas]
        if max_chamadas is not None:
            comando.extend(("--max-chamadas", str(max_chamadas)))
        comando.extend(("--executar", *args))
        return subprocess.run(comando, cwd=self.raiz, env=ambiente, capture_output=True,
                              text=True, timeout=20)

    def linhas(self, caminho):
        return [json.loads(linha) for linha in caminho.read_text(encoding="utf-8").splitlines()]

    def assert_incompleto(self, processo):
        self.assertEqual(processo.returncode, 2, processo.stderr)
        self.assertTrue(processo.stdout.strip(), processo.stderr)
        relatorio = json.loads(processo.stdout)
        self.assertEqual(relatorio["resultado"], "incompleto")

    def assert_cli_recusa(self, processo, *termos):
        self.assertEqual(processo.returncode, 2, processo.stderr)
        if processo.stdout.strip():
            self.assertEqual(json.loads(processo.stdout)["resultado"], "incompleto")
        else:
            self.assertTrue(any(termo in processo.stderr.lower() for termo in termos), processo.stderr)

    def test_duas_rodadas_aplicam_edicao_em_copia_e_aceite_fica_externo(self):
        processo = self.executar()
        self.assertEqual(processo.returncode, 0, processo.stderr)
        relatorio = json.loads(processo.stdout)
        self.assertEqual(relatorio["rodadas"], 2)
        self.assertEqual(relatorio["resultado"], "aprovado")
        chamadas = self.linhas(self.log_cliente)
        self.assertEqual(len(chamadas), 2)
        for chamada in chamadas:
            pedido = chamada["pedido"]
            self.assertEqual(set(pedido), {"tarefa", "arquivos"})
            self.assertEqual(pedido["tarefa"], self.fixture_publica["tarefa"])
            self.assertEqual(set(pedido["arquivos"]), {"README.md", "solution.py"})
            self.assertNotIn(ESPERADO, json.dumps(pedido))
            self.assertNotIn("aceite-externo", json.dumps(pedido))
            self.assertNotIn(str(self.aceite), json.dumps(chamada["args"]))
            self.assertIsNone(chamada["segredo"])
        execucoes = [registro for registro in self.linhas(self.log_docker)
                     if registro["args"][0] == "run"]
        self.assertEqual(len(execucoes), 2)
        for execucao in execucoes:
            args = execucao["args"]
            self.assertIn("--network=none", args)
            self.assertIn("--interactive", args)
            self.assertIn("--pull=never", args)
            self.assertIn("--read-only", args)
            self.assertIn("--cap-drop=ALL", args)
            self.assertIn("--user=65532:65532", args)
            self.assertIn(IMAGEM, args)
            self.assertIn("--name", args)
            self.assertFalse(any(arg.startswith("--env") for arg in args))
            self.assertNotIn(ESPERADO, " ".join(args))
            mounts = [args[indice + 1] for indice, arg in enumerate(args[:-1]) if arg == "--mount"]
            self.assertEqual(len(mounts), 1)
            self.assertIn("readonly", mounts[0])
            self.assertNotIn(str(self.aceite), mounts[0])
            self.assertIn(ENTRADA_OCULTA["valor"], execucao["stdin"])
            self.assertNotIn(ESPERADO, execucao["stdin"])
            self.assertIsNone(execucao["segredo"])
            campos_mount = dict(campo.split("=", 1) for campo in mounts[0].split(",") if "=" in campo)
            self.assertEqual(Path(campos_mount["source"]).parent, self.workspace)
            self.assertNotEqual(Path(campos_mount["source"]), self.fixture)
            self.assertEqual(execucao["solution"], "def solve(x): return x + 1\n")
        nomes = [execucao["args"][execucao["args"].index("--name") + 1] for execucao in execucoes]
        self.assertEqual(len(set(nomes)), 2)
        remocoes = [registro["args"] for registro in self.linhas(self.log_docker)
                    if registro["args"][0] == "rm"]
        self.assertEqual(len(remocoes), 2)
        for remocao, nome in zip(remocoes, nomes):
            self.assertIn("--force", remocao)
            self.assertIn("--volumes", remocao)
            self.assertEqual(remocao[-1], nome)
        self.assertEqual((self.fixture / "solution.py").read_text(encoding="utf-8"),
                         "def solve(x): return x\n")
        self.assertEqual(list(self.workspace.iterdir()), [])

    def test_codigo_zero_do_candidato_sem_saida_aceita_reprova(self):
        self.escrever_docker([{"resultado": "errado"}, {"resultado": "errado"}], codigo=0)
        processo = self.executar()
        self.assertEqual(processo.returncode, 1, processo.stderr)
        self.assertEqual(json.loads(processo.stdout)["resultado"], "reprovado")

    def test_comparacao_json_nao_confunde_booleano_com_numero_e_aceita_numero_equivalente(self):
        self.aceite_obj["casos"][0]["esperado"] = {"resultado": {"itens": [1, {"valor": 0}]}}
        self.escrever_aceite()
        self.escrever_docker([{"resultado": {"itens": [True, {"valor": False}]}},
                              {"resultado": {"itens": [True, {"valor": False}]}}])
        processo = self.executar()
        self.assertEqual(processo.returncode, 1, processo.stderr)
        self.assertEqual(json.loads(processo.stdout)["resultado"], "reprovado")

        self.aceite_obj["casos"][0]["esperado"] = {"resultado": 42}
        self.escrever_aceite()
        self.escrever_docker([{"resultado": 42.0}, {"resultado": 42.0}])
        self.log_docker.unlink(missing_ok=True)
        processo = self.executar()
        self.assertEqual(processo.returncode, 0, processo.stderr)

    def test_aceite_dentro_da_fixture_ou_hardlink_e_recusado_antes_do_cliente(self):
        interno = self.fixture / "aceite.json"
        interno.write_text(self.aceite.read_text(encoding="utf-8"), encoding="utf-8")
        self.fixture_publica["arquivos"].append("aceite.json")
        self.escrever_fixture()

        processo = self.executar("--aceite", str(interno))
        self.assert_incompleto(processo)
        self.assertFalse(self.log_cliente.exists())
        self.assertFalse(self.log_docker.exists())

        hardlink = self.raiz / "aceite-hardlink.json"
        os.link(interno, hardlink)
        processo = self.executar("--aceite", str(hardlink))
        self.assert_incompleto(processo)
        self.assertFalse(self.log_cliente.exists())
        self.assertFalse(self.log_docker.exists())

    def test_tmpdir_incompativel_com_csv_e_recusado_antes_do_cliente_e_docker(self):
        com_virgula = self.raiz / "workspace,quebrado"
        com_aspas = self.raiz / 'workspace"quebrado'
        com_virgula.mkdir()
        com_aspas.mkdir()
        alias = self.raiz / "alias"
        alias.symlink_to(com_virgula, target_is_directory=True)
        for tmpdir in (com_virgula, com_aspas, alias):
            with self.subTest(tmpdir=tmpdir.name):
                processo = self.executar(tmpdir=tmpdir)
                self.assert_incompleto(processo)
                self.assertFalse(self.log_cliente.exists())
                self.assertFalse(self.log_docker.exists())

    def test_aceite_declarativo_externo_compara_entrada_e_saida(self):
        self.escrever_docker([{"resultado": "parcial"}, {"resultado": ESPERADO}])
        processo = self.executar()
        self.assertEqual(processo.returncode, 0, processo.stderr)
        resultado = json.loads(processo.stdout)
        self.assertEqual(resultado["rodadas"], 2)
        self.assertEqual(resultado["resultado"], "aprovado")
        for chamada in self.linhas(self.log_cliente):
            self.assertNotIn(ENTRADA_OCULTA["valor"], json.dumps(chamada["pedido"]))

    def test_entrada_json_null_e_preservada_e_imagem_com_volume_e_rejeitada(self):
        self.aceite_obj["casos"] = [{"entrada": None, "esperado": {"resultado": ESPERADO}}]
        self.escrever_aceite()
        processo = self.executar()
        self.assertEqual(processo.returncode, 0, processo.stderr)
        execucoes = [registro for registro in self.linhas(self.log_docker)
                     if registro["args"][0] == "run"]
        self.assertEqual(json.loads(execucoes[0]["stdin"]), None)

        self.log_cliente.unlink(missing_ok=True)
        self.log_docker.unlink(missing_ok=True)
        self.escrever_docker([{"resultado": ESPERADO}], volumes={"/dados": {}})
        processo = self.executar()
        self.assert_incompleto(processo)
        self.assertFalse(any(registro["args"][0] == "run" for registro in self.linhas(self.log_docker)))

    def test_max_chamadas_explicito_e_suficiente_sem_chamar_cliente(self):
        processo = self.executar(max_chamadas="1")
        self.assert_cli_recusa(processo, "max-chamadas")
        self.assertFalse(self.log_cliente.exists())
        processo = self.executar(max_chamadas=None)
        self.assert_cli_recusa(processo, "max-chamadas")
        self.assertFalse(self.log_cliente.exists())
        processo = self.executar(max_chamadas="2", rodadas="1")
        self.assert_cli_recusa(processo, "max-chamadas")
        self.assertFalse(self.log_cliente.exists())

    def test_rejeita_fixture_com_travessia_link_ou_metadado(self):
        fixture_original = dict(self.fixture_publica)
        for editaveis, arquivos, use_link in (
            (["../fora.py"], ["README.md", "solution.py"], False),
            (["solution.py"], ["README.md", "solution.py", "../fora.py"], False),
            (["solution.py"], ["README.md", "solution.py", ".git/config"], False),
            (["solution.py"], ["README.md", "solution.py"], True),
        ):
            with self.subTest(editaveis=editaveis, arquivos=arquivos, use_link=use_link):
                self.fixture_publica = dict(fixture_original)
                self.fixture_publica["editaveis"] = editaveis
                self.fixture_publica["arquivos"] = arquivos
                solution = self.fixture / "solution.py"
                if solution.is_symlink():
                    solution.unlink()
                    solution.write_text("def solve(x): return x\n", encoding="utf-8")
                if use_link:
                    link = self.raiz / "fora.py"
                    link.write_text("segredo", encoding="utf-8")
                    solution.unlink()
                    solution.symlink_to(link)
                if ".git/config" in arquivos:
                    (self.fixture / ".git").mkdir(exist_ok=True)
                    (self.fixture / ".git/config").write_text("metadados", encoding="utf-8")
                self.escrever_fixture()
                processo = self.executar()
                self.assert_cli_recusa(processo, "fixture", "arquivo", "link", "metadado")
                self.assertFalse(self.log_cliente.exists())
                self.assertFalse(self.log_docker.exists())
                shutil.rmtree(self.fixture / ".git", ignore_errors=True)

    def test_fixture_tem_limites_de_arquivos_e_tamanho(self):
        conteudo_original = (self.fixture / "solution.py").read_text(encoding="utf-8")
        self.fixture_publica["arquivos"] = ["README.md", "solution.py"] + [
            f"extra-{indice:02}.txt" for indice in range(LIMITE_ARQUIVOS_FIXTURE)
        ]
        for indice in range(LIMITE_ARQUIVOS_FIXTURE):
            (self.fixture / f"extra-{indice:02}.txt").write_text("x", encoding="utf-8")
        self.escrever_fixture()
        processo = self.executar()
        self.assert_cli_recusa(processo, "fixture", "limite", "arquivos")
        self.assertFalse(self.log_cliente.exists())
        self.assertFalse(self.log_docker.exists())
        for caminho in self.fixture.glob("extra-*.txt"):
            caminho.unlink()

        self.fixture_publica["arquivos"] = ["README.md", "solution.py"]
        (self.fixture / "solution.py").write_bytes(b"x" * (LIMITE_BYTES_POR_ARQUIVO + 1))
        self.escrever_fixture()
        processo = self.executar()
        self.assert_cli_recusa(processo, "fixture", "limite", "tamanho", "arquivo")
        self.assertFalse(self.log_cliente.exists())
        self.assertFalse(self.log_docker.exists())
        (self.fixture / "solution.py").write_text(conteudo_original, encoding="utf-8")

        self.aceite.write_bytes(b"{" * (8 * 1024 * 1024 + 1))
        processo = self.executar()
        self.assert_cli_recusa(processo, "aceite", "limite", "tamanho")
        self.assertFalse(self.log_cliente.exists())
        self.assertFalse(self.log_docker.exists())

    def test_resposta_nao_edita_arquivo_fora_da_allowlist(self):
        resposta = '{"arquivos":{"solution.py":"def solve(x): return x + 1\\n",' \
                   '"README.md":"alterado\\n"}}'
        self.cliente.write_text("#!/usr/bin/env python3\nprint(" + repr(resposta) + ")\n", encoding="utf-8")
        self.cliente.chmod(0o700)
        processo = self.executar()
        self.assert_incompleto(processo)
        self.assertFalse(self.log_docker.exists())
        self.assertEqual((self.fixture / "README.md").read_text(encoding="utf-8"), "Exemplo publico.\n")
        self.assertEqual(list(self.workspace.iterdir()), [])

    def test_cliente_malformado_docker_com_erro_e_aceite_malformado_nao_aprovam_e_limpam(self):
        self.cliente.write_text("#!/usr/bin/env python3\nprint('{malformado')\n", encoding="utf-8")
        self.cliente.chmod(0o700)
        processo = self.executar()
        self.assert_incompleto(processo)
        self.assertEqual(list(self.workspace.iterdir()), [])

        self.cliente.write_text(CLIENTE.replace("__LOG_CLIENTE__", repr(str(self.log_cliente))), encoding="utf-8")
        self.cliente.chmod(0o700)
        self.escrever_docker([{"resultado": ESPERADO}, {"resultado": ESPERADO}], falhar="7")
        processo = self.executar()
        self.assert_incompleto(processo)
        self.assertEqual(list(self.workspace.iterdir()), [])

        self.escrever_docker([{"resultado": ESPERADO}, {"resultado": ESPERADO}])
        self.log_cliente.unlink(missing_ok=True)
        self.log_docker.unlink(missing_ok=True)
        self.aceite.write_text("{malformado", encoding="utf-8")
        processo = self.executar()
        self.assert_incompleto(processo)
        self.assertFalse(self.log_cliente.exists())
        self.assertFalse(self.log_docker.exists())
        self.assertEqual(list(self.workspace.iterdir()), [])

    def test_cliente_e_container_limitam_stdout_e_stderr_sem_captura_ilimitada(self):
        for fluxo in ("stdout", "stderr"):
            with self.subTest(fronteira="cliente", fluxo=fluxo):
                self.log_cliente.unlink(missing_ok=True)
                self.log_docker.unlink(missing_ok=True)
                self.cliente.write_text(
                    "#!/usr/bin/env python3\nimport sys\nsys." + fluxo + ".write('x' * (1024 * 1024 + 1))\n",
                    encoding="utf-8")
                self.cliente.chmod(0o700)
                processo = self.executar()
                self.assert_incompleto(processo)
                self.assertFalse(self.log_docker.exists())

            with self.subTest(fronteira="container", fluxo=fluxo):
                self.cliente.write_text(
                    CLIENTE.replace("__LOG_CLIENTE__", repr(str(self.log_cliente))), encoding="utf-8")
                self.cliente.chmod(0o700)
                self.log_cliente.unlink(missing_ok=True)
                self.log_docker.unlink(missing_ok=True)
                self.escrever_docker([{"resultado": ESPERADO}], flood=fluxo)
                processo = self.executar()
                self.assert_incompleto(processo)
                chamadas = self.linhas(self.log_docker)
                self.assertTrue(any(registro["args"][0] == "rm" for registro in chamadas))
                self.assertEqual(list(self.workspace.iterdir()), [])

    def test_timeout_docker_remove_container_nomeado(self):
        self.escrever_docker([{"resultado": ESPERADO}], hang="sim")
        spec = importlib.util.spec_from_file_location("executor_evals_codigo", SCRIPT)
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        argumentos = ["--fixture", str(self.fixture), "--aceite", str(self.aceite),
                      "--cliente", str(self.cliente), "--docker", str(self.docker),
                      "--imagem", IMAGEM, "--rodadas", "2", "--max-chamadas", "2", "--executar"]
        with patch.dict(os.environ, {"TMPDIR": str(self.workspace)}), \
                patch.object(modulo, "TIMEOUT_DOCKER", 0.2), redirect_stdout(io.StringIO()) as saida:
            codigo = modulo.cli(argumentos)
        self.assertEqual(codigo, 2)
        self.assertEqual(json.loads(saida.getvalue())["resultado"], "incompleto")
        registros = self.linhas(self.log_docker)
        execucao = next(registro["args"] for registro in registros if registro["args"][0] == "run")
        remocao = next(registro["args"] for registro in registros if registro["args"][0] == "rm")
        self.assertEqual(remocao[-1], execucao[execucao.index("--name") + 1])
        self.assertEqual(list(self.workspace.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
