"""Contrato de autoria vinculada ao parecer no gate do fluxo."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fluxo as base  # noqa: E402

SCRIPTS = Path(__file__).resolve().parents[1]
HOOK = SCRIPTS.parent / "hooks" / "registrar-autoria-parecer.py"


class AutoriaParecerTest(base.Repo):
    gates = {**base.Repo.gates, "autoria_parecer": True}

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
                     corpo=None):
        comum = {"cwd": str(self.repo), "session_id": sessao, "agent_id": agent_id,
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
        self.hook_parecer(corpo=corpo)

        self.gate_parecer(self.relatorio(corpo))

    def test_gate_estrito_recusa_relatorio_sem_recibo_mesmo_com_hash_sintatico(self):
        self.ate_revisar()
        corpo = self.corpo()

        self.gate_parecer(self.relatorio(corpo), codigo=2)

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

