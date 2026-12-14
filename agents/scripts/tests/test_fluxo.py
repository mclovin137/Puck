"""fluxo.py com Git temporário, sem rede. A base `Repo` também serve a test_registrar_gate."""

import fcntl
import importlib.util
import json
import os
from pathlib import Path
import pty
import select
import stat
import subprocess
import sys
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1]
FLUXO = SCRIPTS / "fluxo.py"
GATE = SCRIPTS / "registrar-gate.py"
# `testes` falha enquanto o arquivo `verde` não existir.
TESTES = ["python3", "-c", "import os,sys; sys.exit(0 if os.path.exists('verde') else 1)"]


def carregar(nome, arquivo):
    spec = importlib.util.spec_from_file_location(nome, arquivo)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class Repo(unittest.TestCase):
    gates = {"versao_esquema": 1, "testes": {"argv": TESTES, "timeout_s": 30}, "extras": {},
             "revisores_criticos": ["neo"], "politica_classificacao": "politica.json", "checks": ["c0"]}
    bootstrap = False

    def setUp(self):
        temporario = tempfile.TemporaryDirectory()
        self.addCleanup(temporario.cleanup)
        self.tmp = Path(temporario.name).resolve()
        self.repo = self.tmp / "repo"
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.repo.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update({"HOME": str(self.tmp), "GIT_CONFIG_NOSYSTEM": "1",
                         "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"})
        self.git("init", "-q", "-b", "dev")
        self.git("config", "user.name", "Teste")
        self.git("config", "user.email", "teste@example.invalid")
        self.escrever(".gitignore", ".contexto/\n")
        if not self.bootstrap:
            self.configurar()
        self.base = self.commit("Base")
        self.git("update-ref", "refs/remotes/origin/dev", self.base)
        self.git("switch", "-qc", "feat/x")
        if self.bootstrap:
            self.configurar()
            self.commit("Config")

    def configurar(self, gates=None, politica=None):
        self.escrever(".puck/gates.json", json.dumps(gates or self.gates))
        self.escrever("politica.json", json.dumps(politica or {"regras": []}))

    def git(self, *args, cwd=None):
        return subprocess.run(["git", "-C", str(cwd or self.repo), *args], check=True, env=self.env,
                              capture_output=True, text=True).stdout.strip()

    def escrever(self, caminho, conteudo="x\n"):
        arquivo = self.repo / caminho
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(conteudo, encoding="utf-8")
        return arquivo

    def commit(self, mensagem="Mudança"):
        self.git("add", "-A")
        self.git("commit", "-qm", mensagem, "--allow-empty")
        return self.git("rev-parse", "HEAD")

    def rodar(self, script, *args, cwd=None):
        return subprocess.run([sys.executable, "-B", str(script), *args], cwd=cwd or self.repo, env=self.env,
                              capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)

    def fluxo(self, *args, codigo=0, cwd=None):
        r = self.rodar(FLUXO, *args, cwd=cwd)
        self.assertEqual(r.returncode, codigo, r.stdout + r.stderr)
        return r

    def gate(self, nome, *args, codigo=0, task="T-1"):
        r = self.rodar(GATE, "--task", task, nome, *args)
        self.assertEqual(r.returncode, codigo, r.stdout + r.stderr)
        return r

    def iniciar(self, fluxo="desenvolvimento", codigo=0, task="T-1"):
        return self.fluxo("iniciar", "--task", task, "--fluxo", fluxo, codigo=codigo)

    def arquivo_estado(self, task="T-1"):
        return self.repo / ".puck/estado" / f"{task}.json"

    def estado(self, task="T-1"):
        return json.loads(self.arquivo_estado(task).read_text(encoding="utf-8"))

    def avancar(self, *args, codigo=0):
        return self.fluxo("avancar", "--decisao", "segue", "--papel", "oraculo", *args, codigo=codigo)

    def plano(self, arquivos=("src/a.py", "verde")):
        self.escrever(".contexto/T-1-plano.json", json.dumps({
            "versao_esquema": 1, "task_id": "T-1", "objetivo": "o", "subtarefas": [
                {"id": "S1", "papel": "severino", "skill": "tdd-workflow", "depende_de": [],
                 "arquivos": list(arquivos), "pronto": "ok"}]}))

    def ate_implementar(self, arquivos=("src/a.py", "verde")):
        self.iniciar()
        self.plano(arquivos)
        self.gate("plano-valido")
        self.avancar()
        self.gate("testes-falham-antes")
        self.avancar()

    def implementado(self):
        self.ate_implementar()
        self.escrever("verde")
        self.escrever("src/a.py")
        return self.commit()

    def gh(self, head=None, state="OPEN", checks=("pass",), numero=7, rollup=None, ramo="dev"):
        """gh falso com a resposta de `pr view --json ...,statusCheckRollup` (formato do gh 2.46)."""
        formas = {"pass": ("COMPLETED", "SUCCESS"), "fail": ("COMPLETED", "FAILURE"),
                  "skipping": ("COMPLETED", "SKIPPED"), "pending": ("IN_PROGRESS", "")}
        if rollup is None:
            rollup = [{"__typename": "CheckRun", "name": f"c{n}", "status": formas[b][0],
                       "conclusion": formas[b][1]} for n, b in enumerate(checks)]
        dados = {"number": numero, "headRefOid": head or self.git("rev-parse", "HEAD"), "state": state,
                 "baseRefName": ramo, "statusCheckRollup": rollup}
        (self.bin / "gh.json").write_text(json.dumps(dados), encoding="utf-8")
        falso = self.bin / "gh"
        falso.write_text(
            "#!/usr/bin/env python3\n"
            "import json,sys,pathlib\n"
            "d=json.loads((pathlib.Path(__file__).parent/'gh.json').read_text())\n"
            "if sys.argv[1:3]!=['pr','view'] or '--json' not in sys.argv: sys.exit(1)\n"
            "campos=sys.argv[sys.argv.index('--json')+1].split(',')\n"
            "print(json.dumps({c:d[c] for c in campos}))\n", encoding="utf-8")
        falso.chmod(0o755)

    def ate_revisar(self):
        self.implementado()
        self.gate("testes-passam")
        self.gate("escopo-do-plano")
        self.avancar()
        self.gh()
        self.gate("ci-rapida")
        self.avancar()

    def parecer(self, agente="neo", bloqueantes="0", commit=None, task="T-1", texto=None):
        texto = texto if texto is not None else (
            f"Ficha: tarefa={task} agente={agente} modelo=x\nCommit: {commit or self.git('rev-parse', 'HEAD')}\n"
            f"Bloqueantes: {bloqueantes}\n")
        return self.escrever(f".contexto/relatorios/{agente}.md", texto)


class IniciarTest(Repo):
    def test_estado_permissoes_exclude_e_definicao(self):
        self.iniciar()
        estado = self.estado()
        self.assertEqual(
            (estado["status"], estado["etapa_atual"], estado["base"], estado["base_sha"], estado["gates_origem"],
             estado["branch"]), ("em_andamento", "refinar", "dev", self.base, "base", "feat/x"))
        self.assertEqual(estado["fluxo_def"]["nome"], "desenvolvimento")
        self.assertRegex(estado["fluxo_sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(stat.S_IMODE((self.repo / ".puck/estado").stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(self.arquivo_estado().stat().st_mode), 0o600)
        self.assertIn(".puck/estado/", (self.repo / ".git/info/exclude").read_text().splitlines())
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_estado_na_raiz_principal_a_partir_de_worktree(self):
        outra = self.tmp / "wt"
        self.git("worktree", "add", "-q", "-b", "feat/wt", str(outra), "dev")
        self.fluxo("iniciar", "--task", "T-2", "--fluxo", "desenvolvimento", cwd=outra)
        self.assertTrue(self.arquivo_estado("T-2").is_file())
        self.assertFalse((outra / ".puck/estado").exists())

    def test_symlink_recusado(self):
        fora = self.tmp / "fora"
        fora.mkdir()
        (self.repo / ".puck/estado").symlink_to(fora)
        self.iniciar(codigo=2)
        self.assertEqual(list(fora.iterdir()), [])
        (self.repo / ".puck/estado").unlink()
        self.iniciar()
        real = self.tmp / "copia.json"
        self.arquivo_estado().rename(real)
        self.arquivo_estado().symlink_to(real)
        self.fluxo("etapa-atual", codigo=2)

    def test_recusas(self):
        self.git("switch", "-q", "dev")
        self.iniciar(codigo=1)
        for nome in ("main", "master"):
            self.git("switch", "-qc", nome)
            self.iniciar(codigo=1)
        self.git("switch", "-q", "--detach")
        self.iniciar(codigo=1)
        self.git("switch", "-q", "feat/x")
        self.iniciar()
        self.iniciar(task="T-2", codigo=1)
        self.git("switch", "-qc", "feat/y")
        self.iniciar(codigo=1)  # id já usado: nada é sobrescrito
        self.assertEqual(self.estado()["branch"], "feat/x")
        self.iniciar(task="../x", codigo=2)
        self.iniciar(task="T-3", fluxo="inexistente", codigo=2)

    def test_base_invalida_ref_ausente_e_erro_do_git(self):
        self.fluxo("iniciar", "--task", "T-1", "--fluxo", "desenvolvimento", "--base", "feat/x", codigo=2)
        self.fluxo("iniciar", "--task", "T-1", "--fluxo", "desenvolvimento", "--base", "main", codigo=2)
        fora = self.tmp / "sem-git"
        fora.mkdir()
        self.fluxo("iniciar", "--task", "T-1", "--fluxo", "desenvolvimento", codigo=2, cwd=fora)
        # ref existente, objeto ilegível: erro do git, nunca bootstrap
        objeto = self.repo / ".git/objects" / self.base[:2] / self.base[2:]
        objeto.chmod(0o600)
        objeto.write_bytes(b"lixo")
        self.iniciar(codigo=2)
        self.assertFalse(self.arquivo_estado().exists())

    def test_gates_json_invalido(self):
        for ruim in ({**self.gates, "extra": 1}, {**self.gates, "testes": {"argv": "make", "timeout_s": 1}},
                     {**self.gates, "testes": {"argv": ["x"], "timeout_s": 3601}},
                     {**self.gates, "revisores_criticos": []}, {**self.gates, "checks": []},
                     {**self.gates, "checks": "c0"}, {k: v for k, v in self.gates.items() if k != "checks"}, {**self.gates, "revisores_criticos": ["severino"]},
                     {**self.gates, "extras": {"integrar": [{"id": "a", "argv": ["x"], "timeout_s": 1}]}},
                     {**self.gates, "extras": {"implementar": [{"id": "testes-passam", "argv": ["x"],
                                                                "timeout_s": 1}]}}):
            with self.subTest(ruim=ruim):
                self.git("switch", "-q", "dev")
                self.configurar(ruim)
                self.git("update-ref", "refs/remotes/origin/dev", self.commit())
                self.git("switch", "-qC", "feat/x")
                self.iniciar(codigo=2)

    def test_corrompido_ou_campo_inesperado_nao_sobrescreve(self):
        self.iniciar()
        bom = self.estado()
        for ruim in ("{", json.dumps({**bom, "extra": 1}), json.dumps({**bom, "status": "ok"}),
                     json.dumps({**bom, "fluxo_def": {**bom["fluxo_def"], "etapas": []}})):
            with self.subTest(ruim=ruim[:40]):
                self.arquivo_estado().write_text(ruim, encoding="utf-8")
                self.fluxo("etapa-atual", codigo=2)
                self.avancar(codigo=2)
                self.gate("plano-valido", codigo=2)
                self.iniciar(task="T-2", codigo=2)
                self.assertEqual(self.arquivo_estado().read_text(encoding="utf-8"), ruim)


class BootstrapTest(Repo):
    bootstrap = True

    def test_bootstrap_com_ref_existente_aparece_no_resumo(self):
        self.iniciar()
        self.assertEqual(self.estado()["gates_origem"], "bootstrap")
        self.assertIn("bootstrap", self.fluxo("resumo").stdout)

    def test_sem_ref_nao_ha_bootstrap(self):
        self.git("update-ref", "-d", "refs/remotes/origin/dev")
        self.iniciar(codigo=2)


class AvancarTest(Repo):
    def test_exige_decisao_e_papel(self):  # prova (c)
        self.iniciar()
        self.plano()
        self.gate("plano-valido")
        self.fluxo("avancar", "--papel", "oraculo", codigo=1)
        self.fluxo("avancar", "--decisao", "  ", "--papel", "oraculo", codigo=1)
        self.fluxo("avancar", "--decisao", "d", codigo=1)
        self.fluxo("avancar", "--decisao", "d", "--papel", "ninguem", codigo=1)
        self.assertEqual(self.estado()["etapa_atual"], "refinar")

    def test_exige_gate_ok_e_vinculo_atual(self):
        self.iniciar()
        self.avancar(codigo=1)
        self.plano()
        self.gate("plano-valido")
        self.plano(["outro"])
        self.avancar(codigo=1)  # plano mudou depois do gate
        self.gate("plano-valido")
        self.avancar()
        self.gate("testes-falham-antes")
        self.commit()
        self.avancar(codigo=1)  # HEAD mudou
        self.gate("testes-falham-antes")
        self.escrever("sujo")
        self.avancar(codigo=1)

    def test_lacunas_segredo_e_limites(self):
        self.iniciar()
        self.plano()
        self.gate("plano-valido")
        segredo = "ghp_" + "a" * 24
        for args in (("--motivo", segredo), ("--alternativa", segredo), ("--fonte", "AKIA" + "A" * 16),
                     ("--motivo", "a" * 501), ("--motivo", "a\x1bb"), ("--motivo", "a\nb"),
                     tuple(x for n in range(10) for x in ("--fonte", f"{n}" + "é" * 400))):
            with self.subTest(args=args[:2]):
                self.avancar(*args, codigo=1)
        self.assertNotIn(segredo, self.arquivo_estado().read_text())
        self.avancar()
        d = self.estado()["decisoes"][0]
        self.assertEqual((d["etapa"], d["motivo"], d["alternativas"]),
                         ("refinar", "motivo não registrado", ["alternativas não registradas"]))
        resumo = self.fluxo("resumo", "--formato", "md").stdout
        self.assertIn("segue", resumo)
        self.assertIn("motivo não registrado", resumo)
        self.assertLessEqual(len(resumo.splitlines()), 40)

    def test_nivel_do_plano(self):
        self.iniciar()
        self.plano(["src/a.py"])
        self.gate("plano-valido")
        self.avancar()
        self.assertEqual(self.estado()["nivel"], "normal")

    def test_caminho_sensivel_forca_critica(self):
        self.iniciar()
        self.plano(["AGENTS.md"])
        self.gate("plano-valido")
        self.avancar()
        self.assertEqual(self.estado()["nivel"], "critica")

    def test_segredos_em_paridade_com_contexto_tarefa(self):
        fluxo = carregar("fluxo_t", FLUXO)
        contexto = carregar("contexto_t", SCRIPTS / "contexto-tarefa.py")
        self.assertEqual([(p.pattern, p.flags) for p in fluxo.SEGREDOS],
                         [(p.pattern, p.flags) for p in contexto.SEGREDOS])

    def test_flock_serializa_escrita(self):
        self.iniciar()
        self.plano()
        self.gate("plano-valido")
        with open(self.repo / ".puck/estado/.lock", "r+") as trava:
            fcntl.flock(trava, fcntl.LOCK_EX)
            processo = subprocess.Popen(
                [sys.executable, "-B", str(FLUXO), "avancar", "--decisao", "d", "--papel", "oraculo"],
                cwd=self.repo, env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            with self.assertRaises(subprocess.TimeoutExpired):
                processo.wait(timeout=1.5)
            self.assertEqual(self.estado()["etapa_atual"], "refinar")
        self.assertEqual(processo.wait(timeout=30), 0)
        self.assertEqual(self.estado()["etapa_atual"], "testes")


class DecidirTest(Repo):
    def reprovar_tres(self):
        self.ate_implementar()
        for _ in range(3):
            self.gate("testes-passam", codigo=1)

    def com_tty(self, resposta, *args):
        pid, mestre = pty.fork()
        if pid == 0:
            os.chdir(self.repo)
            os.execve(sys.executable, [sys.executable, "-B", str(FLUXO), "decidir", *args], self.env)
        saida, enviado = b"", False
        while True:
            if not select.select([mestre], [], [], 30)[0]:
                os.kill(pid, 9)
                break
            try:
                parte = os.read(mestre, 1024)
            except OSError:
                break
            if not parte:
                break
            saida += parte
            if not enviado and b"confirmar" in saida:
                os.write(mestre, resposta.encode() + b"\n")
                enviado = True
        os.close(mestre)
        return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), saida.decode(errors="replace")

    def test_sem_tty_recusa(self):
        self.reprovar_tres()
        self.fluxo("decidir", "--conceder", "1", "--motivo", "m", codigo=1)
        self.fluxo("decidir", "--abandonar", "--motivo", "m", codigo=1)
        self.assertEqual(self.estado()["status"], "needs_decision")

    def test_conceder_soma_sem_zerar(self):
        self.reprovar_tres()
        self.assertEqual(self.com_tty("não", "--conceder", "1", "--motivo", "m")[0], 1)
        for invalido in ("0", "4"):
            self.assertEqual(self.com_tty("T-1", "--conceder", invalido, "--motivo", "m")[0], 2)
        codigo, saida = self.com_tty("T-1", "--conceder", "1", "--motivo", "dono liberou")
        self.assertEqual(codigo, 0, saida)
        estado = self.estado()
        self.assertEqual((estado["status"], estado["tentativas"]["implementar"]), ("em_andamento", 3))
        self.gate("testes-passam", codigo=1)
        self.assertEqual((self.estado()["status"], self.estado()["tentativas"]["implementar"]),
                         ("needs_decision", 4))

    def test_abandonar_e_so_em_needs_decision(self):
        self.iniciar()
        self.assertEqual(self.com_tty("T-1", "--abandonar", "--motivo", "m")[0], 1)
        self.plano()
        self.gate("plano-valido")
        self.avancar()
        self.gate("testes-falham-antes")
        self.avancar()
        for _ in range(3):
            self.gate("testes-passam", codigo=1)
        self.assertEqual(self.com_tty("T-1", "--abandonar", "--motivo", "m")[0], 0)
        self.assertEqual(self.estado()["status"], "abandonada")
        self.iniciar(task="T-2")


class ConcluirTest(Repo):
    def ate_integrar(self):
        self.ate_revisar()
        self.parecer()
        self.gate("parecer-sem-bloqueante", "--relatorio", ".contexto/relatorios/neo.md")
        self.avancar()

    def test_concluir_exige_integrar_e_merged(self):
        self.ate_revisar()
        self.fluxo("concluir", codigo=1)
        self.parecer()
        self.gate("parecer-sem-bloqueante", "--relatorio", ".contexto/relatorios/neo.md")
        self.avancar()
        self.avancar(codigo=1)  # integrar sai só por concluir
        self.fluxo("concluir", codigo=1)  # OPEN
        self.gh(head="0" * 40, state="MERGED")
        self.fluxo("concluir", codigo=1)  # outro head
        self.gh(state="MERGED", ramo="main")
        self.fluxo("concluir", codigo=1)  # outra base
        self.gh(state="MERGED")
        self.git("switch", "-q", "dev")
        self.fluxo("concluir", "--task", "T-1")
        self.assertEqual(self.estado()["status"], "concluida")
        resumo = self.fluxo("resumo", "--task", "T-1").stdout
        for etapa in ("refinar", "testes", "implementar", "entregar", "revisar"):
            self.assertIn(etapa, resumo)
        self.assertLessEqual(len(resumo.splitlines()), 40)

    def test_commit_apos_ci_nao_avanca_de_revisar(self):
        self.ate_revisar()
        self.escrever("src/a.py", "y\n")
        self.commit()
        self.parecer()
        self.gate("parecer-sem-bloqueante", "--relatorio", ".contexto/relatorios/neo.md")
        self.avancar(codigo=1)  # gates de árvore e ci-rapida são do commit anterior
        self.gate("testes-passam")
        self.gate("escopo-do-plano")
        self.avancar(codigo=1)
        self.gh()
        self.gate("ci-rapida")
        self.avancar()


class ValidarFluxosTest(unittest.TestCase):
    def setUp(self):
        self.f = carregar("fluxo_v", FLUXO)
        self.bom = json.loads((SCRIPTS.parent / "fluxos/desenvolvimento.json").read_text(encoding="utf-8"))

    def test_fluxos_do_repositorio_validos(self):
        r = subprocess.run([sys.executable, "-B", str(FLUXO), "validar-fluxos"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_todos_os_fluxos_mantem_as_garantias(self):
        definicoes = self.f.definicoes()
        self.assertEqual(set(definicoes), {"arquitetura", "correcao-rapida", "desenvolvimento", "descoberta",
                                            "planejamento", "estabilizacao"})
        for nome, definicao in definicoes.items():
            with self.subTest(nome):
                etapas = definicao["etapas"]
                autores = [e["papel"] for e in etapas if e.get("autor")]
                self.assertEqual((len(autores), etapas[-1]["id"]), (1, "integrar"))
                gates = {g: e for e in etapas for g in e["gates"]}
                self.assertLessEqual({"ci-rapida", "parecer-sem-bloqueante"}, set(gates))
                self.assertNotIn(autores[0], gates["parecer-sem-bloqueante"]["papeis"])

    def test_negativos(self):
        def mudar(funcao):
            copia = json.loads(json.dumps(self.bom))
            funcao(copia, copia["etapas"])
            with self.assertRaises(self.f.ErroFluxo):
                self.f.validar_fluxo(copia, "desenvolvimento")
        mudar(lambda d, e: d.update(extra=1))
        mudar(lambda d, e: e[0].update(extra=1))
        mudar(lambda d, e: e[1].update(id="refinar"))
        mudar(lambda d, e: e[1].update(gates=["inventado"]))
        mudar(lambda d, e: e[1].update(gates=["testes-passam"]))  # gate em duas etapas
        mudar(lambda d, e: e[2].update(tentativas=6))
        mudar(lambda d, e: e[2].update(tentativas=0))
        mudar(lambda d, e: e[2].pop("autor"))
        mudar(lambda d, e: e[1].update(autor=True))
        mudar(lambda d, e: e[1].update(papel="hacker"))
        mudar(lambda d, e: e[4].update(papeis=["severino"]))
        mudar(lambda d, e: e[3].update(permite=["tag"]))
        mudar(lambda d, e: e.pop())


class FluxoArquiteturaTest(Repo):
    """v1.9.0 D5: fluxo `arquitetura` com gates `fronteiras` e `adr-aceito`."""

    ETAPAS = [
        {"id": "desenhar", "papel": "yoda", "skill": "gerar-hld", "gates": ["fronteiras"], "tentativas": 3,
         "autor": True},
        {"id": "entregar", "papel": "oraculo", "skill": "entregar-tarefa", "gates": ["ci-rapida"],
         "permite": ["push", "pr-create"]},
        {"id": "revisar", "papeis": ["neo", "mcqueen", "patrick-jane"], "gates": ["parecer-sem-bloqueante"],
         "permite": ["push", "pr-create"]},
        {"id": "aceitar", "papel": "oraculo", "skill": "gerar-adr", "gates": ["adr-aceito"]},
        {"id": "integrar", "papel": "oraculo", "gates": [], "permite": ["push", "pr-create", "pr-merge"]}]

    def test_definicao_valida_e_listada(self):
        r = subprocess.run([sys.executable, "-B", str(FLUXO), "validar-fluxos"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("arquitetura", r.stdout.partition(":")[2].strip().split(", "))
        modulo = carregar("fluxo_arq_def", FLUXO)
        definicao = modulo.definicoes()["arquitetura"]
        self.assertEqual((definicao["versao_esquema"], definicao["nome"]), (1, "arquitetura"))
        self.assertEqual(definicao["etapas"], self.ETAPAS)
        self.assertEqual((modulo.CATALOGO["fronteiras"], modulo.CATALOGO["adr-aceito"]), ("arvore", "arvore"))

    def test_iniciar_com_o_gates_padrao(self):
        self.iniciar("arquitetura")
        estado = self.estado()
        self.assertEqual((estado["fluxo_def"]["nome"], estado["etapa_atual"]), ("arquitetura", "desenhar"))


class FluxoArquiteturaRevisoresTest(Repo):
    gates = {**Repo.gates, "revisores_criticos": ["neo", "mcqueen", "patrick-jane"]}

    def test_iniciar_com_os_revisores_criticos(self):
        self.iniciar("arquitetura")
        self.assertEqual(self.estado()["etapa_atual"], "desenhar")


class FluxoArquiteturaRevisorForaTest(Repo):
    gates = {**Repo.gates, "revisores_criticos": ["neo", "yoda"]}

    def test_revisor_critico_fora_da_revisao_recusa(self):
        r = self.rodar(FLUXO, "iniciar", "--task", "T-1", "--fluxo", "arquitetura")
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("revisor crítico fora dos papéis da revisão", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
