import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HOOK = ROOT / "agents/hooks/guarda-escrita-papel.py"
RESTRITOS = ("yoda", "neo", "sherlock", "mcqueen", "tyrion", "spock")
LEITURA = tuple(f"mcp__ai-memory__memory_{n}" for n in
                ("query", "recent", "read_page", "briefing", "explore", "status", "handoff_list"))


def carregar(nome, caminho):
    spec = importlib.util.spec_from_file_location(nome, caminho)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GUARDA = carregar("guarda", HOOK)


def decidir_no_processo(payload):
    """Mesma decisão do hook sem subprocesso, para matrizes grandes; devolve o exit code."""
    with contextlib.redirect_stderr(io.StringIO()):
        try:
            GUARDA.decidir(payload)
        except SystemExit as e:
            return e.code
    return 0


def tools(nome):
    texto = (ROOT / f"clientes/claude/agents/{nome}.md").read_text()
    linha = next((x for x in texto.split("---")[1].splitlines() if x.startswith("tools:")), "")
    return {t.strip() for t in linha[len("tools:"):].split(",") if t.strip()}


class GuardaEscritaPapelTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.proj = Path(self._tmp.name).resolve() / "proj"
        for d in ("docs/adr", "docs/arquitetura", "docs/prd", ".contexto/relatorios", "src"):
            (self.proj / d).mkdir(parents=True)
        self.fora = Path(self._tmp.name).resolve() / "fora"
        self.fora.mkdir()

    def rodar(self, payload, env_projeto=True, bruto=None, home=None):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
        if env_projeto:
            env["CLAUDE_PROJECT_DIR"] = str(self.proj)
        if home is not None:
            env["HOME"] = str(home)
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

    def rodar_completo(self, payload, env_projeto=True, bruto=None):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
        if env_projeto:
            env["CLAUDE_PROJECT_DIR"] = str(self.proj)
        entrada = bruto if bruto is not None else json.dumps(payload)
        return subprocess.run([sys.executable, "-I", str(HOOK)], input=entrada, text=True,
                              capture_output=True, env=env, timeout=20)

    def permitido(self, papel, ferramenta, caminho):
        r = self.rodar_completo(self.chamada(papel, ferramenta, caminho))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr, "")

    def negado(self, papel, ferramenta, caminho, **kw):
        r = self.rodar_completo(self.chamada(papel, ferramenta, caminho), **kw)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertEqual(r.stdout, "")
        self.assertIn("BLOQUEADO (guarda-escrita-papel)", r.stderr)
        self.assertIn(str(papel).strip().lower().rsplit(":", 1)[-1], r.stderr.lower())
        self.assertRegex(r.stderr, r"BLOQUEADO \(guarda-escrita-papel\): \S+: .+")

    def test_fronteiras_permitidas_por_papel(self):
        casos = [("yoda", "docs/adr/adr-001.md"), ("yoda", "docs/arquitetura/x/y.md"),
                 ("yoda", ".contexto/t.md"), ("neo", ".contexto/relatorios/neo.md"),
                 ("neo", ".contexto/t.md"), ("sherlock", "docs/prd/p.md"), ("sherlock", ".contexto/t.md")]
        for papel, caminho in casos:
            with self.subTest(papel=papel, caminho=caminho):
                self.permitido(papel, "Write", caminho)
                self.permitido(papel, "Edit", str(self.proj / caminho))
                self.permitido(papel, "MultiEdit", caminho)
                self.permitido(papel, "NotebookEdit", caminho)

    def test_fora_da_fronteira_negado(self):
        casos = [("yoda", "src/app.py"), ("yoda", "docs/prd/p.md"), ("yoda", "README.md"),
                 ("neo", "docs/adr/a.md"), ("neo", "src/app.py"), ("sherlock", "docs/adr/a.md"),
                 ("sherlock", "src/a.py"), ("yoda", "docs/adr"), ("yoda", ".contexto")]
        for papel, caminho in casos:
            with self.subTest(papel=papel, caminho=caminho):
                for f in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
                    self.negado(papel, f, caminho)

    def test_sherlock_escreve_em_docs_cards(self):
        (self.proj / "docs/cards").mkdir(parents=True)
        for f in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
            with self.subTest(ferramenta=f):
                self.permitido("sherlock", f, "docs/cards/T-001.md")

    def test_fronteira_docs_cards_do_sherlock_nega_o_resto(self):
        (self.proj / "docs/cards").mkdir(parents=True)
        (self.proj / "docs/cardsx").mkdir()
        for papel, caminho in [("sherlock", "docs/cardsx/a.md"), ("sherlock", "docs/roadmap.md"),
                               ("yoda", "docs/cards/T-001.md")]:
            with self.subTest(papel=papel, caminho=caminho):
                self.negado(papel, "Write", caminho)

    def test_docs_cards_symlink_para_fora_e_negado_ao_sherlock(self):
        (self.proj / "docs/cards").symlink_to(self.fora)
        self.negado("sherlock", "Write", "docs/cards/T-001.md")

    def test_papeis_consultivos_nao_escrevem_nem_no_contexto(self):
        for papel in ("mcqueen", "atlas", "horus", "spock"):
            for f in ("Write", "Edit", "NotebookEdit", "MultiEdit"):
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

    def test_bash_livre_so_para_neo(self):
        for papel in ("yoda", "sherlock", "mcqueen", "tyrion", "spock", "atlas", "horus"):
            with self.subTest(papel=papel):
                rc, _ = self.rodar(self.bash(papel, "ls"))
                self.assertEqual(rc, 2)
        for cmd in ("git log", "ls"):
            rc, err = self.rodar(self.bash("neo", cmd))
            self.assertEqual(rc, 0, err)

    def bash(self, papel, comando):
        p = self.chamada(papel, "Bash")
        p["tool_input"] = {"command": comando}
        return p

    def preparar_acervo(self):
        (self.proj / "scripts").mkdir(exist_ok=True)
        (self.proj / "scripts/acervo.py").write_text("print('ok')\n")
        (self.proj / ".acervo.json").write_text("{}")

    def test_bash_acervo_global_restringe_caminho_raiz_e_operacoes(self):
        home = self.fora / "home"
        script = home / ".agents/templates/acervo/acervo.py"
        script.parent.mkdir(parents=True)
        script.write_text("")
        cmd = f"python3 -I {script} --global"
        self.assertEqual(self.rodar(self.bash("yoda", cmd + ' buscar "teste"'), home=home)[0], 0)
        self.assertEqual(self.rodar(self.bash("tyrion", cmd + " verificar"), home=home)[0], 0)
        for caso in (cmd + " verificar", cmd + " buscar teste --vault outro",
                     cmd + " buscar teste --lock outro", cmd + " ler guia --repositorio-acervo outro",
                     cmd.replace("-I ", "") + " buscar teste", cmd.replace(str(home), str(self.proj)) + " buscar teste"):
            with self.subTest(caso=caso):
                self.assertEqual(self.rodar(self.bash("yoda", caso), home=home)[0], 2)
        fora = self.bash("yoda", cmd + " buscar teste")
        fora["cwd"] = str(self.fora)
        self.assertEqual(self.rodar(fora, home=home)[0], 2)
        script.unlink()
        script.symlink_to(self.proj / "src")
        self.assertEqual(self.rodar(self.bash("yoda", cmd + " buscar teste"), home=home)[0], 2)
        script.unlink()
        instalado = script.parent.rename(self.fora / "repositorio")
        (instalado / "acervo.py").write_text("")
        script.parent.symlink_to(instalado, target_is_directory=True)
        self.assertEqual(self.rodar(self.bash("yoda", cmd + " buscar teste"), home=home)[0], 2)

    def test_yoda_bash_acervo_exige_cwd_raiz_e_script_regular(self):
        cmd = "python3 scripts/acervo.py inicio"
        self.assertEqual(self.rodar(self.bash("yoda", cmd))[0], 2)  # sem scripts/acervo.py
        self.preparar_acervo()
        self.assertEqual(self.rodar(self.bash("yoda", cmd))[0], 0)
        for cwd in (self.proj / "docs/adr", self.fora):
            with self.subTest(cwd=str(cwd)):
                p = self.bash("yoda", cmd)
                p["cwd"] = str(cwd)
                self.assertEqual(self.rodar(p)[0], 2)
        (self.proj / ".acervo.json").unlink()
        self.assertEqual(self.rodar(self.bash("yoda", cmd))[0], 2)  # projeto sem acervo
        (self.proj / ".acervo.json").write_text("{}")
        (self.proj / "scripts/acervo.py").unlink()
        os.symlink(self.fora / "x.py", self.proj / "scripts/acervo.py")
        (self.fora / "x.py").write_text("")
        self.assertEqual(self.rodar(self.bash("yoda", cmd))[0], 2)  # script symlink

    def test_yoda_bash_so_consulta_ao_acervo(self):
        self.preparar_acervo()
        ok = ["python3 scripts/acervo.py inicio", "python3 scripts/acervo.py buscar \"retentativa idempotência\"",
              "python3 scripts/acervo.py ler \"Engenharia/Conceitos/Testes.md\" --secao \"Contrato\"",
              "  python3 scripts/acervo.py ler ebook/076.md  "]
        for cmd in ok:
            with self.subTest(cmd=cmd):
                rc, err = self.rodar(self.bash("yoda", cmd))
                self.assertEqual(rc, 0, err)
        ruim = ["ls", "python3 scripts/acervo.py verificar", "python3 scripts/acervo.py", "python3 scripts/acervo.pyx ler a",
                "python3 scripts/acervo.py ler a; rm -rf /", "python3 scripts/acervo.py ler a && id",
                "python3 scripts/acervo.py ler a | sh", "python3 scripts/acervo.py ler a > x", "python3 scripts/acervo.py ler $(id)",
                "python3 scripts/acervo.py ler `id`", "python3 scripts/acervo.py ler a\nid", "python3 scripts/acervo.py ler a \\\nid",
                "python3 scripts/acervo.py ler a &", "python3 scripts/acervo.py ler <x", "python3 ./scripts/acervo.py ler a",
                "cd / && python3 scripts/acervo.py ler a", "python3 scripts/acervo.py ler {1..999999999}",
                "python3 scripts/acervo.py ler *", "python3 scripts/acervo.py ler ~/x", "python3 scripts/acervo.py ler a?",
                "python3 scripts/acervo.py ler [a]", "python3 scripts/acervo.py ler a\tb", "PYTHONPATH=x python3 scripts/acervo.py ler a"]
        for cmd in ruim:
            with self.subTest(cmd=cmd):
                rc, err = self.rodar(self.bash("yoda", cmd))
                self.assertEqual(rc, 2, err)
                self.assertIn("acervo.py", err)
        for entrada in (None, {}, {"command": 5}):
            with self.subTest(entrada=entrada):
                p = self.chamada("yoda", "Bash")
                p["tool_input"] = entrada
                self.assertEqual(self.rodar(p)[0], 2)

    def test_papeis_livres_e_sessao_principal_nao_sao_afetados(self):
        for papel in (None, "severino", "jarvis", "patrick-jane", "zima-blue", "mr-robot", "oraculo",
                      "pessoal:severino", " Severino "):
            for f, entrada in (("Write", {"file_path": "src/a.py"}), ("Edit", {"file_path": "src/a.py"}),
                               ("Bash", {"command": "ls; rm x"}), ("Skill", {}), ("Agent", {}),
                               ("mcp__x__y", {}), ("mcp__ai-memory__memory_write_page", {"scope": "global"}),
                               ("mcp__ai-memory__memory_query", {"global": True})):
                with self.subTest(papel=papel, ferramenta=f):
                    p = self.chamada(papel, f)
                    p["tool_input"] = entrada
                    r = self.rodar_completo(p)
                    self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
        p = self.chamada(None, "Write", "src/a.py")
        p["agent_type"] = None  # null é sessão principal
        self.assertEqual(self.rodar(p)[0], 0)

    # --- papel desconhecido: somente leitura (T4) ---
    DESCONHECIDOS = ("atlas", "horus", "general-purpose", "Explore", "Plan", "claude-code-guide",
                     "desconhecido", "yoda2", "yoda:", "severino:x", "", "   ", 5, 0, False, True,
                     [], ["severino"], {}, {"a": "severino"}, "x y\nz")

    def test_desconhecido_le(self):
        for papel in self.DESCONHECIDOS:
            for f in ("Read", "Grep", "Glob", "WebFetch", "WebSearch", "TodoWrite"):
                with self.subTest(papel=papel, ferramenta=f):
                    p = self.chamada(None, f, "/qualquer/lugar")
                    p["agent_type"] = papel
                    r = self.rodar_completo(p)
                    self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_desconhecido_nega_o_resto(self):
        self.preparar_acervo()
        casos = [("Write", {"file_path": ".contexto/t.md"}), ("Edit", {"file_path": "docs/a.md"}),
                 ("MultiEdit", {"file_path": "docs/a.md"}), ("NotebookEdit", {"notebook_path": "docs/a.ipynb"}),
                 ("Bash", {"command": "python3 scripts/acervo.py inicio"}), ("Bash", {"command": "ls"}),
                 ("Skill", {}), ("Agent", {}), ("Task", {}), ("Monitor", {}), ("ToolSearch", {}),
                 ("mcp__x__y", {})] + [(m, {}) for m in LEITURA]
        for papel in self.DESCONHECIDOS:
            for f, entrada in casos:
                with self.subTest(papel=papel, ferramenta=f):
                    p = self.chamada(None, f)
                    p["agent_type"] = papel
                    p["tool_input"] = entrada
                    r = self.rodar_completo(p)
                    self.assertEqual(r.returncode, 2, r.stderr)
                    self.assertRegex(r.stderr, r"^BLOQUEADO \(guarda-escrita-papel\): \S+: .+")
                    self.assertIn("papel desconhecido; adicione-o a CONHECIDOS", r.stderr)
                    self.assertEqual(len(r.stderr.strip().splitlines()), 1)

    def test_fail_closed_com_papel_desconhecido_e_payload_quebrado(self):
        for bruto in ('{"agent_type": "general-purpose", ', '{"agent_type":"atlas" lixo',
                      '{"agent_type": "plugin:spock", ', '{"agent_type": "tyrion"',
                      '{"agent_type": "severino", "x": {"agent_type": "yoda"', '["agent_type": "Explore"]',
                      '[{"agent_type": "yoda"}]'):
            with self.subTest(bruto=bruto):
                self.assertEqual(self.rodar(None, bruto=bruto)[0], 2)
        for bruto in ('{"agent_type": "plugin:Severino", ', '{"agent_type": "oraculo" lixo'):
            with self.subTest(bruto=bruto):
                self.assertEqual(self.rodar(None, bruto=bruto)[0], 0)

    def test_erro_interno_com_papel_desconhecido_nega(self):
        p = self.chamada("general-purpose", "Write", "docs/adr/a.md")
        bruto = json.dumps(p)[:-1] + ', "x": ' + "[" * 100000 + "]" * 100000 + "}"
        self.assertEqual(self.rodar(None, bruto=bruto)[0], 2)

    # --- Bash de acervo por papel (T1, T2, T7) ---
    def test_bash_acervo_por_papel(self):
        self.preparar_acervo()
        permitidos = {"yoda": {"buscar", "ler", "inicio"}, "tyrion": {"verificar", "ler", "buscar"},
                      "sherlock": {"verificar", "buscar", "ler", "inicio"},
                      "mcqueen": {"verificar", "buscar", "ler", "inicio"},
                      "spock": {"verificar", "buscar", "ler", "inicio"}}
        for papel, subs in permitidos.items():
            for sub in ("verificar", "buscar", "ler", "inicio", "gravar", "sincronizar"):
                for cmd in (f"python3 scripts/acervo.py {sub}", f'python3 scripts/acervo.py {sub} "a b"'):
                    with self.subTest(papel=papel, cmd=cmd):
                        rc, err = self.rodar(self.bash(papel, cmd))
                        self.assertEqual(rc, 0 if sub in subs else 2, err)

    def test_bash_acervo_variacoes_negadas(self):
        self.preparar_acervo()
        c = "python3 scripts/acervo.py ler a"
        ruim = [c + s for s in ("; id", " && id", " | sh", " > x", " < x", " $(id)", " `id`", "\nid",
                                " \\\nid", " &", " {1..9}", " *", " ~/x", " a?", " [a]", "\tb", " $HOME",
                                " \x00", " (a)", "\rid")]
        ruim += ["ls", "python3 scripts/acervo.py", "python3 scripts/acervo.pyx ler a",
                 "python3 scripts/acervo.py lerx a", "python3 ./scripts/acervo.py ler a", "cd / && " + c,
                 "PYTHONPATH=x " + c, "python3 -c 1 scripts/acervo.py ler a", "python scripts/acervo.py ler a",
                 "python3 /x/scripts/acervo.py ler a"]
        for papel in ("tyrion", "sherlock", "mcqueen", "spock"):
            for cmd in ruim:
                with self.subTest(papel=papel, cmd=cmd):
                    rc, err = self.rodar(self.bash(papel, cmd))
                    self.assertEqual(rc, 2, err)
                    self.assertIn("acervo.py", err)
            for entrada in (None, {}, {"command": 5}, {"command": [c]}, "x"):
                with self.subTest(papel=papel, entrada=entrada):
                    p = self.chamada(papel, "Bash")
                    p["tool_input"] = entrada
                    self.assertEqual(self.rodar(p)[0], 2)

    def test_bash_acervo_exige_cwd_script_e_marcador_por_papel(self):
        cmd = "python3 scripts/acervo.py ler a"
        for papel in ("tyrion", "sherlock", "mcqueen", "spock"):
            with self.subTest(papel=papel):
                for nome in ("scripts/acervo.py", ".acervo.json"):
                    if (self.proj / nome).is_symlink() or (self.proj / nome).exists():
                        (self.proj / nome).unlink()
                self.assertEqual(self.rodar(self.bash(papel, cmd))[0], 2)  # script ausente
                self.preparar_acervo()
                self.assertEqual(self.rodar(self.bash(papel, cmd))[0], 0)
                for cwd in (self.proj / "docs", self.fora, "", 5):
                    p = self.bash(papel, cmd)
                    p["cwd"] = str(cwd) if isinstance(cwd, Path) else cwd
                    self.assertEqual(self.rodar(p)[0], 2, cwd)
                (self.proj / ".acervo.json").unlink()
                self.assertEqual(self.rodar(self.bash(papel, cmd))[0], 2)
                (self.proj / ".acervo.json").write_text("{}")
                (self.proj / "scripts/acervo.py").unlink()
                (self.fora / "x.py").write_text("")
                os.symlink(self.fora / "x.py", self.proj / "scripts/acervo.py")
                self.assertEqual(self.rodar(self.bash(papel, cmd))[0], 2)

    # --- Bash do Spock: coletor instalado (T3) ---
    def preparar_monitor(self, criar=True):
        self.home = Path(self._tmp.name).resolve() / "home"
        self.monitor = self.home / ".agents/scripts/monitor-tokens.py"
        self.monitor.parent.mkdir(parents=True, exist_ok=True)
        if criar:
            self.monitor.write_text("")
        return f"python3 {self.monitor} --somente-relatorio"

    def com_home(self, papel, comando, home=None, cwd=None):
        p = self.bash(papel, comando)
        if cwd is not None:
            p["cwd"] = cwd
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(self.proj), "HOME": str(home or self.home)}
        r = subprocess.run([sys.executable, "-I", str(HOOK)], input=json.dumps(p), text=True,
                           capture_output=True, env=env, timeout=20)
        return r.returncode, r.stderr

    def test_spock_monitor_permitido(self):
        base = self.preparar_monitor()
        for sufixo in ("", " --json", " --dias 1", " --dias 7", " --dias 10", " --dias 89", " --dias 90",
                       " --json --dias 7"):
            with self.subTest(sufixo=sufixo):
                rc, err = self.com_home("spock", base + sufixo, cwd=str(self.fora))  # sem checagem de cwd
                self.assertEqual(rc, 0, err)

    def test_spock_monitor_variacoes_negadas(self):
        base = self.preparar_monitor()
        ruim = [base + s for s in (
            " --dias 0", " --dias 91", " --dias 07", " --dias 100", " --dias -1", " --dias", " --dias=7",
            " --dias 7 --dias 7", " --dias 7 --json", " --json --json", " --registrar-resultado",
            " --registrar-fluxo", " --json --registrar-resultado x", " --backup x", " extra", "; id",
            " && id", " | sh", " > x", " $(id)", " `id`", "\nid", " \\\nid", " &", " --dias $N",
            " --dias \u0667", " --dias 7\u0667")]
        m = self.monitor
        ruim += [f"python3 {m}", f"python3 {m} --json", f"python3 {m} --json --somente-relatorio",
                 f"python3 -I {m} --somente-relatorio", f"python {m} --somente-relatorio", f"{m} --somente-relatorio",
                 "python3 ~/.agents/scripts/monitor-tokens.py --somente-relatorio",
                 "python3 $HOME/.agents/scripts/monitor-tokens.py --somente-relatorio",
                 "python3 __HOME__/.agents/scripts/monitor-tokens.py --somente-relatorio",
                 "python3 agents/scripts/monitor-tokens.py --somente-relatorio",
                 f"python3 {self.fora}/.agents/scripts/monitor-tokens.py --somente-relatorio",
                 f"python3 {m}x --somente-relatorio", "ls", "git log"]
        for cmd in ruim:
            with self.subTest(cmd=cmd):
                rc, err = self.com_home("spock", cmd)
                self.assertEqual(rc, 2, err)

    def test_spock_monitor_exige_script_regular_sem_symlink(self):
        base = self.preparar_monitor(criar=False)
        self.assertEqual(self.com_home("spock", base)[0], 2)  # ausente
        self.monitor.mkdir()
        self.assertEqual(self.com_home("spock", base)[0], 2)  # diretório
        self.monitor.rmdir()
        (self.fora / "m.py").write_text("")
        self.monitor.symlink_to(self.fora / "m.py")
        self.assertEqual(self.com_home("spock", base)[0], 2)  # script symlink
        self.monitor.unlink()
        self.monitor.parent.rmdir()
        (self.fora / "monitor-tokens.py").write_text("")
        self.monitor.parent.symlink_to(self.fora)
        self.assertEqual(self.com_home("spock", base)[0], 2)  # pai symlink

    def test_spock_monitor_home_symlink_aceito_e_home_inseguro_negado(self):
        self.preparar_monitor()
        elo = self.home.parent / "elo"
        elo.symlink_to(self.home)
        cmd = f"python3 {elo}/.agents/scripts/monitor-tokens.py --somente-relatorio"
        self.assertEqual(self.com_home("spock", cmd, home=elo)[0], 0)
        for nome in ("a b", "a;b", "a$b"):
            home = self.home.parent / nome
            (home / ".agents/scripts").mkdir(parents=True)
            (home / ".agents/scripts/monitor-tokens.py").write_text("")
            cmd = f"python3 {home}/.agents/scripts/monitor-tokens.py --somente-relatorio"
            with self.subTest(home=nome):
                self.assertEqual(self.com_home("spock", cmd, home=home)[0], 2)

    def test_monitor_so_para_spock(self):
        base = self.preparar_monitor()
        for papel in ("yoda", "tyrion", "sherlock", "mcqueen", "atlas", "general-purpose"):
            with self.subTest(papel=papel):
                self.assertEqual(self.com_home(papel, base)[0], 2)

    # --- escrita do Tyrion (T2) ---
    def test_tyrion_escreve_na_fronteira(self):
        for caminho in ("docs/a.md", "docs/c4/x.puml", "docs/adr/a.md", ".contexto/t.md", "README.md",
                        "CHANGELOG.md", str(self.proj / "README.md"), "docs/../CHANGELOG.md"):
            for f in ("Write", "Edit", "MultiEdit"):
                with self.subTest(caminho=caminho, ferramenta=f):
                    self.permitido("tyrion", f, caminho)

    def test_tyrion_fora_da_fronteira(self):
        for caminho in ("scripts/acervo.py", ".acervo.json", "src/a.py", "AGENTS.md", "CLAUDE.md",
                        "readme.md", "src/README.md", "README.md/x", "CHANGELOG.md.bak", "docs", ".contexto",
                        "../fora/README.md", str(self.fora / "README.md"), "docs/../scripts/acervo.py",
                        ".contexto/.docflow/x.json", ".claude/settings.json"):
            with self.subTest(caminho=caminho):
                self.negado("tyrion", "Write", caminho)

    def test_tyrion_arquivo_da_raiz_ou_docs_symlink_negado(self):
        (self.proj / "scripts").mkdir()
        (self.proj / "scripts/acervo.py").write_text("")
        (self.proj / "README.md").symlink_to("scripts/acervo.py")
        (self.proj / "CHANGELOG.md").symlink_to(self.fora / "c.md")
        for caminho in ("README.md", "CHANGELOG.md", "scripts/acervo.py"):
            self.negado("tyrion", "Write", caminho)
        (self.proj / "docs/s").symlink_to(self.proj / "scripts")
        self.negado("tyrion", "Write", "docs/s/acervo.py")

    def test_tyrion_segredo_no_contexto_negado(self):
        p = self.com_entrada("tyrion", "Write", ".contexto/q.md", content="ghp_" + "a" * 24)
        self.assertEqual(self.rodar(p)[0], 2)

    def test_arquivos_da_raiz_so_para_tyrion(self):
        for papel in ("yoda", "neo", "sherlock", "mcqueen", "spock"):
            for caminho in ("README.md", "CHANGELOG.md"):
                self.negado(papel, "Write", caminho)

    def test_tyrion_nao_escreve_definicoes_nem_regras(self):
        for caminho in ("docs/agentes/yoda.md", "docs/agentes/a/b/c.md", "docs/agentes", "docs/Agentes/x.md",
                        "docs/AGENTES/x.md", "docs/rules.md", "docs/RULES.md", "docs/Rules.MD",
                        "docs/guias/../agentes/x.md", str(self.proj / "docs/agentes/x.md")):
            for f in ("Write", "Edit", "MultiEdit"):
                with self.subTest(caminho=caminho, ferramenta=f):
                    self.negado("tyrion", f, caminho)
        for caminho in ("docs/guias/x.md", "docs/guias/rules.md", "docs/guias/agentes/x.md",
                        "docs/agentes-x.md", "docs/rules.md.bak"):
            with self.subTest(caminho=caminho):
                self.permitido("tyrion", "Write", caminho)

    def test_tyrion_protegidos_por_symlink_negados(self):
        (self.proj / "docs/guias").mkdir()
        (self.proj / "docs/agentes").symlink_to("guias")
        self.negado("tyrion", "Write", "docs/agentes/x.md")  # nome protegido apontando para fora dele
        (self.proj / "docs/agentes").unlink()
        (self.proj / "docs/agentes").mkdir()
        (self.proj / "docs/guias/atalho").symlink_to("../agentes")
        self.negado("tyrion", "Write", "docs/guias/atalho/x.md")

    def test_memoria_reasoning_so_minimal(self):
        for papel in RESTRITOS:
            for f in LEITURA:
                for valor, esperado in ((None, 0), ("minimal", 0), ("low", 2), ("medium", 2), ("high", 2),
                                        ("max", 2), ("MINIMAL", 2), (" minimal", 2), ("", 2), (False, 2),
                                        (0, 2), ([], 2), ({}, 2)):
                    with self.subTest(papel=papel, ferramenta=f, valor=valor):
                        p = self.chamada(papel, f)
                        p["tool_input"] = {"reasoning": valor}
                        self.assertEqual(decidir_no_processo(p), esperado)
        p = self.chamada("severino", LEITURA[0])
        p["tool_input"] = {"reasoning": "max"}
        self.assertEqual(self.rodar(p)[0], 0)

    # --- ai-memory (T7) ---
    def test_memoria_leitura_para_restritos(self):
        for papel in RESTRITOS + ("plugin:Yoda",):
            for f in LEITURA:
                for entrada in ({}, {"query": "x", "answer": False, "global": None, "scopes": [],
                                     "any_owner": False}):
                    with self.subTest(papel=papel, ferramenta=f, entrada=entrada):
                        p = self.chamada(papel, f)
                        p["tool_input"] = entrada
                        r = self.rodar_completo(p)
                        self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_memoria_argumentos_amplos_negados(self):
        for papel in RESTRITOS:
            for f in LEITURA:
                for campo in ("answer", "global", "scopes", "any_owner"):
                    for valor in (True, 1, 0, "", "false", {}, [{}], ["x"]):
                        with self.subTest(papel=papel, ferramenta=f, campo=campo, valor=valor):
                            p = self.chamada(papel, f)
                            p["tool_input"] = {campo: valor}
                            self.assertEqual(decidir_no_processo(p), 2)
                for entrada in (None, "x", [], 5):
                    with self.subTest(papel=papel, ferramenta=f, entrada=entrada):
                        p = self.chamada(papel, f)
                        p["tool_input"] = entrada
                        self.assertEqual(decidir_no_processo(p), 2)
        p = self.chamada("neo", LEITURA[0])
        p["tool_input"] = {"global": True}
        self.assertEqual(self.rodar(p)[0], 2)
        del p["tool_input"]
        self.assertEqual(self.rodar(p)[0], 2)

    def test_memoria_escrita_outro_servidor_e_nome_parecido_negados(self):
        q = "mcp__ai-memory__memory_query"
        nomes = ["mcp__ai-memory__memory_write_page", "mcp__ai-memory__memory_delete_page",
                 "mcp__ai-memory__memory_handoff_begin", "mcp__ai-memory__memory_handoff_accept",
                 "mcp__ai-memory__memory_feedback", "mcp__ai-memory__memory_consolidate",
                 "mcp__ai-memory__memory_message_pop", "mcp__ai-memory__memory_read_session_observations",
                 "mcp__ai-memory-x__memory_query", "mcp__x__memory_query", q.upper(), "Mcp__ai-memory__memory_query",
                 "mcp__ai-memory__Memory_query", " " + q, q + " ", q + "\n", q + "x", "memory_query",
                 "mcp__plugin_x_ai-memory__memory_query", "mcp__ai-memory__*"]
        for papel in RESTRITOS:
            for f in nomes:
                with self.subTest(papel=papel, ferramenta=f):
                    p = self.chamada(papel, f)
                    self.assertEqual(decidir_no_processo(p), 2)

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
        base = {"yoda": {"Read", "Grep", "Glob", "Write", "Edit", "Bash"},
                "neo": {"Read", "Grep", "Glob", "Bash"}, "spock": {"Read", "Grep", "Glob", "Bash"},
                "sherlock": {"Read", "Grep", "Glob", "Write", "Edit", "Bash"},
                "mcqueen": {"Read", "Grep", "Glob", "Bash"},
                "tyrion": {"Read", "Grep", "Glob", "Write", "Bash"},
                "mr-robot": {"Read", "Grep", "Glob", "Edit", "Write", "Bash"}}
        for nome, ferramentas in base.items():
            with self.subTest(nome=nome):
                t = tools(nome)
                self.assertEqual({x for x in t if not x.startswith("mcp__")}, ferramentas)
                figma = {f"mcp__Figma__{n}" for n in ("generate_diagram", "get_figjam", "get_metadata", "get_screenshot")}
                extras = figma if nome == "tyrion" else set()  # v1.13.0 fatia 2 (rascunho)
                self.assertEqual({x for x in t if x.startswith("mcp__")}, set(LEITURA) | extras)
        self.assertFalse((ROOT / "agents/agentes/ultron").exists())

    def test_registrado_no_settings_do_claude(self):
        cfg = json.loads((ROOT / "clientes/claude/settings.json").read_text())
        grupos = [g for g in cfg["hooks"]["PreToolUse"]
                  if any("guarda-escrita-papel" in h["command"] for h in g["hooks"])]
        self.assertEqual(len(grupos), 1)
        self.assertEqual(grupos[0]["matcher"], "")  # todas as ferramentas (allowlist no hook)

    # --- modelo allowlist (parecer Neo M1) ---
    def test_ferramentas_fora_da_allowlist_negadas_para_restritos(self):
        for papel in RESTRITOS + ("atlas", "horus"):
            for f in ("Monitor", "PowerShell", "mcp__x__y", "Agent", "Task", "Skill", "ToolSearch_inexistente", "WebFetchX"):
                with self.subTest(papel=papel, ferramenta=f):
                    r = self.rodar_completo(self.chamada(papel, f))
                    self.assertEqual(r.returncode, 2, r.stderr)
                    self.assertIn("BLOQUEADO (guarda-escrita-papel)", r.stderr)

    def test_leitura_permitida_para_restritos(self):
        for papel in RESTRITOS + ("atlas", "horus"):
            for f in ("Read", "Grep", "Glob", "WebFetch", "WebSearch", "TodoWrite"):
                with self.subTest(papel=papel, ferramenta=f):
                    r = self.rodar_completo(self.chamada(papel, f, "/qualquer/lugar"))
                    self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_livres_e_sessao_principal_com_qualquer_ferramenta(self):
        for papel in (None, "severino", "mr-robot"):
            for f in ("Monitor", "PowerShell", "mcp__x__y", "Agent"):
                with self.subTest(papel=papel, ferramenta=f):
                    r = self.rodar_completo(self.chamada(papel, f))
                    self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_tool_name_ausente_ou_invalido_nega_para_restrito(self):
        for nome in (None, "", 5, ["Write"]):
            with self.subTest(nome=nome):
                p = self.chamada("yoda", "Write", "docs/adr/a.md")
                if nome is None:
                    del p["tool_name"]
                else:
                    p["tool_name"] = nome
                self.assertEqual(self.rodar(p)[0], 2)

    def test_nome_da_ferramenta_sem_diferenciar_caixa(self):
        self.negado("yoda", "write", "src/a.py")
        self.negado("yoda", "WRITE", "src/a.py")
        self.negado("yoda", "multiedit", "src/a.py")
        self.permitido("yoda", "WRITE", "docs/adr/a.md")
        r = self.rodar(self.chamada("yoda", "bash", command="ls"))
        self.assertEqual(r[0], 2)
        r = self.rodar(self.chamada("neo", "BASH", command="ls"))
        self.assertEqual(r[0], 0)

    # --- campos de caminho (parecer Patrick) ---
    def test_todos_os_campos_de_caminho_sao_validados(self):
        def p(**campos):
            q = self.chamada("yoda", "Write")
            q["tool_input"] = campos
            return q
        dentro, fora = "docs/adr/a.md", "src/a.py"
        casos = [
            (p(file_path=dentro, notebook_path=fora), 2), (p(file_path=fora, path=dentro), 2),
            (p(file_path=dentro, path=fora), 2), (p(file_path=dentro, notebook_path=dentro, path=dentro), 0),
            (p(file_path=dentro, edits=[{"file_path": dentro}, {"file_path": fora}]), 2),
            (p(file_path=dentro, edits=[{"file_path": dentro}]), 0),
            (p(file_path=dentro, edits=[{"old_string": "a"}]), 0),
            (p(file_path=dentro, edits="x"), 2), (p(file_path=dentro, edits=[5]), 2),
            (p(file_path=dentro, path=7), 2), (p(path=fora), 2), (p(path=dentro), 0),
        ]
        for payload, esperado in casos:
            with self.subTest(entrada=payload["tool_input"]):
                self.assertEqual(self.rodar(payload)[0], esperado)

    def test_multiedit_com_edits_por_arquivo(self):
        q = self.chamada("sherlock", "MultiEdit", "docs/prd/a.md")
        q["tool_input"]["edits"] = [{"file_path": "docs/prd/b.md"}, {"file_path": "src/x.py"}]
        self.assertEqual(self.rodar(q)[0], 2)

    # --- diretório permitido não pode ser symlink (Neo B2) ---
    def test_prefixo_permitido_symlink_dentro_da_raiz_e_negado(self):
        import shutil
        (self.proj / ".claude").mkdir()
        shutil.rmtree(self.proj / "docs/adr")
        (self.proj / "docs/adr").symlink_to("../.claude")
        self.negado("yoda", "Write", "docs/adr/settings.json")
        self.negado("yoda", "Write", ".claude/settings.json")

    def test_pai_do_prefixo_symlink_e_negado(self):
        import shutil
        (self.proj / "outro").mkdir()
        shutil.rmtree(self.proj / "docs/prd")
        shutil.rmtree(self.proj / "docs/adr")
        shutil.rmtree(self.proj / "docs/arquitetura")
        shutil.rmtree(self.proj / "docs")
        (self.proj / "outro/prd").mkdir()
        (self.proj / "docs").symlink_to("outro")
        self.negado("sherlock", "Write", "docs/prd/a.md")

    # --- caracterização (parecer Patrick) ---
    def test_bash_de_neo_com_escrita_passa_limite_documentado(self):
        for cmd in ("echo x > src/a.py", "tee src/a.py", "sed -i s/a/b/ src/a.py"):
            with self.subTest(cmd=cmd):
                r = self.rodar_completo(self.bash("neo", cmd))
                self.assertEqual(r.returncode, 0, r.stderr)

    def test_normalizacao_do_agent_type(self):
        for valor, bloqueia in ((" yoda ", True), ("a:b:yoda", True), ("yoda:", True), ("", True),
                                (None, False), ("YODA", True), ("yoda2", True), ("a:SEVERINO", False)):
            with self.subTest(agent_type=valor):
                p = self.chamada(None, "Write", "src/a.py")
                p["agent_type"] = valor
                self.assertEqual(self.rodar(p)[0], 2 if bloqueia else 0)

    def test_claude_project_dir_relativo_nega(self):
        env = {k: v for k, v in os.environ.items()}
        env["CLAUDE_PROJECT_DIR"] = "proj"
        r = subprocess.run([sys.executable, "-I", str(HOOK)], text=True, capture_output=True,
                           env=env, input=json.dumps(self.chamada("yoda", "Write", "docs/adr/a.md")),
                           timeout=20)
        self.assertEqual(r.returncode, 2, r.stderr)

    def test_file_path_ponto_ou_raiz_negado(self):
        for caminho in (".", "./", str(self.proj), "docs/adr/..", "docs/adr/."):
            with self.subTest(caminho=caminho):
                self.negado("yoda", "Write", caminho)

    def test_listas_do_hook_em_paridade_com_adaptadores(self):
        nomes = []
        for arq in (ROOT / "clientes/claude/agents").glob("*.md"):
            nomes.append(re.search(r"^name:\s*(\S+)\s*$", arq.read_text().split("---")[1], re.M).group(1))
        self.assertEqual(len(nomes), 11)
        self.assertEqual(set(nomes), GUARDA.CONHECIDOS - {"oraculo"})
        self.assertEqual(GUARDA.CONHECIDOS, GUARDA.PAPEIS_LIVRES | set(GUARDA.FRONTEIRAS))
        self.assertEqual(GUARDA.PAPEIS_LIVRES,
                         {"severino", "jarvis", "patrick-jane", "zima-blue", "mr-robot", "oraculo"})
        self.assertEqual(set(GUARDA.FRONTEIRAS), set(RESTRITOS))
        self.assertFalse(GUARDA.PAPEIS_LIVRES & set(GUARDA.FRONTEIRAS))
        self.assertEqual(GUARDA.BASH_LIVRE, {"neo"})
        self.assertEqual(set(GUARDA.BASH_POR_PAPEL), set(RESTRITOS) - {"neo"})
        self.assertEqual(GUARDA.MEMORIA_LEITURA, set(LEITURA))
        for papel in RESTRITOS:
            self.assertIn("Bash", tools(papel), papel)
            if not GUARDA.FRONTEIRAS[papel]:
                self.assertFalse(tools(papel) & {"Write", "Edit", "NotebookEdit", "MultiEdit"}, papel)

    def test_instalacao_do_spock_e_tyrion_casa_com_o_hook(self):
        """Simula a cópia do instalador (__HOME__ -> HOME) e executa o comando que o adaptador instalado cita."""
        base = self.preparar_monitor()
        inst = (ROOT / "manutencao/instalar.sh").read_text()
        copiar = next(x for x in inst.splitlines() if x.startswith("copiar() {"))
        for origem, destino in (("clientes/claude/agents", ".claude/agents"), ("agents/agentes", ".agents/agentes"),
                                ("agents/hooks", ".agents/hooks")):
            (self.home / destino).mkdir(parents=True)
            subprocess.run(["bash", "-c", f'set -euo pipefail\n{copiar}\ncopiar "$1/" "$2/"', "x",
                            str(ROOT / origem), str(self.home / destino)],
                           env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"}, check=True, capture_output=True)
        for rel in (".claude/agents/spock.md", ".agents/agentes/spock.md"):
            citado = re.search(r"`(python3 [^`]*monitor-tokens\.py --somente-relatorio[^`]*)`",
                               (self.home / rel).read_text())
            self.assertIsNotNone(citado, rel)
            self.assertNotIn("__HOME__", citado.group(1))
            rc, err = self.com_home("spock", citado.group(1))
            self.assertEqual(rc, 0, f"{rel}: {err}")
        instalado = self.home / ".agents/hooks/guarda-escrita-papel.py"
        self.assertEqual(instalado.read_bytes(), HOOK.read_bytes())
        for nome in ("spock", "tyrion"):
            self.assertIn("Bash", (self.home / f".claude/agents/{nome}.md").read_text().split("---")[1])
        self.assertIn(base.split()[1], (self.home / ".claude/agents/spock.md").read_text())

    def test_estado_docflow_fora_da_fronteira(self):
        (self.proj / ".contexto/.docflow").mkdir()
        for papel in ("yoda", "sherlock", "neo"):
            for ferramenta in ("Write", "Edit", "MultiEdit"):
                self.negado(papel, ferramenta, ".contexto/.docflow/x.json")
            self.negado(papel, "Write", ".contexto/.DocFlow/x.json")
        self.negado("yoda", "Write", str(self.proj / ".contexto/.docflow/estado.json"))
        self.permitido("yoda", "Write", ".contexto/quadro.md")

    def com_entrada(self, papel, ferramenta, caminho, **campos):
        p = self.chamada(papel, ferramenta, caminho)
        p["tool_input"].update(campos)
        return p

    def test_segredo_no_quadro_e_negado(self):
        segredos = ["AKIA" + "A" * 16, "ghp_" + "a" * 24, "-----BEGIN PRIVATE KEY-----"]
        for papel in ("yoda", "sherlock", "neo"):
            for segredo in segredos:
                p = self.com_entrada(papel, "Write", ".contexto/q.md", content="nota " + segredo)
                r = self.rodar_completo(p)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("segredo", r.stderr)
        p = self.com_entrada("neo", "Edit", ".contexto/q.md", new_string="x " + segredos[1])
        self.assertEqual(self.rodar_completo(p).returncode, 2)
        p = self.com_entrada("neo", "MultiEdit", ".contexto/q.md",
                         edits=[{"file_path": ".contexto/q.md", "new_string": segredos[0]}])
        p["tool_input"].pop("file_path", None)
        self.assertEqual(self.rodar_completo(p).returncode, 2)
        ok = self.com_entrada("neo", "Write", ".contexto/q.md", content="nota sem segredo")
        self.assertEqual(self.rodar_completo(ok).returncode, 0)

    def test_segredo_fora_do_quadro_nao_e_checado_pelo_hook(self):
        p = self.com_entrada("yoda", "Write", "docs/adr/a.md", content="-----BEGIN exemplo")
        self.assertEqual(self.rodar_completo(p).returncode, 0)

    def test_regex_de_segredo_em_paridade_com_contexto_tarefa(self):
        import importlib.util
        def carregar(nome, caminho):
            spec = importlib.util.spec_from_file_location(nome, caminho)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
        hook = carregar("hook_guarda", HOOK)
        ctx = carregar("ctx_tarefa", ROOT / "agents/scripts/contexto-tarefa.py")
        self.assertEqual([(r.pattern, r.flags) for r in hook.SEGREDOS],
                         [(r.pattern, r.flags) for r in ctx.SEGREDOS])


if __name__ == "__main__":
    unittest.main()
