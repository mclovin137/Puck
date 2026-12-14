"""Decisão do dono de 14/12/2026 (rascunho): projeto novo nasce com .puck/gates.json e o gate de especificação."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

RAIZ = Path(__file__).resolve().parents[3]
APLICADOR = RAIZ / "agents/scripts/aplicar-template-projeto.py"
FLUXO = RAIZ / "agents/scripts/fluxo.py"


class GatesDoTemplate(unittest.TestCase):
    def projeto(self, *extra):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        destino = Path(tmp.name).resolve() / "projeto"
        destino.mkdir()
        subprocess.run([sys.executable, "-I", str(APLICADOR), str(destino), "--versao", "v0.0.1", *extra],
                       check=True, capture_output=True, timeout=60)
        return destino

    def git(self, destino, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        return subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.test", *args], cwd=destino,
                              env=env, check=True, capture_output=True, text=True, timeout=30)

    def test_gera_gates_e_politica_com_especificacao_ligada(self):
        destino = self.projeto()
        gates = json.loads((destino / ".puck/gates.json").read_text(encoding="utf-8"))
        self.assertTrue(gates["exigir_especificacao"])
        self.assertEqual(gates["testes"]["argv"], ["bash", "scripts/ci/test-review.sh"])
        self.assertTrue((destino / gates["politica_classificacao"]).is_file())
        self.assertTrue((destino / "scripts/ci/test-review.sh").is_file())

    def test_fluxo_aceita_o_gates_gerado_e_exige_especificacao(self):
        destino = self.projeto()
        self.git(destino, "init", "-q", "-b", "dev")
        self.git(destino, "add", "-A")
        self.git(destino, "commit", "-qm", "base")
        self.git(destino, "update-ref", "refs/remotes/origin/dev", "HEAD")
        self.git(destino, "switch", "-qc", "feat/x")
        r = subprocess.run([sys.executable, "-I", str(FLUXO), "iniciar", "--task", "T-001", "--fluxo", "desenvolvimento"],
                           cwd=destino, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("especificação incompleta", r.stdout + r.stderr)

    def test_sem_fluxo_e_projeto_ja_adequado_nao_geram(self):
        self.assertFalse((self.projeto("--sem-fluxo") / ".puck/gates.json").exists())
        destino = self.projeto("--sem-fluxo")
        subprocess.run([sys.executable, "-I", str(APLICADOR), str(destino), "--versao", "v0.0.2", "--atualizar"],
                       check=True, capture_output=True, timeout=60)
        self.assertFalse((destino / ".puck/gates.json").exists())


if __name__ == "__main__":
    unittest.main()
