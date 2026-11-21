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

    def test_bash_negado_exceto_neo_e_spock(self):
        for papel in ("yoda", "sherlock", "mcqueen", "atlas", "horus"):
            with self.subTest(papel=papel):
                rc, _ = self.rodar(self.chamada(papel, "Bash", command="ls"))
                self.assertEqual(rc, 2)
        for papel in ("neo", "spock"):
            with self.subTest(papel=papel):
                rc, err = self.rodar(self.chamada(papel, "Bash", command="git log"))
                self.assertEqual(rc, 0, err)

    def bash(self, papel, comando):
        p = self.chamada(papel, "Bash")
        p["tool_input"] = {"command": comando}
        return p

    def preparar_acervo(self):
        (self.proj / "scripts").mkdir(exist_ok=True)
        (self.proj / "scripts/acervo.py").write_text("print('ok')\n")
        (self.proj / ".acervo.json").write_text("{}")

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
        for papel in ("sherlock", "mcqueen"):
            rc, _ = self.rodar(self.bash(papel, "python3 scripts/acervo.py inicio"))
            self.assertEqual(rc, 2)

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
        self.assertEqual(tools("yoda"), {"Read", "Grep", "Glob", "Write", "Edit", "Bash"})  # Bash confinado ao acervo pelo hook
        self.assertEqual(tools("spock"), {"Read", "Grep", "Glob", "Bash"})
        self.assertNotIn("Bash", tools("tyrion"))
        self.assertEqual(tools("mcqueen"), {"Read", "Grep", "Glob"})
        self.assertFalse((ROOT / "agents/agentes/ultron").exists())

    def test_registrado_no_settings_do_claude(self):
        cfg = json.loads((ROOT / "clientes/claude/settings.json").read_text())
        grupos = [g for g in cfg["hooks"]["PreToolUse"]
                  if any("guarda-escrita-papel" in h["command"] for h in g["hooks"])]
        self.assertEqual(len(grupos), 1)
        self.assertEqual(grupos[0]["matcher"], "")  # todas as ferramentas (allowlist no hook)

    # --- modelo allowlist (parecer Neo M1) ---
    def test_ferramentas_fora_da_allowlist_negadas_para_restritos(self):
        for papel in ("yoda", "neo", "sherlock", "mcqueen", "atlas", "horus", "spock"):
            for f in ("Monitor", "PowerShell", "mcp__x__y", "Agent", "Task", "Skill", "ToolSearch_inexistente", "WebFetchX"):
                with self.subTest(papel=papel, ferramenta=f):
                    r = self.rodar_completo(self.chamada(papel, f))
                    self.assertEqual(r.returncode, 2, r.stderr)
                    self.assertIn("BLOQUEADO (guarda-escrita-papel)", r.stderr)

    def test_leitura_permitida_para_restritos(self):
        for papel in ("yoda", "neo", "sherlock", "mcqueen", "atlas", "horus", "spock"):
            for f in ("Read", "Grep", "Glob", "WebFetch", "WebSearch", "TodoWrite"):
                with self.subTest(papel=papel, ferramenta=f):
                    r = self.rodar_completo(self.chamada(papel, f, "/qualquer/lugar"))
                    self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_nao_restritos_e_sessao_principal_com_qualquer_ferramenta(self):
        for papel in (None, "severino", "tyrion"):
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
    def test_bash_de_neo_e_spock_com_escrita_passa_limite_documentado(self):
        for papel in ("neo", "spock"):
            for cmd in ("echo x > src/a.py", "tee src/a.py", "sed -i s/a/b/ src/a.py"):
                with self.subTest(papel=papel, cmd=cmd):
                    r = self.rodar_completo(self.chamada(papel, "Bash", command=cmd))
                    self.assertEqual(r.returncode, 0, r.stderr)

    def test_normalizacao_do_agent_type(self):
        for valor, restrito in ((" yoda ", True), ("a:b:yoda", True), ("yoda:", False),
                                ("", False), (None, False), ("YODA", True), ("yoda2", False)):
            with self.subTest(agent_type=valor):
                p = self.chamada(None, "Write", "src/a.py")
                p["agent_type"] = valor
                self.assertEqual(self.rodar(p)[0], 2 if restrito else 0)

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

    def test_adaptadores_alinhados_ao_hook(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("guarda", HOOK)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        def tools(nome):
            texto = (ROOT / f"clientes/claude/agents/{nome}.md").read_text()
            linha = next((x for x in texto.split("---")[1].splitlines() if x.startswith("tools:")), None)
            self.assertIsNotNone(linha, f"{nome} sem tools: explícito")
            return {t.strip() for t in linha[len("tools:"):].split(",") if t.strip()}
        esperado = {"neo": {"Read", "Grep", "Glob", "Bash"}, "sherlock": {"Read", "Grep", "Glob", "Write", "Edit"}}
        for nome, ferramentas in esperado.items():
            self.assertEqual(tools(nome), ferramentas)
        for papel in mod.FRONTEIRAS:
            if papel in {"atlas", "horus"}:  # extintos na v1.3.0; só restrição por compatibilidade
                self.assertFalse((ROOT / f"clientes/claude/agents/{papel}.md").exists())
                continue
            t = tools(papel)
            self.assertEqual("Bash" in t, papel in mod.BASH_PERMITIDO | mod.BASH_ACERVO, papel)
            if not mod.FRONTEIRAS[papel]:
                self.assertFalse(t & {"Write", "Edit", "NotebookEdit", "MultiEdit"}, papel)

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
