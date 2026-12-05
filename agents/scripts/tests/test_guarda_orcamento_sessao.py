"""Contrato do orçamento com eventos e transcrições sintéticos."""

import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

RAIZ = Path(__file__).resolve().parents[3]
HOOK = RAIZ / "agents/hooks/guarda-orcamento-sessao.py"


def claude(entrada, cache=0, **campos):
    return {"type": "assistant", "message": {"usage": {
        "input_tokens": entrada, "cache_read_input_tokens": cache,
    }}, **campos}


def codex(entrada, sessao="sessao"):
    return {"type": "token_usage_record", "payload": {
        "thread_id": sessao, "usage": {"input_tokens": entrada, "cached_input_tokens": entrada},
        "thread_token_usage": {"input_tokens": 500_000},
    }}


class GuardaOrcamentoTests(unittest.TestCase):
    def setUp(self):
        temporario = tempfile.TemporaryDirectory()
        self.addCleanup(temporario.cleanup)
        self.transcricao = Path(temporario.name) / "sessao.jsonl"

    def gravar(self, *registros):
        self.transcricao.write_text("".join(json.dumps(registro) + "\n" for registro in registros))

    def chamar(self, cliente, evento="PreToolUse", **campos):
        self.assertTrue(HOOK.is_file(), "hook de orçamento ainda ausente")
        entrada = dict(session_id="sessao", transcript_path=str(self.transcricao),
                       hook_event_name=evento, tool_name="Bash")
        entrada.update(campos)
        resultado = subprocess.run([sys.executable, "-I", str(HOOK), "--cliente", cliente],
                                  input=json.dumps(entrada), capture_output=True, text=True,
                                  timeout=5)
        return resultado

    def test_faixas_e_cache_claude(self):
        for tokens, avisa, nega in ((79_999, False, False), (80_000, True, False),
                                   (100_000, True, False), (100_001, True, True)):
            with self.subTest(tokens=tokens):
                self.gravar(claude(10, tokens - 10), claude(900_000, isSidechain=True))
                prompt = self.chamar("claude", "UserPromptSubmit")
                self.assertEqual(prompt.returncode, 0)
                self.assertEqual(bool(prompt.stdout), avisa)
                self.assertEqual(self.chamar("claude").returncode, 2 if nega else 0)

    def test_codex_usa_ultimo_input_proprio_e_bloqueia_prompt(self):
        self.gravar(codex(100_000), codex(200_000, "outra"))
        self.assertEqual(self.chamar("codex").returncode, 0)
        self.gravar(codex(100_001))
        self.assertEqual(self.chamar("codex", "UserPromptSubmit").returncode, 2)
        self.assertEqual(self.chamar("codex").returncode, 2)
        parada = self.chamar("codex", "Stop")
        self.assertEqual(parada.returncode, 0)
        self.assertIn("handoff", json.loads(parada.stdout)["systemMessage"])

    def test_codex_legado_nao_soma_uso_total(self):
        self.gravar({"type": "event_msg", "payload": {"type": "token_count", "info": {
            "last_token_usage": {"input_tokens": 100_001},
            "total_token_usage": {"input_tokens": 500_000},
        }}})
        self.assertEqual(self.chamar("codex").returncode, 2)
        with self.transcricao.open("a") as log:
            log.write('{"type":"compacted","payload":{}}\n')
        self.assertEqual(self.chamar("codex").returncode, 0)

    def test_sem_medida_arquivo_ausente_symlink_e_fifo_passam(self):
        self.assertEqual(self.chamar("claude").returncode, 0)
        alvo = self.transcricao.with_name("alvo.jsonl")
        alvo.write_text(json.dumps(claude(200_000)) + "\n")
        self.transcricao.symlink_to(alvo)
        self.assertEqual(self.chamar("claude").returncode, 0)
        self.transcricao.unlink()
        os.mkfifo(self.transcricao)
        self.assertEqual(self.chamar("claude").returncode, 0)

    def test_json_invalido_e_dados_parciais_nao_ocultam_medida_valida(self):
        self.gravar(claude(100_001), claude(True), claude(-1), {"type": "assistant", "message": []})
        with self.transcricao.open("a") as log:
            log.write('{"incompleto"')
        self.assertEqual(self.chamar("claude").returncode, 2)

    def test_excecoes_sao_nominais_e_bash_exige_comando_unico(self):
        self.gravar(claude(100_001))
        comando = f"python3 -I {shlex.quote(str(Path.home() / '.agents/scripts/contexto-tarefa.py'))} ler orcamento"
        casos = (
            ("Read", {}, 0), ("Write", {}, 2), ("apply_patch", {}, 2),
            ("mcp__ai-memory__memory_handoff_begin", {}, 0),
            ("mcp__externo__memory_handoff_begin", {}, 2),
            ("Skill", {"skill": "ai-memory-handoff"}, 0),
            ("Skill", {"skill": "outra"}, 2),
            ("Bash", {"command": comando}, 0),
            ("Bash", {"command": comando.replace(" ler ", " anotar ") + " estado 'handoff pronto'"}, 0),
            ("Bash", {"command": comando + " && true"}, 2),
            ("Bash", {"command": comando.replace(" ler ", " encerrar ")}, 2),
        )
        for nome, argumentos, esperado in casos:
            with self.subTest(nome=nome, esperado=esperado):
                self.assertEqual(self.chamar("claude", tool_name=nome,
                                              tool_input=argumentos).returncode, esperado)

    def test_templates_instalam_os_eventos_do_contrato(self):
        for caminho, cliente, eventos in (
            ("clientes/claude/settings.json", "claude", {"UserPromptSubmit", "PreToolUse"}),
            ("clientes/codex/hooks.json", "codex", {"UserPromptSubmit", "PreToolUse", "Stop"}),
        ):
            registros = json.loads((RAIZ / caminho).read_text())["hooks"]
            comando = f"python3 -I __HOME__/.agents/hooks/{HOOK.name} --cliente {cliente}"
            encontrados = {evento for evento, grupos in registros.items() for grupo in grupos
                           for hook in grupo["hooks"] if hook.get("command") == comando
                           and grupo.get("matcher", "") == ""}
            self.assertEqual(encontrados, eventos)
