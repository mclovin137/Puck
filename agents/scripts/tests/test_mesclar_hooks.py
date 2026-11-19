import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MESCLAR = ROOT / "manutencao/mesclar-hooks.py"
INSTALAR = ROOT / "manutencao/instalar.sh"
TERCEIRO = "/h/.local/lib/puck-ia/roadmap-hooks/roadmap-hook.py"


class MesclarHooksTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name) / "home"
        (self.home / ".claude").mkdir(parents=True)
        self.local = self.home / ".claude/settings.json"
        self.bkp = Path(self._tmp.name) / "bkp"

    def rodar(self, template=None):
        template = template or ROOT / "clientes/claude/settings.json"
        return subprocess.run([sys.executable, str(MESCLAR), str(self.local), str(template),
                               str(self.home), str(self.bkp)], text=True, capture_output=True)

    def cmds(self, evento, arq=None):
        dados = json.loads((arq or self.local).read_text())
        return [h["command"] for g in dados["hooks"].get(evento, []) for h in g["hooks"]]

    def test_settings_ausente_grava_template(self):
        r = self.rodar()
        self.assertEqual(r.returncode, 0, r.stderr)
        dados = json.loads(self.local.read_text())
        self.assertNotIn("__HOME__", self.local.read_text())
        self.assertIn(f"python3 {self.home}/.agents/scripts/documentar-projeto.py --cliente claude",
                      self.cmds("Stop"))
        self.assertTrue(dados["hooks"]["SessionStart"])

    def test_hook_de_terceiro_preservado_e_puck_nao_duplica(self):
        local = {"permissions": {"allow": ["Bash(ls)"]},
                 "hooks": {
                     "Stop": [{"matcher": "", "hooks": [{"type": "command", "command": TERCEIRO}]},
                              {"matcher": "", "hooks": [{"type": "command",
                                                         "command": f"python3 {self.home}/.agents/scripts/documentar-projeto.py --cliente claude"},
                                                        {"type": "command", "command": "echo antigo-puck-ai-memory"}]}],
                     "PreToolUse": [{"matcher": "Bash", "hooks": [
                         {"type": "command", "command": f"{self.home}/.agents/hooks/guarda-removida.sh"}]}],
                     "Notification": [{"matcher": "", "hooks": [{"type": "command", "command": "notify-x"}]}],
                     "SessionStart": [{"matcher": "", "hooks": [
                         {"type": "command", "command": "/old/ai-memory --data-dir /d hook --event session-start --agent claude-code --server-url x"},
                         {"type": "command", "command": "/old/ai-memory --data-dir /d hook --event session-start --agent outro --server-url x"}]}]}}
        self.local.write_text(json.dumps(local))
        for _ in range(2):  # idempotente
            r = self.rodar()
            self.assertEqual(r.returncode, 0, r.stderr)
            stop = self.cmds("Stop")
            self.assertIn(TERCEIRO, stop)
            self.assertIn("echo antigo-puck-ai-memory", stop)
            docs = [c for c in stop if "documentar-projeto.py" in c]
            self.assertEqual(len(docs), 1)
            self.assertEqual(len([c for c in self.cmds("PreToolUse") if "guarda-removida" in c]), 0)
            self.assertEqual(self.cmds("Notification"), ["notify-x"])
            ss = self.cmds("SessionStart")
            self.assertEqual(len([c for c in ss if "--agent claude-code" in c]), 1)
            self.assertFalse(any(c.startswith("/old/ai-memory") and "claude-code" in c for c in ss))
            self.assertTrue(any("--agent outro" in c for c in ss))
            self.assertEqual(json.loads(self.local.read_text())["permissions"], {"allow": ["Bash(ls)"]})
        self.assertTrue((self.bkp / "settings.json").exists())

    def test_json_invalido_aborta_sem_gravar(self):
        self.local.write_text("{ quebrado")
        r = self.rodar()
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.local.read_text(), "{ quebrado")
        self.assertFalse(list(self.local.parent.glob(".mesclar-*")))
        self.assertFalse(self.bkp.exists())

    def test_formato_inesperado_aborta_sem_gravar(self):
        for texto in ('[]', '{"hooks": []}', '{"hooks": {"Stop": {}}}'):
            self.local.write_text(texto)
            r = self.rodar()
            self.assertEqual(r.returncode, 1, texto)
            self.assertEqual(self.local.read_text(), texto)

    def test_codex_hooks_json(self):
        cod = self.home / ".codex/hooks.json"
        cod.parent.mkdir()
        cod.write_text(json.dumps({"hooks": {"Stop": [{"matcher": "", "hooks": [
            {"type": "command", "command": TERCEIRO}]}]}}))
        r = subprocess.run([sys.executable, str(MESCLAR), str(cod), str(ROOT / "clientes/codex/hooks.json"),
                            str(self.home)], text=True, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        stop = self.cmds("Stop", cod)
        self.assertIn(TERCEIRO, stop)
        self.assertEqual(len([c for c in stop if "documentar-projeto.py" in c]), 1)

    def test_instalador_usa_o_merge_e_nao_sobrescreve(self):
        texto = INSTALAR.read_text()
        self.assertIn("mesclar-hooks.py", texto)
        self.assertNotIn('> "$HOME/.claude/settings.json"', texto)
        self.assertNotIn('> "$HOME/.codex/hooks.json"', texto)

    def test_chaves_que_desligam_guardas_sao_removidas(self):
        self.local.write_text(json.dumps({"disableAllHooks": True, "allowManagedHooksOnly": True,
                                          "hooks": {}}))
        r = self.rodar()
        self.assertEqual(r.returncode, 0, r.stderr)
        dados = json.loads(self.local.read_text())
        self.assertNotIn("disableAllHooks", dados)
        self.assertNotIn("allowManagedHooksOnly", dados)

    def test_bypass_permissions_aborta_sem_gravar(self):
        texto = json.dumps({"permissions": {"defaultMode": "bypassPermissions"}})
        self.local.write_text(texto)
        r = self.rodar()
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.local.read_text(), texto)
        self.assertFalse(self.bkp.exists())

    def test_bypass_permissions_com_outra_caixa_aborta(self):
        texto = json.dumps({"permissions": {"defaultMode": "BypassPermissions"}})
        self.local.write_text(texto)
        r = self.rodar()
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.local.read_text(), texto)

    def test_aviso_lista_chaves_locais_e_hooks_de_terceiros(self):
        self.local.write_text(json.dumps({"statusLine": {"type": "command", "command": "x"},
                                          "apiKeyHelper": "y",
                                          "hooks": {"Stop": [{"matcher": "", "hooks": [
                                              {"type": "command", "command": TERCEIRO}]}]}}))
        r = self.rodar()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("statusLine", r.stdout)
        self.assertIn("apiKeyHelper", r.stdout)
        self.assertIn(TERCEIRO, r.stdout)

    def test_permissions_do_template_nao_perde_deny_local(self):
        modelo = Path(self._tmp.name) / "t.json"
        modelo.write_text(json.dumps({"permissions": {"deny": ["Bash(rm:*)"], "ask": ["Bash(git push:*)"]},
                                      "hooks": {}}))
        self.local.write_text(json.dumps({"permissions": {"deny": ["Read(.env)"], "ask": ["Bash(x)"],
                                                          "allow": ["Bash(ls)"]}, "hooks": {}}))
        r = self.rodar(modelo)
        self.assertEqual(r.returncode, 0, r.stderr)
        perm = json.loads(self.local.read_text())["permissions"]
        self.assertEqual(sorted(perm["deny"]), ["Bash(rm:*)", "Read(.env)"])
        self.assertEqual(sorted(perm["ask"]), ["Bash(git push:*)", "Bash(x)"])
        self.assertEqual(perm["allow"], ["Bash(ls)"])

    def test_hook_de_terceiro_em_outro_agents_nao_e_do_puck(self):
        alheio = "python3 /opt/x/.agents/scripts/outro.py"
        self.local.write_text(json.dumps({"hooks": {"Stop": [{"matcher": "", "hooks": [
            {"type": "command", "command": alheio}]}]}}))
        self.assertEqual(self.rodar().returncode, 0)
        self.assertIn(alheio, self.cmds("Stop"))

    def test_symlink_grava_no_alvo_e_mantem_o_link(self):
        alvo = Path(self._tmp.name) / "dotfiles/settings.json"
        alvo.parent.mkdir()
        alvo.write_text(json.dumps({"hooks": {"Stop": [{"matcher": "", "hooks": [
            {"type": "command", "command": TERCEIRO}]}]}}))
        self.local.symlink_to(alvo)
        r = self.rodar()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.local.is_symlink())
        self.assertIn(TERCEIRO, self.cmds("Stop", alvo))
        self.assertIn("documentar-projeto", " ".join(self.cmds("Stop", alvo)))

    def test_fsync_antes_do_replace(self):
        self.assertIn("os.fsync", MESCLAR.read_text())


class AdaptadoresExtintosTests(unittest.TestCase):
    def test_apos_migracao_nao_resta_adaptador_atlas_horus(self):
        texto = INSTALAR.read_text()
        bloco = texto.split("# >>> migracao-nomes", 1)[1].split("# <<< migracao-nomes", 1)[0]
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            for rel in ("agentes/atlas.md", "agentes/horus.md"):
                (home / ".agents" / Path(rel).parent).mkdir(parents=True, exist_ok=True)
                (home / ".agents" / rel).write_text("x")
            (home / ".claude/agents").mkdir(parents=True)
            (home / ".codex/agents").mkdir(parents=True)
            for rel in (".claude/agents/atlas.md", ".claude/agents/horus.md",
                        ".codex/agents/atlas.toml", ".codex/agents/horus.toml"):
                (home / rel).write_text("x")
            r = subprocess.run(["bash", "-c", "set -euo pipefail\n" + bloco],
                               env={"HOME": str(home), "PATH": "/usr/bin:/bin"}, text=True, capture_output=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            for nome in ("atlas", "horus"):
                self.assertEqual(list(home.rglob(f"{nome}.*")), [])

    def test_repositorio_nao_distribui_atlas_horus(self):
        for pasta in ("agents/agentes", "clientes/claude/agents", "clientes/codex/agents"):
            for nome in ("atlas", "horus"):
                self.assertEqual(list((ROOT / pasta).glob(f"{nome}.*")), [], pasta)


if __name__ == "__main__":
    unittest.main()
