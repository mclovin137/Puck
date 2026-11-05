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

    def test_adaptadores_respeitam_modelos_e_esforco_maximo(self):
        for path in (ROOT / "claude/agents").glob("*.md"):
            text = path.read_text()
            self.assertRegex(text, r"(?m)^effort: (low|medium)$", str(path))
            model = re_search(r"(?m)^model: (\S+)$", text)
            if path.stem in {"yoda", "neo"}:
                expected = "opus"
            elif path.stem == "token-monitor":
                expected = "haiku"
            else:
                expected = "sonnet"
            self.assertEqual(model, expected, str(path))

        for path in (ROOT / "codex/agents").glob("*.toml"):
            config = tomllib.loads(path.read_text())
            self.assertIn(config["model_reasoning_effort"], {"low", "medium"}, str(path))
            expected = "gpt-6-luna" if path.stem in {"severino", "token_monitor"} else "gpt-6.1-sol"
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
