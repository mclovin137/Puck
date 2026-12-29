"""INC-05: Gemini como cliente acompanhado na matriz de paridade."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

RAIZ = Path(__file__).resolve().parents[3]
SCRIPT = RAIZ / "agents/scripts/verificar-paridade-clientes.py"


def rodar(raiz, *args):
    return subprocess.run([sys.executable, "-I", str(SCRIPT), "--raiz", str(raiz), *args],
                          capture_output=True, text=True, timeout=30)


class ParidadeGemini(unittest.TestCase):
    def copia(self, com_gemini=True):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        raiz = Path(tmp.name)
        shutil.copytree(RAIZ / "clientes", raiz / "clientes")
        (raiz / "docs/guias").mkdir(parents=True)
        shutil.copy(RAIZ / "docs/guias/paridade-clientes.md", raiz / "docs/guias/")
        if not com_gemini:
            shutil.rmtree(raiz / "clientes/gemini")
        return raiz

    def test_matriz_versionada_confere_e_mostra_gemini_nao_validado(self):
        r = rodar(RAIZ, "--json", "--conferir")
        self.assertEqual(r.returncode, 0, r.stderr)
        dados = json.loads(r.stdout)
        self.assertEqual(dados["clientes"]["gemini"]["adaptadores"], 0)
        estados = {c["gemini"]["estado"] for c in dados["capacidades"].values()}
        self.assertEqual(estados, {"ausente", "sem evento"})
        self.assertEqual(dados["capacidades"]["memoria-subagent-stop"]["gemini"]["estado"], "sem evento")

    def test_sem_pasta_gemini_a_matriz_volta_a_duas_colunas(self):
        saida = rodar(self.copia(com_gemini=False)).stdout
        self.assertIn("| Inventário | Claude | Codex |\n", saida)
        self.assertNotIn("Gemini", saida)

    def test_hook_gemini_registrado_pelo_evento_equivalente(self):
        raiz = self.copia()
        (raiz / "clientes/gemini/settings.json").write_text(json.dumps({"hooks": {"BeforeTool": [{
            "matcher": "run_shell_command", "hooks": [{"type": "command",
                                                      "command": "python3 -I __HOME__/.agents/hooks/guarda-gate.py"}]}]}}),
            encoding="utf-8")
        dados = json.loads(rodar(raiz, "--json").stdout)
        gate = dados["capacidades"]["guarda-gate"]["gemini"]
        self.assertEqual(gate["estado"], "registrado")
        self.assertIn("clientes/gemini/settings.json:BeforeTool", gate["evidencias"][0])
        self.assertEqual(rodar(raiz, "--conferir").returncode, 1)  # matriz documental desatualizada

    def test_settings_invalido_e_erro(self):
        raiz = self.copia()
        (raiz / "clientes/gemini/settings.json").write_text("{quebrado", encoding="utf-8")
        self.assertEqual(rodar(raiz).returncode, 2)

    def test_symlinks_validos_e_quebrados_em_caminhos_opcionais_sao_recusados(self):
        for alvo in ("clientes/gemini", "clientes/gemini/settings.json", "clientes/gemini/agents"):
            for quebrado in (False, True):
                with self.subTest(alvo=alvo, quebrado=quebrado):
                    raiz = self.copia()
                    destino = raiz / alvo
                    if destino.exists():
                        shutil.rmtree(destino) if destino.is_dir() else destino.unlink()
                    if quebrado:
                        destino.symlink_to(raiz / "inexistente")
                    else:
                        real = raiz / ("dir_real" if not alvo.endswith(".json") else "arq_real.json")
                        real.mkdir() if not alvo.endswith(".json") else real.write_text('{"hooks":{}}', encoding="utf-8")
                        destino.symlink_to(real)
                    self.assertEqual(rodar(raiz).returncode, 2)

    def test_adaptador_gemini_valido_e_invalido(self):
        raiz = self.copia()
        pasta = raiz / "clientes/gemini/agents"
        pasta.mkdir()
        (pasta / "severino.md").write_text("---\nname: severino\n---\nCorpo.\n", encoding="utf-8")
        dados = json.loads(rodar(raiz, "--json").stdout)
        self.assertEqual(dados["clientes"]["gemini"]["papeis"], ["severino"])
        (pasta / "invalido.md").write_text("---\nname: outro\n---\n", encoding="utf-8")
        self.assertEqual(rodar(raiz).returncode, 2)


if __name__ == "__main__":
    unittest.main()
