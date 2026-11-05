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
        settings = json.loads((ROOT / "claude/settings.json").read_text())
        self.assertEqual(settings["env"]["CLAUDE_CODE_EFFORT_LEVEL"], "medium")

    def test_sessao_principal_claude_usa_sonnet(self):
        settings = json.loads((ROOT / "claude/settings.json").read_text())
        self.assertEqual(settings["model"], "sonnet")

    def test_memoria_fecha_por_padrao_e_so_aprova_leitura(self):
        config = tomllib.loads((ROOT / "codex/config.toml").read_text())
        servidor = config["mcp_servers"]["ai-memory"]
        self.assertEqual(servidor["default_tools_approval_mode"], "prompt")
        aprovadas = {n for n, c in servidor["tools"].items() if c["approval_mode"] == "approve"}
        for proibida in ("memory_write_page", "memory_delete_page", "memory_forget_sweep", "memory_message_pop",
                         "memory_handoff_cancel", "memory_consolidate", "memory_auto_improve"):
            self.assertNotIn(proibida, aprovadas)
        self.assertIn("memory_query", aprovadas)

    def test_guarda_gitleaks_codex_so_no_bash(self):
        hooks = json.loads((ROOT / "codex/hooks.json").read_text())["hooks"]["PreToolUse"]
        grupos = [g for g in hooks if any("guarda-push-gitleaks" in h["command"] for h in g["hooks"])]
        self.assertEqual([g["matcher"] for g in grupos], ["^Bash$"])

    def test_sincronizacao_automatica_nao_faz_push_em_main(self):
        import re
        diario = (ROOT / "scripts/sincronizar-diario.sh").read_text()
        hook = (ROOT / "agents/hooks/sincronizar-config.sh").read_text()
        self.assertNotRegex(diario, r"push[^\n]*(HEAD:main|origin main)")
        self.assertIn('push -q -u origin "$nova"', diario)
        self.assertIn("--ff-only", diario)
        codigo_hook = "\n".join(l for l in hook.splitlines() if not l.lstrip().startswith("#"))
        for proibido in ("git push", "git commit", "exportar.sh"):
            self.assertNotIn(proibido, codigo_hook)

    def test_pentest_roda_so_sob_demanda_e_fecha_em_falha(self):
        import re
        texto = (ROOT / "agents/referencias/ci-defaults/pentest.yml").read_text()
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

    def test_skill_pentest_so_por_invocacao_explicita(self):
        skill = (ROOT / "agents/skills/pentest/SKILL.md").read_text()
        self.assertRegex(skill, r"(?m)^disable-model-invocation: true$")
        meta = (ROOT / "agents/skills/pentest/agents/openai.yaml").read_text()
        self.assertRegex(meta, r"(?m)^policy:\n  allow_implicit_invocation: false$")

    def test_sincronizacao_diaria_em_main_abre_branch_e_nao_toca_main(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            env = {**os.environ, "HOME": str(tmp / "home"), "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                   "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
            (tmp / "home/.agents/hooks").mkdir(parents=True)
            run = lambda *a, cwd=None: subprocess.run(a, cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout
            run("git", "init", "-q", "--bare", "-b", "main", str(tmp / "origin.git"))
            repo = tmp / "repo"
            run("git", "clone", "-q", str(tmp / "origin.git"), str(repo))
            (repo / "scripts").mkdir()
            (repo / "agents/scripts").mkdir(parents=True)
            (repo / "agents/scripts/monitor-tokens.py").write_text("")
            (repo / "agents/x.md").write_text("base\n")
            (repo / "agents/hooks").mkdir()
            (repo / "agents/hooks/gitleaks.toml").write_text("# cfg revisada\n")
            (repo / "scripts/sincronizar-diario.sh").write_text((ROOT / "scripts/sincronizar-diario.sh").read_text())
            # exportar falso: simula mudança vinda da máquina dentro da worktree onde roda
            (repo / "scripts/exportar.sh").write_text('#!/bin/sh\nd=$(cd "$(dirname "$0")/.." && pwd)\necho maquina > "$d/agents/x.md"\n')
            for s in ("sincronizar-diario.sh", "exportar.sh"):
                (repo / "scripts" / s).chmod(0o755)
            run("git", "add", "-A", cwd=repo); run("git", "commit", "-qm", "base", cwd=repo)
            run("git", "push", "-q", "origin", "main", cwd=repo)
            main_antes = run("git", "rev-parse", "origin/main", cwd=repo).strip()
            estado = tmp / "home/.local/state/config-ia"
            estado.mkdir(parents=True)
            fakebin = tmp / "bin"; fakebin.mkdir()
            (fakebin / "gitleaks").write_text("#!/bin/sh\nexit 0\n")
            (fakebin / "gh").write_text('#!/bin/sh\necho "$*" >> "$GH_CALLS"\n[ "$2" = list ] && echo 0\nexit 0\n')
            for f in ("gitleaks", "gh"):
                (fakebin / f).chmod(0o755)
            env.update(PATH=f"{fakebin}{os.pathsep}{env['PATH']}", GH_CALLS=str(tmp / "gh-calls"))
            log = estado / "sincronizar-diario.log"
            script = ["bash", str(repo / "scripts/sincronizar-diario.sh")]
            # Máquina não instalada em origin/main: não exporta nem envia nada.
            self.assertEqual(subprocess.run(script, env=env, timeout=60).returncode, 0)
            self.assertIn("export adiado", log.read_text())
            self.assertEqual(run("git", "ls-remote", "--heads", "origin", "sync/*", cwd=repo).strip(), "")
            # Instalada em origin/main: exporta numa worktree e abre PR, sem tocar main.
            (estado / "instalado.sha").write_text(main_antes + "\n")
            r = subprocess.run(script, env=env, timeout=60)
            self.assertEqual(r.returncode, 0, log.read_text())
            run("git", "fetch", "-q", "origin", cwd=repo)
            self.assertEqual(run("git", "rev-parse", "origin/main", cwd=repo).strip(), main_antes)
            self.assertEqual((repo / "agents/x.md").read_text(), "base\n")
            branches = run("git", "branch", "-r", "--list", "origin/sync/*", cwd=repo).split()
            self.assertEqual(len(branches), 1, branches)
            self.assertEqual(run("git", "show", f"{branches[0]}:agents/x.md", cwd=repo), "maquina\n")
            self.assertIn("pr create", (tmp / "gh-calls").read_text())
            self.assertFalse((tmp / "home/.local/state/config-ia/sync-worktree").exists())

    def test_adaptadores_respeitam_modelos_e_esforco_maximo(self):
        for path in (ROOT / "claude/agents").glob("*.md"):
            text = path.read_text()
            esforco = r"(?m)^effort: high$" if path.stem == "neo" else r"(?m)^effort: (low|medium)$"
            self.assertRegex(text, esforco, str(path))
            model = re_search(r"(?m)^model: (\S+)$", text)
            if path.stem in {"yoda", "neo"}:
                expected = "opus"
            elif path.stem == "ultron":
                expected = "haiku"
            else:
                expected = "sonnet"
            self.assertEqual(model, expected, str(path))

        for path in (ROOT / "codex/agents").glob("*.toml"):
            config = tomllib.loads(path.read_text())
            permitidos = {"high"} if path.stem == "neo" else {"low", "medium"}
            self.assertIn(config["model_reasoning_effort"], permitidos, str(path))
            expected = "gpt-6-luna" if path.stem in {"severino", "ultron"} else "gpt-6.1-sol"
            self.assertEqual(config["model"], expected, str(path))

    def test_humanizer_core_curto_preserva_fluxo_embutido_e_referencia(self):
        core = ROOT / "agents/skills/humanizer/SKILL.md"
        text = core.read_text()
        self.assertLess(len(text), 5000)
        for required in ("modo embutido", "fatos", "references/catalogo-e-exemplos.md", "UPSTREAM.md", "LICENSE"):
            self.assertIn(required, text)
        self.assertGreater((core.parent / "references/catalogo-e-exemplos.md").stat().st_size, 30000)

    def test_instalador_preserva_secoes_locais_de_config(self):
        script = (ROOT / "scripts/instalar.sh").read_text()
        marker = 'python3 - "$HOME/.codex/config.toml" "$repo/codex/config.toml" "$HOME" <<\'PY\'\n'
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
        script = (ROOT / "scripts/instalar.sh").read_text()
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
