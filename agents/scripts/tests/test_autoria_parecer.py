"""Contrato de autoria vinculada ao parecer no gate do fluxo."""

import hashlib
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fluxo as base  # noqa: E402

SCRIPTS = Path(__file__).resolve().parents[1]
HOOK = SCRIPTS.parent / "hooks" / "registrar-autoria-parecer.py"


class AutoriaParecerTest(base.Repo):
    gates = {**base.Repo.gates, "autoria_parecer": True}

    def setUp(self):
        super().setUp()
        instalados = self.tmp / ".agents"
        shutil.copytree(SCRIPTS, instalados / "scripts")
        shutil.copytree(SCRIPTS.parent / "fluxos", instalados / "fluxos")
        shutil.copytree(SCRIPTS.parent / "hooks", instalados / "hooks")

    def run_hook(self, payload):
        return subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload), text=True,
                              capture_output=True, cwd=self.repo, env=self.env, timeout=5)

    def relatorio(self, corpo):
        digest = hashlib.sha256(corpo.encode("utf-8")).hexdigest()
        return f"{corpo}\nAutoria-SHA256: {digest}\n"

    def corpo(self, *, tarefa="T-1", agente="neo", commit=None):
        head = commit or self.git("rev-parse", "HEAD")
        return f"Ficha: tarefa={tarefa} agente={agente} modelo=x\nCommit: {head}\nBloqueantes: 0"

    def hook_parecer(self, *, agente="neo", tarefa="T-1", sessao="sessao-t3", agent_id="agent-t3",
                     corpo=None, cwd=None):
        comum = {"cwd": str(cwd or self.repo), "session_id": sessao, "agent_id": agent_id,
                 "agent_type": agente, "transcript_path": str(self.tmp / "main.jsonl")}
        inicio = self.run_hook({**comum, "hook_event_name": "SubagentStart"})
        self.assertEqual(inicio.returncode, 0, inicio.stderr)
        mensagem = corpo if corpo is not None else self.corpo(tarefa=tarefa, agente=agente)
        fim = self.run_hook({**comum, "hook_event_name": "SubagentStop", "stop_hook_active": False,
                             "agent_transcript_path": str(self.tmp / "subagents" / f"{agent_id}.jsonl"),
                             "last_assistant_message": mensagem})
        self.assertEqual(fim.returncode, 0, fim.stderr)
        return mensagem

    def gate_parecer(self, texto, codigo=0, agente="neo"):
        self.escrever(f".contexto/relatorios/{agente}.md", texto)
        return self.gate("parecer-sem-bloqueante", "--relatorio",
                         f".contexto/relatorios/{agente}.md", codigo=codigo)

    def test_gate_estrito_aceita_corpo_assinado_pelo_hook_subagent_stop(self):
        self.ate_revisar()
        corpo = self.corpo()
        contexto = subprocess.run([sys.executable, str(self.tmp / ".agents/scripts/fluxo.py"),
                                   "autoria-contexto", "--task", "T-1"], cwd=self.repo,
                                  capture_output=True, text=True, env=self.env, timeout=5)
        self.assertEqual(contexto.returncode, 0, contexto.stdout + contexto.stderr)
        self.hook_parecer(corpo=corpo)

        recibos = list((self.repo / ".puck/estado/autoria-parecer/recibos").glob("*.json"))
        self.assertEqual(len(recibos), 1)
        registro = json.loads(recibos[0].read_text(encoding="utf-8"))
        self.assertEqual(set(registro), {"task_id", "agent_type", "head", "sha256"})
        self.assertNotIn(corpo, recibos[0].read_text(encoding="utf-8"))
        self.assertEqual(recibos[0].stat().st_mode & 0o777, 0o600)
        self.assertEqual(recibos[0].parent.stat().st_mode & 0o777, 0o700)

        self.gate_parecer(self.relatorio(corpo))

    def test_gate_estrito_recusa_relatorio_sem_recibo_mesmo_com_hash_sintatico(self):
        self.ate_revisar()
        corpo = self.corpo()

        self.gate_parecer(self.relatorio(corpo), codigo=2)

    def test_gate_estrito_recusa_relatorio_sem_hash(self):
        self.ate_revisar()
        self.gate_parecer(self.corpo() + "\n", codigo=2)

    def test_gate_estrito_recusa_hash_sintatico_incorreto(self):
        self.ate_revisar()
        corpo = self.corpo()
        self.hook_parecer(corpo=corpo)
        self.gate_parecer(corpo + "\nAutoria-SHA256: " + "0" * 64 + "\n", codigo=2)

    def test_gate_estrito_recusa_corpo_alterado_depois_do_stop(self):
        self.ate_revisar()
        original = self.corpo()
        self.hook_parecer(corpo=original)
        alterado = original.replace("Bloqueantes: 0", "Bloqueantes: 1")

        # Mantém o recibo original: o gate deve detectar que corpo e autoria divergiram.
        relatorio = f"{alterado}\nAutoria-SHA256: {hashlib.sha256(original.encode('utf-8')).hexdigest()}\n"
        self.gate_parecer(relatorio, codigo=2)

    def test_recibo_de_outro_papel_nao_autoriza_neo(self):
        self.ate_revisar()
        corpo = self.corpo()
        self.hook_parecer(agente="patrick-jane", corpo=corpo)

        self.gate_parecer(self.relatorio(corpo), codigo=2)

    def test_recibo_de_outra_tarefa_nao_autoriza_parecer(self):
        self.ate_revisar()
        corpo = self.corpo(tarefa="T-2")
        self.hook_parecer(tarefa="T-2", corpo=corpo)

        self.gate_parecer(self.relatorio(corpo), codigo=2)

    def test_recibo_de_outro_commit_nao_autoriza_parecer(self):
        self.ate_revisar()
        outro_commit = "a" * 40
        corpo = self.corpo(commit=outro_commit)
        self.hook_parecer(corpo=corpo)

        self.gate_parecer(self.relatorio(corpo), codigo=2)

    def test_recebimentos_concorrentes_de_revisores_ficam_independentes(self):
        self.ate_revisar()
        corpos = [self.corpo(agente=agente) for agente in ("neo", "patrick-jane")]

        def receber(item):
            agente, corpo = item
            inicio = self.run_hook({"cwd": str(self.repo), "session_id": f"sessao-{agente}",
                                    "agent_id": f"agent-{agente}", "agent_type": agente,
                                    "hook_event_name": "SubagentStart"})
            fim = self.run_hook({"cwd": str(self.repo), "session_id": f"sessao-{agente}",
                                 "agent_id": f"agent-{agente}", "agent_type": agente,
                                 "hook_event_name": "SubagentStop", "stop_hook_active": False,
                                 "last_assistant_message": corpo})
            return inicio.returncode, fim.returncode

        with ThreadPoolExecutor(max_workers=2) as pool:
            resultados = list(pool.map(receber, zip(("neo", "patrick-jane"), corpos)))
        self.assertEqual(resultados, [(0, 0), (0, 0)])
        for agente, corpo in zip(("neo", "patrick-jane"), corpos):
            self.gate_parecer(self.relatorio(corpo), agente=agente)

    def test_worktree_compartilha_recibo_na_raiz_principal(self):
        self.ate_revisar()
        worktree = self.tmp / "worktree"
        self.git("worktree", "add", "--detach", str(worktree), self.git("rev-parse", "HEAD"))
        corpo = self.corpo()

        self.hook_parecer(corpo=corpo, cwd=worktree, sessao="sessao-wt", agent_id="agent-wt")

        self.gate_parecer(self.relatorio(corpo))

    def test_hook_usa_opt_in_congelado_na_base(self):
        self.ate_revisar()
        caminho = self.repo / ".puck/gates.json"
        original = caminho.read_bytes()
        config = json.loads(original)
        config["autoria_parecer"] = False
        caminho.write_text(json.dumps(config), encoding="utf-8")
        corpo = self.corpo()
        self.hook_parecer(corpo=corpo)
        caminho.write_bytes(original)

        self.gate_parecer(self.relatorio(corpo))


class AutoriaSemCorridaTest(base.Repo):
    """N5 no hook de autoria: a pasta de estado é aberta por descritor antes do `git rev-parse HEAD`."""

    gates = AutoriaParecerTest.gates
    run_hook = AutoriaParecerTest.run_hook

    def setUp(self):
        super().setUp()
        instalados = self.tmp / ".agents"
        shutil.copytree(SCRIPTS, instalados / "scripts")

    def test_pendente_fica_na_pasta_aberta_mesmo_se_puck_vira_link(self):
        (self.repo / ".puck" / "estado").mkdir(parents=True, exist_ok=True, mode=0o700)
        fora = self.tmp / "fora"
        fora.mkdir()
        hook = base.carregar("hook_autoria_corrida", HOOK)
        rodar = subprocess.run

        def run(comando, *args, **kwargs):
            resultado = rodar(comando, *args, **kwargs)
            if list(comando[-2:]) == ["rev-parse", "HEAD"]:
                (self.repo / ".puck").rename(self.repo / ".puck-real")
                (self.repo / ".puck").symlink_to(fora, target_is_directory=True)
            return resultado

        payload = {"hook_event_name": "SubagentStart", "cwd": str(self.repo), "session_id": "s1",
                   "agent_id": "a1", "agent_type": "neo"}
        with mock.patch.object(hook.subprocess, "run", side_effect=run), \
                mock.patch.dict(os.environ, {"HOME": str(self.tmp)}):
            self.assertEqual(hook.main(payload), 0)
        pendente = self.repo / ".puck-real" / "estado" / "autoria-parecer" / "pendentes" / "s1-a1.json"
        self.assertTrue(pendente.is_file())
        self.assertEqual(oct(pendente.stat().st_mode & 0o777), oct(0o600))
        self.assertEqual(list(fora.iterdir()), [])

    def test_sem_pasta_segura_instalada_nao_grava(self):
        (self.repo / ".puck" / "estado").mkdir(parents=True, exist_ok=True, mode=0o700)
        (self.tmp / ".agents" / "scripts" / "pasta_segura.py").unlink()
        self.run_hook({"hook_event_name": "SubagentStart", "cwd": str(self.repo), "session_id": "s2",
                       "agent_id": "a2", "agent_type": "neo"})
        self.assertFalse((self.repo / ".puck" / "estado" / "autoria-parecer").exists())

    def test_subagent_stop_fica_na_pasta_aberta_se_puck_vira_link_e_recusa_modo_aberto(self):
        (self.repo / ".puck" / "estado").mkdir(parents=True, exist_ok=True, mode=0o700)
        fora = self.tmp / "fora-stop"
        fora.mkdir()
        hook = base.carregar("hook_autoria_stop_corrida", HOOK)
        head = self.git("rev-parse", "HEAD")
        # Cria pendente via SubagentStart
        with mock.patch.dict(os.environ, {"HOME": str(self.tmp)}):
            self.assertEqual(hook.main({
                "hook_event_name": "SubagentStart", "cwd": str(self.repo),
                "session_id": "s3", "agent_id": "a3", "agent_type": "neo",
            }), 0)
        pendente = self.repo / ".puck" / "estado" / "autoria-parecer" / "pendentes" / "s3-a3.json"
        # Permissões inseguras no pendente são recusadas por ler_json (0o644)
        os.chmod(pendente, 0o644)
        corpo = f"Ficha: tarefa=T-1 agente=neo modelo=x\nCommit: {head}\nBloqueantes: 0"
        with mock.patch.object(hook, "contexto_fluxo", return_value={
            "principal": str(self.repo), "autoria_parecer": True, "status": "em_andamento",
            "etapa": "revisar", "etapa_parecer": "revisar", "revisores": ["neo"], "autor": "severino", "head": head,
        }), mock.patch.dict(os.environ, {"HOME": str(self.tmp)}):
            self.assertEqual(hook.main({
                "hook_event_name": "SubagentStop", "cwd": str(self.repo),
                "session_id": "s3", "agent_id": "a3", "agent_type": "neo",
                "last_assistant_message": corpo,
            }), 0)
        self.assertFalse((self.repo / ".puck" / "estado" / "autoria-parecer" / "recibos").exists())

        # Restaura 0600 e troca .puck por symlink durante SubagentStop: recibo fica na pasta real
        os.chmod(pendente, 0o600)
        rodar = subprocess.run

        def run(comando, *args, **kwargs):
            resultado = rodar(comando, *args, **kwargs)
            if list(comando[-2:]) == ["rev-parse", "HEAD"]:
                (self.repo / ".puck").rename(self.repo / ".puck-real-stop")
                (self.repo / ".puck").symlink_to(fora, target_is_directory=True)
            return resultado

        with mock.patch.object(hook.subprocess, "run", side_effect=run), \
                mock.patch.object(hook, "contexto_fluxo", return_value={
                    "principal": str(self.repo), "autoria_parecer": True, "status": "em_andamento",
                    "etapa": "revisar", "etapa_parecer": "revisar", "revisores": ["neo"], "autor": "severino", "head": head,
                }), mock.patch.dict(os.environ, {"HOME": str(self.tmp)}):
            self.assertEqual(hook.main({
                "hook_event_name": "SubagentStop", "cwd": str(self.repo),
                "session_id": "s3", "agent_id": "a3", "agent_type": "neo",
                "last_assistant_message": corpo,
            }), 0)
        recibos = list((self.repo / ".puck-real-stop" / "estado" / "autoria-parecer" / "recibos").glob("*.json"))
        self.assertEqual(len(recibos), 1)
        self.assertFalse((self.repo / ".puck-real-stop" / "estado" / "autoria-parecer" / "pendentes" / "s3-a3.json").exists())
        self.assertEqual(list(fora.iterdir()), [])


class AutoriaParecerLegadaTest(base.Repo):
    def test_configuracao_sem_autoria_preserva_relatorio_legado(self):
        self.ate_revisar()
        corpo = self.corpo()

        self.gate("parecer-sem-bloqueante", "--relatorio",
                  ".contexto/relatorios/neo.md", codigo=2)
        self.escrever(".contexto/relatorios/neo.md", corpo + "\n")
        self.gate("parecer-sem-bloqueante", "--relatorio", ".contexto/relatorios/neo.md")

    def corpo(self):
        head = self.git("rev-parse", "HEAD")
        return f"Ficha: tarefa=T-1 agente=neo modelo=x\nCommit: {head}\nBloqueantes: 0"


class AutoriaParecerConfiguracaoTest(base.Repo):
    gates = {**base.Repo.gates, "autoria_parecer": "sim"}

    def test_opt_in_deve_ser_booleano(self):
        self.iniciar(codigo=2)
