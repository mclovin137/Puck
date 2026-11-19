"""Contratos do hook documentar-projeto com payloads simulados dos clientes."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "documentar-projeto.py"
sys.path.insert(0, str(ROOT))
from docflow import sha, useful_projection

SESSION_CODEX_A = "thread_test_A"
SESSION_CODEX_B = "thread_test_B"
SESSION_CLAUDE_A = "01234567-89ab-cdef-0123-456789abcdef"


class DocumentarProjetoTest(unittest.TestCase):
    def setUp(self):
        self.session_env = {name: os.environ.pop(name, None)
                            for name in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID")}
        def restore_session_env():
            for name, value in self.session_env.items():
                if value is not None:
                    os.environ[name] = value
        self.addCleanup(restore_session_env)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "repo"
        self.root.mkdir()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.state = self.root / ".contexto/.docflow"

    def run_hook(self, client, payload, env=None):
        if env is None:
            env = os.environ.copy()
            env.pop("CLAUDE_CODE_SESSION_ID", None)
            env.pop("CODEX_THREAD_ID", None)
        return subprocess.run([sys.executable, str(SCRIPT), "--cliente", client],
                              input=json.dumps(payload), text=True, capture_output=True, timeout=2,
                              env=env or os.environ.copy())

    def track(self, relative):
        subprocess.run(["git", "add", "--", relative], cwd=self.root, check=True)

    def create_projection(self, task="task-a", session=SESSION_CODEX_A, client="codex", objective="gerar guia de operação"):
        (self.root / ".puck-documentacao.json").write_text('{"version":1,"enabled":true}')
        tool = ROOT / "contexto-tarefa.py"
        subprocess.run([sys.executable, str(tool), "--raiz", str(self.root), "novo", task,
                        "--principal", "--cliente", client, "--sessao", session], check=True, capture_output=True)
        quadro = self.root / ".contexto" / f"{task}.md"
        text = quadro.read_text()
        text = text.replace("## Objetivo e aceite\n\n", f"## Objetivo e aceite\n\n- {objective}\n\n")
        quadro.write_text(text)
        subprocess.run([sys.executable, str(tool), "--raiz", str(self.root), "encerrar", task,
                        "--resultado", "aceito", "--cliente", client, "--sessao", session],
                       check=True, capture_output=True)
        return sha(useful_projection(text))

    def cli_identity(self, command, task, client="codex", session=SESSION_CODEX_A, revision=""):
        return [sys.executable, str(ROOT / "contexto-tarefa.py"), "--raiz", str(self.root), command, task,
                "--cliente", client, "--sessao", session, "--revisao", revision]

    def run_context(self, task, client, session, revision):
        return subprocess.run(self.cli_identity("documentacao-contexto", task, client, session, revision),
                              capture_output=True, text=True)

    def run_ack(self, task, client, session, revision, *extra):
        return subprocess.run(self.cli_identity("documentacao-ack", task, client, session, revision) + list(extra),
                              capture_output=True, text=True)

    def test_codex_ativo_emite_um_block_com_instrucao_fixa(self):
        revision = self.create_projection()
        (self.root / ".puck-documentacao.json").write_text('{"version":1,"enabled":true}')
        result = self.run_hook("codex", {"cwd": str(self.root), "session_id": SESSION_CODEX_A,
                                          "hook_event_name": "Stop", "stop_hook_active": False})
        self.assertEqual(result.returncode, 0)
        out = json.loads(result.stdout)
        self.assertEqual(out["decision"], "block")
        self.assertIn("documentar-projeto", out["reason"])
        self.assertNotIn("gerar guia", out["reason"])
        self.assertIn("~/.agents/scripts/contexto-tarefa.py", out["reason"])
        self.assertIn(SESSION_CODEX_A, out["reason"])
        self.assertIn(revision, out["reason"])
        self.assertIn("--cliente codex", out["reason"])

    def test_disabled_stop_ativo_e_sessao_desconhecida_nao_emitem_block(self):
        self.create_projection()
        (self.root / ".puck-documentacao.json").unlink()
        payload = {"cwd": str(self.root), "session_id": SESSION_CODEX_A, "hook_event_name": "Stop"}
        self.assertEqual(self.run_hook("codex", payload).stdout, "{}\n")
        (self.root / ".puck-documentacao.json").write_text('{"version":1,"enabled":true}')
        self.assertEqual(self.run_hook("codex", dict(payload, stop_hook_active=True)).stdout, "{}\n")
        self.assertEqual(self.run_hook("codex", dict(payload, session_id=SESSION_CODEX_B)).stdout, "{}\n")
        self.assertEqual(self.run_hook("codex", {"cwd": str(self.root), "thread_id": SESSION_CODEX_A,
                                                   "hook_event_name": "Stop"}).stdout, "{}\n")

    def test_evento_subagente_json_invalido_symlink_e_config_comando_nao_emitem(self):
        self.create_projection()
        (self.root / ".puck-documentacao.json").write_text('{"version":1,"enabled":true}')
        payload = {"cwd": str(self.root), "session_id": SESSION_CODEX_A, "hook_event_name": "SubagentStop"}
        self.assertEqual(self.run_hook("claude", payload).stdout, "{}\n")
        bad = subprocess.run([sys.executable, str(SCRIPT), "--cliente", "claude"], input="{", text=True,
                             capture_output=True)
        self.assertEqual(bad.stdout, "{}\n")
        (self.root / ".puck-documentacao.json").write_text('{"version":1,"enabled":true,"command":"echo bad"}')
        self.assertEqual(self.run_hook("claude", dict(payload, hook_event_name="Stop")).stdout, "{}\n")
        (self.root / ".puck-documentacao.json").write_text('{"version":1,"enabled":true}')
        main = {"cwd": str(self.root), "session_id": SESSION_CODEX_A, "hook_event_name": "Stop"}
        for marker in ("agent_id", "parent_session_id", "subagent_id", "agent_type",
                       "subagent_thread_id", "is_subagent", "agent_transcript_path"):
            self.assertEqual(self.run_hook("codex", dict(main, **{marker: "untrusted"})).stdout, "{}\n", marker)

    def test_hook_recusa_session_atom_invalido_e_env_nativo_divergente(self):
        self.create_projection()
        payload = {"cwd": str(self.root), "session_id": SESSION_CODEX_A, "hook_event_name": "Stop"}
        self.assertEqual(self.run_hook("codex", dict(payload, session_id="thread_a; echo bad")).stdout, "{}\n")
        env = os.environ.copy()
        env["CODEX_THREAD_ID"] = SESSION_CODEX_B
        self.assertEqual(self.run_hook("codex", payload, env=env).stdout, "{}\n")
        env["CODEX_THREAD_ID"] = SESSION_CODEX_A
        self.assertEqual(json.loads(self.run_hook("codex", payload, env=env).stdout)["decision"], "block")

    def test_dois_clientes_um_evento_concorrente_e_idempotencia(self):
        self.create_projection(client="codex")
        # Identidades de sessão sempre específicas do cliente.
        self.create_projection(task="claude-task", session=SESSION_CLAUDE_A, client="claude")
        (self.root / ".puck-documentacao.json").write_text('{"version":1,"enabled":true}')
        payload = {"cwd": str(self.root), "session_id": SESSION_CODEX_A, "hook_event_name": "Stop"}
        results = []
        threads = [threading.Thread(target=lambda: results.append(self.run_hook("codex", payload))) for _ in range(8)]
        for thread in threads: thread.start()
        for thread in threads: thread.join()
        self.assertEqual(sum(bool(json.loads(r.stdout).get("decision")) for r in results), 1)
        self.assertEqual(self.run_hook("codex", payload).stdout, "{}\n")
        cp = self.run_hook("claude", {"cwd": str(self.root), "session_id": SESSION_CLAUDE_A, "hook_event_name": "Stop"})
        self.assertEqual(json.loads(cp.stdout).get("decision"), "block")

    def test_projecao_util_e_ack_validado_concluem_o_ciclo(self):
        revision = self.create_projection()
        (self.root / ".puck-documentacao.json").write_text('{"version":1,"enabled":true}')
        payload = {"cwd": str(self.root), "session_id": SESSION_CODEX_A, "hook_event_name": "Stop"}
        self.assertEqual(json.loads(self.run_hook("codex", payload).stdout)["decision"], "block")
        helper = ROOT / "contexto-tarefa.py"
        context = self.run_context("task-a", "codex", SESSION_CODEX_A, revision)
        self.assertEqual(context.returncode, 0)
        self.assertIn("gerar guia", context.stdout)
        (self.root / "docs").mkdir()
        artifact = self.root / "docs/guia.md"
        artifact.write_text("Guia validado\n")
        self.track("docs/guia.md")
        ack = self.run_ack("task-a", "codex", SESSION_CODEX_A, revision, "--artefato", "docs/guia.md")
        self.assertEqual(ack.returncode, 0, ack.stderr)
        self.assertEqual(self.run_hook("codex", payload).stdout, "{}\n")

    def test_ack_recusa_artefato_fora_do_projeto_e_justificativa_livre(self):
        revision = self.create_projection()
        (self.root / ".puck-documentacao.json").write_text('{"version":1,"enabled":true}')
        self.run_hook("codex", {"cwd": str(self.root), "session_id": SESSION_CODEX_A, "hook_event_name": "Stop"})
        helper = ROOT / "contexto-tarefa.py"
        outside = Path(self.tmp.name) / "outside.md"
        outside.write_text("x")
        result = self.run_ack("task-a", "codex", SESSION_CODEX_A, revision, "--artefato", "../outside.md")
        self.assertNotEqual(result.returncode, 0)
        free = self.run_ack("task-a", "codex", SESSION_CODEX_A, revision, "--justificativa", "inventada")
        self.assertNotEqual(free.returncode, 0)

    def test_consulta_ack_exigem_sessao_cliente_e_revisao_exatos_com_unico_recibo(self):
        revision = self.create_projection()
        payload = {"cwd": str(self.root), "session_id": SESSION_CODEX_A, "hook_event_name": "Stop"}
        self.assertEqual(json.loads(self.run_hook("codex", payload).stdout)["decision"], "block")
        self.assertEqual(self.run_context("task-a", "codex", SESSION_CODEX_A, revision).returncode, 0)
        self.assertNotEqual(self.run_context("task-a", "codex", SESSION_CODEX_B, revision).returncode, 0)
        self.assertNotEqual(self.run_context("task-a", "claude", SESSION_CODEX_A, revision).returncode, 0)
        revision_errada = sha("revisão diferente")
        self.assertNotEqual(self.run_context("task-a", "codex", SESSION_CODEX_A, revision_errada).returncode, 0)
        self.assertNotEqual(self.run_ack("task-a", "codex", SESSION_CODEX_B, revision,
                                         "--justificativa", "sem-atualizacao-util").returncode, 0)
        self.assertNotEqual(self.run_ack("task-a", "claude", SESSION_CODEX_A, revision,
                                         "--justificativa", "sem-atualizacao-util").returncode, 0)
        self.assertNotEqual(self.run_ack("task-a", "codex", SESSION_CODEX_A, revision_errada,
                                         "--justificativa", "sem-atualizacao-util").returncode, 0)
        self.assertEqual(self.run_context("task-a", "codex", SESSION_CODEX_A, revision).returncode, 0)
        ack = self.run_ack("task-a", "codex", SESSION_CODEX_A, revision,
                           "--justificativa", "sem-atualizacao-util")
        self.assertEqual(ack.returncode, 0, ack.stderr)
        self.assertNotEqual(self.run_context("task-a", "codex", SESSION_CODEX_A, revision).returncode, 0)

    def test_multiplos_recibos_nao_permitem_roubar_revision_antiga_ou_de_outra_sessao(self):
        old_revision = self.create_projection(objective="versão antiga")
        payload_a = {"cwd": str(self.root), "session_id": SESSION_CODEX_A, "hook_event_name": "Stop"}
        self.run_hook("codex", payload_a)
        self.assertEqual(self.run_ack("task-a", "codex", SESSION_CODEX_A, old_revision,
                                      "--justificativa", "sem-atualizacao-util").returncode, 0)

        new_revision = self.create_projection(objective="versão atual")
        self.assertNotEqual(old_revision, new_revision)
        self.run_hook("codex", payload_a)
        payload_b = dict(payload_a, session_id=SESSION_CODEX_B)
        b_revision = self.create_projection(session=SESSION_CODEX_B, objective="outra sessão")
        self.run_hook("codex", payload_b)

        self.assertEqual(self.run_context("task-a", "codex", SESSION_CODEX_A, new_revision).returncode, 0)
        self.assertNotEqual(self.run_context("task-a", "codex", SESSION_CODEX_B, new_revision).returncode, 0)
        self.assertNotEqual(self.run_context("task-a", "codex", SESSION_CODEX_A, old_revision).returncode, 0)
        self.assertNotEqual(self.run_ack("task-a", "codex", SESSION_CODEX_A, old_revision,
                                         "--justificativa", "sem-atualizacao-util").returncode, 0)
        self.assertNotEqual(self.run_context("task-a", "claude", SESSION_CODEX_A, new_revision).returncode, 0)
        self.assertEqual(self.run_context("task-a", "codex", SESSION_CODEX_B, b_revision).returncode, 0)
        self.assertEqual(self.run_ack("task-a", "codex", SESSION_CODEX_A, new_revision,
                                      "--justificativa", "sem-atualizacao-util").returncode, 0)
        self.assertEqual(self.run_ack("task-a", "codex", SESSION_CODEX_B, b_revision,
                                      "--justificativa", "sem-atualizacao-util").returncode, 0)

    def test_isolamento_por_raiz_config_symlink_e_quadro_symlink(self):
        revision = self.create_projection()
        (self.root / ".puck-documentacao.json").write_text('{"version":1,"enabled":true}')
        other = Path(self.tmp.name) / "other"
        other.mkdir()
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        self.assertEqual(self.run_hook("codex", {"cwd": str(other), "session_id": SESSION_CODEX_A,
                                                   "hook_event_name": "Stop"}).stdout, "{}\n")
        (self.root / ".puck-documentacao.json").unlink()
        target = Path(self.tmp.name) / "config"
        target.write_text('{"version":1,"enabled":true}')
        (self.root / ".puck-documentacao.json").symlink_to(target)
        self.assertEqual(self.run_hook("codex", {"cwd": str(self.root), "session_id": SESSION_CODEX_A,
                                                   "hook_event_name": "Stop"}).stdout, "{}\n")

    def test_codex_session_id_payload_e_fifo_config_sem_bloqueio(self):
        revision = self.create_projection()
        config = self.root / ".puck-documentacao.json"
        config.unlink()
        os.mkfifo(config)
        result = self.run_hook("codex", {"cwd": str(self.root), "session_id": SESSION_CODEX_A, "hook_event_name": "Stop"})
        self.assertEqual(result.stdout, "{}\n")

    def test_estado_malformado_e_optin_com_tipos_incorretos_sao_noop(self):
        revision = self.create_projection()
        payload = {"cwd": str(self.root), "session_id": SESSION_CODEX_A, "hook_event_name": "Stop"}
        record_path = next(self.state.glob("*.json"))
        for bad in ("[]", "null", "42", '{"version":1,"task":42,"status":"fechado"}'):
            record_path.write_text(bad)
            self.assertEqual(self.run_hook("codex", payload).stdout, "{}\n")
        record_path.unlink()
        config = self.root / ".puck-documentacao.json"
        config.write_text('{"version":true,"enabled":1}')
        self.assertEqual(self.run_hook("codex", payload).stdout, "{}\n")

    def test_optin_duplicado_e_bind_sem_id_explicito_sao_recusados(self):
        (self.root / ".puck-documentacao.json").write_text(
            '{"version":1,"version":1,"enabled":true}')
        self.assertEqual(self.run_hook("codex", {"cwd": str(self.root), "session_id": "s",
                                                   "hook_event_name": "Stop"}).stdout, "{}\n")
        from unittest.mock import patch
        tool = ROOT / "contexto-tarefa.py"
        with patch.dict(os.environ, {"CODEX_THREAD_ID": "inherited-but-not-explicit"}):
            result = subprocess.run([sys.executable, str(tool), "--raiz", str(self.root), "novo", "x",
                                     "--principal", "--cliente", "codex"], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)

    def test_revisao_util_nova_rearma_chave_apos_ack_sem_rearmar_mesma_revisao(self):
        revision = self.create_projection()
        (self.root / ".puck-documentacao.json").write_text('{"version":1,"enabled":true}')
        payload = {"cwd": str(self.root), "session_id": SESSION_CODEX_A, "hook_event_name": "Stop"}
        self.assertEqual(json.loads(self.run_hook("codex", payload).stdout)["decision"], "block")
        (self.root / "docs").mkdir()
        (self.root / "docs/guia.md").write_text("Guia\n")
        self.track("docs/guia.md")
        self.assertEqual(self.run_ack("task-a", "codex", SESSION_CODEX_A, revision,
                                      "--artefato", "docs/guia.md").returncode, 0)
        self.assertEqual(self.run_hook("codex", payload).stdout, "{}\n")
        new_revision = self.create_projection(objective="revisão nova")
        self.assertNotEqual(revision, new_revision)
        self.assertEqual(json.loads(self.run_hook("codex", payload).stdout)["decision"], "block")
        self.assertNotEqual(self.run_context("task-a", "codex", SESSION_CODEX_A, revision).returncode, 0)
        self.assertEqual(self.run_context("task-a", "codex", SESSION_CODEX_A, new_revision).returncode, 0)
        self.assertNotEqual(self.run_ack("task-a", "codex", SESSION_CODEX_A, revision,
                                         "--justificativa", "sem-atualizacao-util").returncode, 0)
        self.assertEqual(self.run_ack("task-a", "codex", SESSION_CODEX_A, new_revision,
                                      "--justificativa", "sem-atualizacao-util").returncode, 0)

    def test_ack_acervo_exige_ponteiro_conforme_hash_e_atestacao_de_leitura(self):
        revision = self.create_projection()
        (self.root / ".puck-documentacao.json").write_text('{"version":1,"enabled":true}')
        payload = {"cwd": str(self.root), "session_id": SESSION_CODEX_A, "hook_event_name": "Stop"}
        self.run_hook("codex", payload)
        pointer = {
            "schema": 2,
            "repository": "https://github.com/mclovin137/puck-ia.git",
            "branch": "backup/conhecimento-puck-ia",
            "commit": "a" * 40,
            "source_commit": "b" * 40,
            "manifesto": {"path": "manifesto.json", "sha256": "c" * 64},
            "index": {"path": "00 - Puck IA.md", "sha256": "d" * 64},
            "documents": [{"source_path": "docs/a.md", "vault_path": "Projeto/A.md", "sha256": "e" * 64}],
        }
        lock = self.root / ".acervo.json"
        lock.write_text(json.dumps(pointer))
        self.track(".acervo.json")
        helper = ROOT / "contexto-tarefa.py"
        without_attestation = self.run_ack("task-a", "codex", SESSION_CODEX_A, revision,
                                           "--artefato", ".acervo.json")
        self.assertNotEqual(without_attestation.returncode, 0)
        ack = self.run_ack("task-a", "codex", SESSION_CODEX_A, revision, "--artefato", ".acervo.json",
                           "--fonte-acervo-verificada")
        self.assertEqual(ack.returncode, 0, ack.stderr)
        records = list(self.state.glob("*.json"))
        record = json.loads(records[0].read_text())
        self.assertEqual(record["artifact_type"], "acervo-lock")
        self.assertEqual(record["artifact_sha256"], __import__("hashlib").sha256(lock.read_bytes()).hexdigest())


if __name__ == "__main__":
    unittest.main()
