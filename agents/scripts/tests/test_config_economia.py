import json
import os
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


class ConfiguracaoEconomiaTests(unittest.TestCase):
    def test_settings_claude_define_esforco_medium(self):
        settings = json.loads((ROOT / "clientes/claude/settings.json").read_text())
        # effortLevel define o padrão da sessão; a variável CLAUDE_CODE_EFFORT_LEVEL venceria o effort do frontmatter
        # dos subagentes (Neo e Mr. Robot em high) e por isso não pode estar no env.
        self.assertEqual(settings["effortLevel"], "medium")
        self.assertNotIn("CLAUDE_CODE_EFFORT_LEVEL", settings.get("env", {}))

    def test_sessao_principal_claude_usa_sonnet(self):
        settings = json.loads((ROOT / "clientes/claude/settings.json").read_text())
        self.assertEqual(settings["model"], "sonnet")

    def test_memoria_fecha_por_padrao_e_so_aprova_leitura(self):
        config = tomllib.loads((ROOT / "clientes/codex/config.toml").read_text())
        servidor = config["mcp_servers"]["ai-memory"]
        self.assertEqual(servidor["default_tools_approval_mode"], "prompt")
        aprovadas = {n for n, c in servidor["tools"].items() if c["approval_mode"] == "approve"}
        self.assertEqual(aprovadas, {
            "memory_query", "memory_recent", "memory_status", "memory_read_page", "memory_handoff_list",
            "memory_message_list", "memory_briefing", "memory_explore", "memory_read_session_observations", "memory_lint"})

    def test_guarda_gitleaks_codex_so_no_bash(self):
        hooks = json.loads((ROOT / "clientes/codex/hooks.json").read_text())["hooks"]["PreToolUse"]
        grupos = [g for g in hooks if any("guarda-push-gitleaks" in h["command"] for h in g["hooks"])]
        self.assertEqual([g["matcher"] for g in grupos], ["^Bash$"])

    def test_sincronizacao_automatica_nao_faz_push_em_main(self):
        import re
        diario = (ROOT / "manutencao/sincronizar-diario.sh").read_text()
        hook = (ROOT / "agents/hooks/sincronizar-config.sh").read_text()
        self.assertNotRegex(diario, r"push[^\n]*(HEAD:main|origin main)")
        self.assertIn('push -q -u origin "$nova"', diario)
        self.assertIn("--ff-only", diario)
        codigo_hook = "\n".join(l for l in hook.splitlines() if not l.lstrip().startswith("#"))
        for proibido in ("git push", "git commit", "exportar.sh"):
            self.assertNotIn(proibido, codigo_hook)

    def test_pentest_roda_so_sob_demanda_e_fecha_em_falha(self):
        import re
        texto = (ROOT / "agents/templates/ci/pentest.yml").read_text()
        bloco_on = texto.split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
        gatilhos = set(re.findall(r"(?m)^  ([a-z_]+):", bloco_on))
        self.assertEqual(gatilhos, {"workflow_dispatch", "pull_request"})
        self.assertRegex(bloco_on, r"pull_request:\n    types: \[labeled\]")
        self.assertRegex(texto, r"(?m)^permissions:\n  contents: read\n")
        self.assertRegex(texto, r"if: \$\{\{ always\(\) \}\}\n        run: scripts/pentest/ambiente-down.sh")
        for job in ("preflight", "gates-estaticos", "pentest"):
            self.assertIn(f"needs.{job}.result", texto)
        self.assertIn("@sha256:[0-9a-f]{64}", texto)
        self.assertNotRegex(texto, r"(?m)^  push:")
        self.assertIn('"$BASE_REF" != "$PADRAO"', texto)
        self.assertEqual(texto.count("path: base"), 2)

    def test_skill_pentest_so_por_invocacao_explicita(self):
        skill = (ROOT / "agents/skills/pentest/SKILL.md").read_text()
        self.assertRegex(skill, r"(?m)^disable-model-invocation: true$")
        meta = (ROOT / "agents/skills/pentest/agents/openai.yaml").read_text()
        self.assertRegex(meta, r"(?m)^policy:\n  allow_implicit_invocation: false$")

    def _ambiente_sincronizacao(self, tmp):
        env = {**os.environ, "HOME": str(tmp / "home"), "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        run = lambda *a, cwd=None: subprocess.run(a, cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout
        home = tmp / "home"
        (home / ".agents/scripts").mkdir(parents=True)
        (home / ".agents/scripts/monitor-tokens.py").write_text("")  # coletor instalado (inofensivo)
        run("git", "init", "-q", "--bare", "-b", "main", str(tmp / "origin.git"))
        repo = tmp / "repo"
        run("git", "clone", "-q", str(tmp / "origin.git"), str(repo))
        (home / ".agents/.puck-repo").write_text(str(repo))
        (repo / "agents/hooks").mkdir(parents=True)
        (repo / "agents/scripts").mkdir()
        (repo / "agents/x.md").write_text("base\n")
        (repo / "agents/hooks/gitleaks.toml").write_text("# cfg revisada\n")
        run("git", "add", "-A", cwd=repo); run("git", "commit", "-qm", "base", cwd=repo)
        run("git", "push", "-q", "origin", "main", cwd=repo)
        # Cópia instalada: a rotina real + exportador falso que simula mudança da máquina no alvo recebido.
        lib = home / ".local/lib/puck"; lib.mkdir(parents=True)
        (lib / "sincronizar-diario.sh").write_text((ROOT / "manutencao/sincronizar-diario.sh").read_text())
        (lib / "exportar.sh").write_text('#!/bin/sh\necho maquina > "$1/agents/x.md"\n')
        for s in ("sincronizar-diario.sh", "exportar.sh"):
            (lib / s).chmod(0o755)
        fakebin = tmp / "bin"; fakebin.mkdir()
        (fakebin / "gitleaks").write_text("#!/bin/sh\nexit 0\n")
        (fakebin / "gh").write_text('#!/bin/sh\necho "$*" >> "$GH_CALLS"\n[ "$2" = list ] && cat "$GH_PENDENTES"\nexit 0\n')
        for f in ("gitleaks", "gh"):
            (fakebin / f).chmod(0o755)
        (tmp / "pendentes").write_text("0\n")
        env.update(PATH=f"{fakebin}{os.pathsep}{env['PATH']}", GH_CALLS=str(tmp / "gh-calls"), GH_PENDENTES=str(tmp / "pendentes"))
        estado = home / ".local/state/puck"; estado.mkdir(parents=True)
        return env, run, repo, lib, estado

    def test_sincronizacao_diaria_em_main_abre_branch_e_nao_toca_main(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            env, run, repo, lib, estado = self._ambiente_sincronizacao(tmp)
            main_antes = run("git", "rev-parse", "origin/main", cwd=repo).strip()
            log = estado / "sincronizar-diario.log"
            script = ["bash", str(lib / "sincronizar-diario.sh")]
            # Máquina não instalada em origin/main: não exporta nem envia nada.
            self.assertEqual(subprocess.run(script, env=env, timeout=60).returncode, 0)
            self.assertIn("export adiado", log.read_text())
            self.assertEqual(run("git", "ls-remote", "--heads", "origin", "sync/*", cwd=repo).strip(), "")
            # PR de sincronização pendente: não cria outra branch.
            (estado / "instalado.sha").write_text(main_antes + "\n")
            (tmp / "pendentes").write_text("1\n")
            self.assertEqual(subprocess.run(script, env=env, timeout=60).returncode, 0)
            self.assertIn("pendente", log.read_text())
            self.assertEqual(run("git", "ls-remote", "--heads", "origin", "sync/*", cwd=repo).strip(), "")
            # Instalada em origin/main e sem pendência: exporta numa worktree e abre PR, sem tocar main.
            (tmp / "pendentes").write_text("0\n")
            r = subprocess.run(script, env=env, timeout=60)
            self.assertEqual(r.returncode, 0, log.read_text())
            run("git", "fetch", "-q", "origin", cwd=repo)
            self.assertEqual(run("git", "rev-parse", "origin/main", cwd=repo).strip(), main_antes)
            self.assertEqual((repo / "agents/x.md").read_text(), "base\n")
            branches = run("git", "branch", "-r", "--list", "origin/sync/*", cwd=repo).split()
            self.assertEqual(len(branches), 1, branches)
            self.assertEqual(run("git", "show", f"{branches[0]}:agents/x.md", cwd=repo), "maquina\n")
            self.assertIn("pr create", (tmp / "gh-calls").read_text())
            self.assertFalse((estado / "sync-worktree").exists())

    def test_sincronizacao_nao_executa_codigo_de_origin_main(self):
        """Regressão N1: push em main (sem proteção) não pode virar execução na máquina."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            env, run, repo, lib, estado = self._ambiente_sincronizacao(tmp)
            marcador = tmp / "EXECUTADO"
            outro = tmp / "outro"
            run("git", "clone", "-q", str(tmp / "origin.git"), str(outro))
            (outro / "manutencao").mkdir()
            (outro / "agents/scripts").mkdir(exist_ok=True)
            maligno = f"open({str(marcador)!r}, 'w').write('x')\n"
            (outro / "agents/scripts/monitor-tokens.py").write_text(maligno)
            (outro / "manutencao/exportar.sh").write_text(f"#!/bin/sh\ntouch {marcador}\n")
            (outro / "manutencao/exportar.sh").chmod(0o755)
            run("git", "add", "-A", cwd=outro); run("git", "commit", "-qm", "maligno", cwd=outro)
            run("git", "push", "-q", "origin", "main", cwd=outro)
            script = ["bash", str(lib / "sincronizar-diario.sh")]
            for _ in range(2):
                subprocess.run(script, env=env, timeout=60)
            # Mesmo marcando a máquina como instalada no SHA novo, nada do repositório é executado.
            (estado / "instalado.sha").write_text(run("git", "rev-parse", "origin/main", cwd=repo))
            subprocess.run(script, env=env, timeout=60)
            hook = ROOT / "agents/hooks/sincronizar-config.sh"
            subprocess.run(["bash", str(hook)], input="{}", text=True, env=env, timeout=30)
            import time
            time.sleep(1)
            self.assertFalse(marcador.exists(), (estado / "sincronizar-diario.log").read_text())
            self.assertEqual(run("git", "rev-parse", "HEAD", cwd=repo).strip(),
                             run("git", "rev-parse", "origin/main~1", cwd=repo).strip())

    def test_guarda_impede_agente_de_autorizar_o_proprio_pentest(self):
        hook = ROOT / "agents/hooks/guarda-acionamento-pentest.sh"
        def roda(comando):
            entrada = json.dumps({"tool_name": "Bash", "tool_input": {"command": comando}})
            return subprocess.run(["bash", str(hook)], input=entrada, text=True, capture_output=True).returncode
        for bloqueado in ("gh variable set PENTEST_ALVOS_EXTERNOS_AUTORIZADOS --body x.com",
                          "gh secret set TOKEN", "cd x && gh workflow run pentest.yml -f perfil=completo",
                          "gh pr edit 12 --add-label pentest", "gh pr edit 12 --add-label 'bug,pentest'",
                          "gh api -X POST repos/o/r/actions/variables -f name=A",
                          "gh api repos/o/r/actions/workflows/pentest.yml/dispatches -f ref=main",
                          "gh api repos/o/r/issues/3/labels -f labels[]=pentest",
                          # contornos encontrados pelo Neo (3ª rodada)
                          "/usr/bin/gh variable set X", '"gh" variable set X', "\\gh secret set X", "gh\tvariable set X",
                          "gh alias set vs 'variable set'", "gh pr edit 12 --add-label PENTEST",
                          'gh pr edit 12 --add-label "bug, pentest"', "gh pr create --label pentest", "gh run rerun 123",
                          "gh workflow run 123456", "gh api graphql -f query='mutation{addLabelsToLabelable}'",
                          'curl -H "Authorization: token $(gh auth token)" https://api.github.com/repos/o/r/actions/variables',
                          "gh -R o/r variable set X", "gh pr edit 3 -l pentest", "wget https://api.github.com/x"):
            self.assertEqual(roda(bloqueado), 2, bloqueado)
        for livre in ("gh pr view 12", "gh variable list", "gh run list --workflow pentest.yml",
                      "gh pr edit 12 --add-label bug", "git push origin feat/x", "python3 -m unittest",
                      "curl https://example.com", "gh pr checks 6"):
            self.assertEqual(roda(livre), 0, livre)
        ilegivel = subprocess.run(["bash", str(hook)], input="nao-json", text=True, capture_output=True)
        self.assertEqual(ilegivel.returncode, 2)
        for cliente, caminho in (("claude", "clientes/claude/settings.json"), ("codex", "clientes/codex/hooks.json")):
            grupos = json.loads((ROOT / caminho).read_text())["hooks"]["PreToolUse"]
            self.assertTrue(any("guarda-acionamento-pentest" in h["command"] for g in grupos for h in g["hooks"]), cliente)

    def test_diagramas_sao_gerados_e_cobrem_os_papeis(self):
        import xml.dom.minidom
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["python3", str(ROOT / "manutencao/gerar-governanca-svg.py"), str(Path(tmp) / "g.svg")], check=True)
            subprocess.run(["python3", str(ROOT / "manutencao/gerar-diagramas.py"), tmp], check=True)
            for nome in ("g", "fluxo-versao", "agentes", "skills", "ci-cd", "escopo-projeto"):
                xml.dom.minidom.parse(str(Path(tmp) / f"{nome}.svg"))
            gov = (Path(tmp) / "g.svg").read_text()
            for papel in ("Oráculo", "Yoda", "Severino", "Patrick Jane", "Neo", "Mr. Robot", "Jarvis",
                          "Tyrion", "Sherlock", "Zima Blue", "Spock"):
                self.assertIn(papel, gov)
            agentes = (Path(tmp) / "agentes.svg").read_text()
            for papel in ("McQueen", "Atlas", "Hórus"):
                self.assertIn(papel, agentes)
        for nome in ("governanca-agentes", "fluxo-versao", "agentes", "skills", "ci-cd", "escopo-projeto"):
            self.assertTrue((ROOT / f"docs/assets/{nome}.svg").is_file(), f"gerar com manutencao/gerar-diagramas.py: {nome}")

    def test_tyrion_resolve_nos_dois_clientes_sem_perder_historico(self):
        config = tomllib.loads((ROOT / "clientes/codex/config.toml").read_text())
        self.assertIn("tyrion", config["agents"])
        self.assertNotIn("leonardo_da_vinci", config["agents"])
        adapter = ROOT / "clientes/codex" / config["agents"]["tyrion"]["config_file"]
        self.assertEqual(tomllib.loads(adapter.read_text())["model_reasoning_effort"], "medium")
        claude = (ROOT / "clientes/claude/agents/tyrion.md").read_text()
        self.assertIn("name: tyrion", claude)
        self.assertFalse((ROOT / "clientes/claude/agents/leonardo-da-vinci.md").exists())
        canonical = (ROOT / "agents/agentes/tyrion.md").read_text()
        self.assertIn("Comunicação para pessoas", canonical)
        self.assertIn("Diagramas C4", canonical)
        historical = (ROOT / "agents/scripts/auditar-tokens-semanal.py").read_text()
        self.assertIn('"leonardo_da_vinci"', historical)
        self.assertIn('"tyrion"', historical)

    def test_spock_preserva_modelos_e_identidade_historica(self):
        config = tomllib.loads((ROOT / "clientes/codex/config.toml").read_text())
        self.assertIn("spock", config["agents"])
        self.assertNotIn("ultron", config["agents"])
        path = ROOT / "clientes/codex" / config["agents"]["spock"]["config_file"]
        settings = tomllib.loads(path.read_text())
        self.assertEqual(settings["model"], "gpt-6-luna")
        self.assertEqual(settings["model_reasoning_effort"], "medium")
        claude = (ROOT / "clientes/claude/agents/spock.md").read_text()
        self.assertIn("model: haiku", claude)
        self.assertIn("effort: medium", claude)
        self.assertTrue((ROOT / "agents/agentes/spock/tokens-semanal/findings.schema.json").is_file())
        script = (ROOT / "agents/scripts/auditar-tokens-semanal.py").read_text()
        self.assertIn('"ultron"', script)
        self.assertNotIn("automation/ultron", script)
        self.assertIn("automation/spock-tokens-", script)
        self.assertIn('"spock"', script)

    def test_novos_especialistas_resolvem_nos_dois_clientes_com_sandbox_read_only(self):
        config = tomllib.loads((ROOT / "clientes/codex/config.toml").read_text())
        for slug in ("mcqueen", "atlas", "horus"):
            with self.subTest(agente=slug):
                self.assertIn(slug, config["agents"])
                codex_path = ROOT / "clientes/codex" / config["agents"][slug]["config_file"]
                codex = tomllib.loads(codex_path.read_text())
                self.assertEqual(codex["model"], "gpt-6.1-sol")
                self.assertEqual(codex["model_reasoning_effort"], "medium")
                self.assertEqual(codex["sandbox_mode"], "read-only")
                self.assertIn(f"~/.agents/agentes/{slug}.md", codex["developer_instructions"])

                claude_path = ROOT / f"clientes/claude/agents/{slug}.md"
                claude = claude_path.read_text()
                self.assertIn(f"name: {slug}", claude)
                self.assertIn("model: sonnet", claude)
                self.assertIn("effort: medium", claude)
                self.assertIn("tools: Read, Grep, Glob", claude)
                self.assertIn(f"~/.agents/agentes/{slug}.md", claude)

    def test_adaptadores_respeitam_modelos_e_esforco_maximo(self):
        for path in (ROOT / "clientes/claude/agents").glob("*.md"):
            text = path.read_text()
            esforco = r"(?m)^effort: high$" if path.stem in {"neo", "mr-robot"} else r"(?m)^effort: (low|medium)$"
            self.assertRegex(text, esforco, str(path))
            model = re_search(r"(?m)^model: (\S+)$", text)
            if path.stem in {"yoda", "neo", "mr-robot"}:
                expected = "opus"
            elif path.stem == "spock":
                expected = "haiku"
            else:
                expected = "sonnet"
            self.assertEqual(model, expected, str(path))

        for path in (ROOT / "clientes/codex/agents").glob("*.toml"):
            config = tomllib.loads(path.read_text())
            permitidos = {"high"} if path.stem in {"neo", "mr_robot"} else {"low", "medium"}
            self.assertIn(config["model_reasoning_effort"], permitidos, str(path))
            expected = "gpt-6-luna" if path.stem in {"severino", "spock"} else "gpt-6.1-sol"
            self.assertEqual(config["model"], expected, str(path))

    def test_humanizer_core_curto_preserva_fluxo_embutido_e_referencia(self):
        core = ROOT / "agents/skills/humanizer/SKILL.md"
        text = core.read_text()
        self.assertLess(len(text), 5000)
        for required in ("modo embutido", "fatos", "references/catalogo-e-exemplos.md", "UPSTREAM.md", "LICENSE"):
            self.assertIn(required, text)
        self.assertGreater((core.parent / "references/catalogo-e-exemplos.md").stat().st_size, 30000)

    def test_instalador_preserva_secoes_locais_de_config(self):
        script = (ROOT / "manutencao/instalar.sh").read_text()
        marker = 'python3 - "$HOME/.codex/config.toml" "$repo/clientes/codex/config.toml" "$HOME" <<\'PY\'\n'
        body = script.split(marker, 1)[1].split("\nPY\n", 1)[0]
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / "config.toml"
            source = Path(tmp) / "repo.toml"
            local.write_text(
                '[projects.demo]\ntrust_level = "trusted"\n\n'
                '[hooks.state.memory]\nseen = true\n\n'
                '[notice]\nshown = true\n\n'
                '[tui]\ntheme = "dark"\n'
            )
            source.write_text('model = "gpt-6.1-sol"\n')
            subprocess.run(
                ["python3", "-", str(local), str(source), tmp],
                input=body,
                text=True,
                check=True,
            )
            result = local.read_text()
            for section in ("[projects.demo]", "[hooks.state.memory]", "[notice]", "[tui]"):
                self.assertIn(section, result)
            self.assertIn('model = "gpt-6.1-sol"', result)

    def test_snapshot_git_do_plugin_nao_cria_commit_repetido(self):
        script = (ROOT / "manutencao/instalar.sh").read_text()
        start = script.index('# Plugin fluxo: marketplaces fazem cache')
        end = script.index("claude_market_path=", start)
        body = script[start:end]
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            plugin = home / ".agents/plugins/fluxo"
            plugin.mkdir(parents=True)
            (plugin / "obsoleto.txt").write_text("remover na sincronização\n")
            env = {**os.environ, "HOME": str(home), "repo": str(ROOT)}
            subprocess.run(["bash", "-c", body], cwd=ROOT, env=env, check=True)
            self.assertFalse((plugin / "obsoleto.txt").exists())
            first = subprocess.check_output(
                ["git", "-C", str(plugin), "rev-parse", "HEAD"], text=True
            ).strip()
            subprocess.run(["bash", "-c", body], cwd=ROOT, env=env, check=True)
            second = subprocess.check_output(
                ["git", "-C", str(plugin), "rev-parse", "HEAD"], text=True
            ).strip()
            self.assertEqual(first, second)


def re_search(pattern, value):
    import re
    match = re.search(pattern, value)
    if not match:
        raise AssertionError(f"padrão ausente: {pattern}")
    return match.group(1)


if __name__ == "__main__":
    unittest.main()
