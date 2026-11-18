import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HOOK = ROOT / "agents/hooks/guarda-escrita-papel.py"


class GuardaEscritaPapelTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.proj = Path(self._tmp.name).resolve() / "proj"
        for d in ("docs/adr", "docs/arquitetura", "docs/prd", ".contexto/relatorios", "src"):
            (self.proj / d).mkdir(parents=True)
        self.fora = Path(self._tmp.name).resolve() / "fora"
        self.fora.mkdir()

    def rodar(self, payload, env_projeto=True, bruto=None):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
        if env_projeto:
            env["CLAUDE_PROJECT_DIR"] = str(self.proj)
        entrada = bruto if bruto is not None else json.dumps(payload)
        r = subprocess.run([sys.executable, "-I", str(HOOK)], input=entrada, text=True,
                           capture_output=True, env=env, timeout=20)
        return r.returncode, r.stderr

    def chamada(self, papel, ferramenta, caminho=None, **extra):
        p = {"hook_event_name": "PreToolUse", "tool_name": ferramenta, "cwd": str(self.proj),
             "tool_input": {}}
        if papel:
            p["agent_type"] = papel
        if caminho is not None:
            p["tool_input"]["notebook_path" if ferramenta == "NotebookEdit" else "file_path"] = caminho
        p.update(extra)
        return p

    def permitido(self, papel, ferramenta, caminho):
        rc, err = self.rodar(self.chamada(papel, ferramenta, caminho))
        self.assertEqual(rc, 0, err)

    def negado(self, papel, ferramenta, caminho, **kw):
        rc, err = self.rodar(self.chamada(papel, ferramenta, caminho), **kw)
        self.assertEqual(rc, 2, err)
        self.assertIn("guarda-escrita-papel", err)

    def test_fronteiras_permitidas_por_papel(self):
        casos = [("yoda", "docs/adr/adr-001.md"), ("yoda", "docs/arquitetura/x/y.md"),
                 ("yoda", ".contexto/t.md"), ("neo", ".contexto/relatorios/neo.md"),
                 ("neo", ".contexto/t.md"), ("sherlock", "docs/prd/p.md"), ("sherlock", ".contexto/t.md")]
        for papel, caminho in casos:
            with self.subTest(papel=papel, caminho=caminho):
                self.permitido(papel, "Write", caminho)
                self.permitido(papel, "Edit", str(self.proj / caminho))

    def test_fora_da_fronteira_negado(self):
        casos = [("yoda", "src/app.py"), ("yoda", "docs/prd/p.md"), ("yoda", "README.md"),
                 ("neo", "docs/adr/a.md"), ("neo", "src/app.py"), ("sherlock", "docs/adr/a.md"),
                 ("sherlock", "src/a.py"), ("yoda", "docs/adr"), ("yoda", ".contexto")]
        for papel, caminho in casos:
            with self.subTest(papel=papel, caminho=caminho):
                self.negado(papel, "Write", caminho)

    def test_papeis_consultivos_nao_escrevem_nem_no_contexto(self):
        for papel in ("mcqueen", "atlas", "horus", "spock"):
            for f in ("Write", "Edit", "NotebookEdit"):
                with self.subTest(papel=papel, ferramenta=f):
                    self.negado(papel, f, ".contexto/t.md")

    def test_notebook_edit_usa_notebook_path(self):
        self.permitido("yoda", "NotebookEdit", "docs/adr/n.ipynb")
        self.negado("yoda", "NotebookEdit", "src/n.ipynb")

    def test_traversal_e_fora_da_raiz(self):
        self.negado("yoda", "Write", "docs/adr/../../src/a.py")
        self.negado("yoda", "Write", "../fora/a.md")
        self.negado("yoda", "Write", str(self.fora / "a.md"))
        self.negado("yoda", "Write", "/etc/passwd")
        self.permitido("yoda", "Write", "docs/adr/../adr/ok.md")

    def test_symlink_que_escapa_e_negado(self):
        (self.proj / "docs/adr/saida").symlink_to(self.fora)
        self.negado("yoda", "Write", "docs/adr/saida/a.md")
        (self.proj / "docs/arquitetura/src_link").symlink_to(self.proj / "src")
        self.negado("yoda", "Write", "docs/arquitetura/src_link/a.py")

    def test_diretorio_permitido_que_e_symlink_para_fora_e_negado(self):
        import shutil
        shutil.rmtree(self.proj / "docs/prd")
        (self.proj / "docs/prd").symlink_to(self.fora)
        self.negado("sherlock", "Write", "docs/prd/p.md")

    def test_caminho_ausente_ou_invalido_negado(self):
        self.negado("yoda", "Write", None)
        self.negado("yoda", "Write", "")
        rc, _ = self.rodar({"tool_name": "Write", "agent_type": "yoda", "cwd": str(self.proj),
                            "tool_input": "x"})
        self.assertEqual(rc, 2)

    def test_relativo_resolve_contra_cwd_e_raiz_indeterminada_nega(self):
        p = self.chamada("yoda", "Write", "a.md", cwd=str(self.proj / "docs/adr"))
        rc, err = self.rodar(p)
        self.assertEqual(rc, 0, err)
        rc, _ = self.rodar({"tool_name": "Write", "agent_type": "yoda",
                            "tool_input": {"file_path": "docs/adr/a.md"}}, env_projeto=False)
        self.assertEqual(rc, 2)

    def test_raiz_vem_do_cwd_sem_variavel(self):
        rc, err = self.rodar(self.chamada("yoda", "Write", "docs/adr/a.md"), env_projeto=False)
        self.assertEqual(rc, 0, err)

    def test_bash_negado_exceto_neo_e_spock(self):
        for papel in ("yoda", "sherlock", "mcqueen", "atlas", "horus"):
            with self.subTest(papel=papel):
                rc, _ = self.rodar(self.chamada(papel, "Bash", command="ls"))
                self.assertEqual(rc, 2)
        for papel in ("neo", "spock"):
            with self.subTest(papel=papel):
                rc, err = self.rodar(self.chamada(papel, "Bash", command="git log"))
                self.assertEqual(rc, 0, err)

    def test_outros_papeis_e_sessao_principal_nao_sao_afetados(self):
        for papel in (None, "severino", "tyrion", "jarvis", "desconhecido", "general-purpose", 5):
            with self.subTest(papel=papel):
                p = self.chamada(None, "Write", "src/a.py")
                if papel is not None:
                    p["agent_type"] = papel
                rc, err = self.rodar(p)
                self.assertEqual(rc, 0, err)
        rc, _ = self.rodar(self.chamada("severino", "Bash", command="ls"))
        self.assertEqual(rc, 0)

    def test_nome_com_caixa_e_prefixo_de_plugin(self):
        self.negado("Yoda", "Write", "src/a.py")
        self.negado("pessoal:yoda", "Write", "src/a.py")

    def test_ferramenta_de_leitura_nao_e_bloqueada(self):
        rc, err = self.rodar(self.chamada("mcqueen", "Read", "src/a.py"))
        self.assertEqual(rc, 0, err)

    def test_fail_closed_com_papel_restrito_e_payload_quebrado(self):
        rc, _ = self.rodar(None, bruto='{"agent_type": "yoda", "tool_name": "Write", ')
        self.assertEqual(rc, 2)
        rc, _ = self.rodar(None, bruto='{"agent_type": "plugin:neo", lixo')
        self.assertEqual(rc, 2)

    def test_payload_quebrado_sem_papel_restrito_permite(self):
        for bruto in ("", "nao e json", "[1,2]", '{"agent_type": "severino", '):
            with self.subTest(bruto=bruto):
                rc, _ = self.rodar(None, bruto=bruto)
                self.assertEqual(rc, 0)

    def test_erro_interno_com_papel_restrito_nega(self):
        # file_path com NUL provoca negação explícita; tipo inesperado de cwd não deve liberar.
        p = self.chamada("yoda", "Write", "docs/adr/a.md", cwd=123)
        rc, _ = self.rodar(p, env_projeto=False)
        self.assertEqual(rc, 2)

    def test_adaptadores_claude_refletem_fronteiras(self):
        def tools(nome):
            texto = (ROOT / f"clientes/claude/agents/{nome}.md").read_text()
            linha = next((x for x in texto.split("---")[1].splitlines() if x.startswith("tools:")), "")
            return {t.strip() for t in linha[len("tools:"):].split(",") if t.strip()}
        self.assertEqual(tools("yoda"), {"Read", "Grep", "Glob", "Write", "Edit"})
        self.assertEqual(tools("spock"), {"Read", "Grep", "Glob", "Bash"})
        self.assertNotIn("Bash", tools("tyrion"))
        for nome in ("mcqueen", "atlas", "horus"):
            self.assertEqual(tools(nome), {"Read", "Grep", "Glob"})
        self.assertFalse((ROOT / "agents/agentes/ultron").exists())

    def test_registrado_no_settings_do_claude(self):
        cfg = json.loads((ROOT / "clientes/claude/settings.json").read_text())
        grupos = [g for g in cfg["hooks"]["PreToolUse"]
                  if any("guarda-escrita-papel" in h["command"] for h in g["hooks"])]
        self.assertEqual(len(grupos), 1)
        for f in ("Write", "Edit", "NotebookEdit", "Bash"):
            self.assertIn(f, grupos[0]["matcher"].split("|"))


if __name__ == "__main__":
    unittest.main()
