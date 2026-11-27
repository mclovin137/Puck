"""guarda-ficha-delegacao.py com payloads sintéticos, Git temporário e sem rede."""

import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_fluxo as base  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
HOOK = ROOT / "agents/hooks/guarda-ficha-delegacao.py"
MODELO = ROOT / "agents/templates/docs/ficha-delegacao.md"
COMANDO = "python3 -I __HOME__/.agents/hooks/guarda-ficha-delegacao.py"
CAMPOS = {"tarefa": "T-1", "agente": "neo", "skill": "security-audit", "nivel": "critica",
          "aceite": "parecer sem bloqueante", "escopo": "agents/hooks/", "orcamento": "40/120k"}


def ficha(separador="\n", **troca):
    campos = {**CAMPOS, **troca}
    return separador.join(f"{k}={v}" for k, v in campos.items() if v is not None)


class Ficha(base.Repo):
    def setUp(self):
        super().setUp()
        for nome in ("CLAUDE_PROJECT_DIR", "PUCK_GUARDAS_FLUXO"):
            self.env.pop(nome, None)

    def hook(self, prompt=None, tipo="neo", ferramenta="Agent", cwd=None, bruto=None, hook=HOOK, entrada=None):
        if entrada is None:
            entrada = {k: v for k, v in (("subagent_type", tipo), ("prompt", prompt)) if v is not None}
        dados = {"hook_event_name": "PreToolUse", "tool_name": ferramenta, "tool_input": entrada,
                 "cwd": str(cwd or self.repo)}
        return subprocess.run([sys.executable, "-I", "-B", str(hook)], env=self.env, cwd=self.tmp,
                              input=bruto if bruto is not None else json.dumps(dados),
                              capture_output=True, text=True, timeout=30)

    def passa(self, prompt=None, **kw):
        r = self.hook(prompt, **kw)
        self.assertEqual(r.returncode, 0, f"{prompt!r} {kw}: {r.stderr}")

    def nega(self, prompt=None, motivo="", **kw):
        r = self.hook(prompt, **kw)
        self.assertEqual(r.returncode, 2, f"{prompt!r} {kw}: {r.stderr}")
        self.assertIn("BLOQUEADO (guarda-ficha-delegacao)", r.stderr)
        self.assertIn("ficha-delegacao.md", r.stderr)
        self.assertIn(motivo, r.stderr)


class AtivadoTest(Ficha):
    def test_ficha_completa_nos_dois_formatos(self):
        self.passa("Revise o diff.\n\n" + ficha() + "\n\nDetalhes livres.")
        self.passa(ficha(" · "))
        self.passa(ficha(nivel=None) + "\nnível=crítica")
        self.passa(ficha(orcamento="40/120000"), ferramenta="Task")
        self.passa("  " + ficha("\r\n  "))

    def test_cada_campo_ausente_ou_vazio(self):
        for campo in CAMPOS:
            for valor in (None, "", "  ", "<preencher>"):
                with self.subTest(campo=campo, valor=valor):
                    self.nega(ficha(**{campo: valor}), campo)

    def test_campo_fora_do_formato(self):
        for prompt in ("Ficha: " + ficha(" "), ficha("; "), "- " + ficha("\n- ")):
            with self.subTest(prompt):
                self.nega(prompt)
        self.nega(ficha(orcamento=None) + "\norçamento=40/120k", "orcamento")

    def test_valores_invalidos_e_repetidos(self):
        for valor in ("40", "40k/120", "0/120k", "40/0", "40/120m", "40 / 120k", "muito/pouco"):
            with self.subTest(valor):
                self.nega(ficha(orcamento=valor), "orcamento")
        for valor in ("alta", "crítica e urgente"):
            with self.subTest(valor):
                self.nega(ficha(nivel=valor), "nivel")
        self.nega(ficha() + "\nescopo=outro", "repetido")
        self.nega(ficha() + "\nnível=leve", "repetido")
        self.nega(ficha(tarefa="../x"), "tarefa")

    def test_agente_divergente(self):
        self.nega(ficha(agente="severino"), "agente")
        self.nega(ficha(), "agente", tipo="severino")

    def test_papeis_exigidos(self):
        papeis = {p.stem for p in (ROOT / "clientes/claude/agents").glob("*.md")} - {"oraculo"}
        self.assertTrue(papeis)
        for papel in sorted(papeis):
            with self.subTest(papel):
                self.nega("sem ficha", tipo=papel)
                self.passa(ficha(agente=papel), tipo=papel)
        for tipo in ("Neo", " NEO ", "plugin:neo"):
            with self.subTest(tipo):
                self.nega("sem ficha", tipo=tipo)
                self.passa(ficha(), tipo=tipo)

    def test_fora_do_alcance(self):
        for tipo in ("Explore", "general-purpose", "Plan", "fork", "oraculo", "claude", None):
            with self.subTest(tipo):
                self.passa("sem ficha", tipo=tipo)
        self.passa("sem ficha", ferramenta="Bash")

    def test_sem_prompt_ou_entrada_invalida(self):
        self.nega(motivo="prompt")
        for entrada in ({"subagent_type": "neo", "prompt": 3}, {"subagent_type": 3, "prompt": ficha()}, "x"):
            with self.subTest(entrada=entrada):
                self.nega(entrada=entrada)

    def test_payload_ilegivel(self):
        cwd = json.dumps(str(self.repo))
        self.nega(bruto=f'{{"cwd": {cwd}, "tool_input": ', motivo="ilegível")
        self.env["CLAUDE_PROJECT_DIR"] = str(self.repo)
        self.nega(bruto="{", motivo="ilegível")

    def test_projeto_da_sessao_conta(self):
        fora = self.tmp / "fora"
        fora.mkdir()
        self.passa("sem ficha", cwd=fora)
        self.env["CLAUDE_PROJECT_DIR"] = str(self.repo)
        self.nega("sem ficha", cwd=fora)

    def test_desligamento_do_dono(self):
        self.env["PUCK_GUARDAS_FLUXO"] = "0"
        self.passa("sem ficha")

    def test_tarefa_ativa_da_branch(self):
        self.passa(ficha(tarefa="qualquer"))  # branch sem tarefa
        self.fluxo("iniciar", "--task", "T-1", "--fluxo", "desenvolvimento")
        self.passa(ficha())
        self.nega(ficha(tarefa="T-2"), "T-1")

    def test_estado_corrompido_nega(self):
        self.fluxo("iniciar", "--task", "T-1", "--fluxo", "desenvolvimento")
        (self.repo / ".puck/estado/T-1.json").write_text("{")
        self.nega(ficha(), "falha")

    def test_falha_interna_nega_so_depois_da_ativacao(self):
        pasta = self.tmp / "instalado/hooks"
        pasta.mkdir(parents=True)
        for nome in ("guarda-ficha-delegacao.py", "guarda-gate.py"):  # sem a lista de papéis
            shutil.copy(ROOT / "agents/hooks" / nome, pasta / nome)
        copia = pasta / HOOK.name
        self.nega(ficha(), "falha", hook=copia)
        fora = self.tmp / "fora"
        fora.mkdir()
        self.passa("sem ficha", hook=copia, cwd=fora)
        (pasta / "guarda-gate.py").unlink()  # sem detecção de ativação: não trava ninguém
        self.passa("sem ficha", hook=copia)

    def test_modelo_preenchido_passa(self):
        texto = MODELO.read_text(encoding="utf-8")
        bloco = re.search(r"```text\n(.*?)```", texto, re.S)[1]
        self.nega(bloco)  # sem preencher
        for campo, valor in CAMPOS.items():
            bloco = re.sub(rf"(?m)^{campo}=.*$", f"{campo}={valor}", bloco)
        self.passa(bloco)


class NaoAtivadoTest(Ficha):
    bootstrap = True

    def test_nada_muda(self):
        self.git("switch", "-q", "dev")
        self.passa("sem ficha")
        self.passa()
        self.passa(entrada="x")
        self.passa(bruto="{")
        self.passa(bruto=f'{{"cwd": {json.dumps(str(self.repo))}, ')
        fora = self.tmp / "fora"
        fora.mkdir()
        self.passa("sem ficha", cwd=fora)


class RegistroTest(unittest.TestCase):
    def test_registrado_so_no_claude(self):
        dados = json.loads((ROOT / "clientes/claude/settings.json").read_text(encoding="utf-8"))
        grupos = [(g["matcher"], h["timeout"]) for g in dados["hooks"]["PreToolUse"] for h in g["hooks"]
                  if h["command"] == COMANDO]
        self.assertEqual(grupos, [("Agent|Task", 5)])
        self.assertNotIn(HOOK.name, (ROOT / "clientes/codex/hooks.json").read_text())

    def test_hook_e_critico(self):
        politica = json.loads((ROOT / "manutencao/politica-classificacao.json").read_text())["regras"]
        self.assertIn("agents/hooks/guarda-ficha-delegacao.py", [r["padrao"] for r in politica])


if __name__ == "__main__":
    unittest.main()
