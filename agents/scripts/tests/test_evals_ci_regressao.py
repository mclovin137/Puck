"""v1.17.0 fatia 3b (rascunho): o workflow de evals liga o gate da suíte de regressão por EVALS_REGRESSAO."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_verificar_evidencia_evals as base  # noqa: E402


class WorkflowRegressao(unittest.TestCase):
    setUp = base.EvidenciaEvalsTest.setUp
    escrever_dataset = base.EvidenciaEvalsTest.escrever_dataset
    sincronizar_hash = base.EvidenciaEvalsTest.sincronizar_hash
    conferir = base.EvidenciaEvalsTest.conferir

    def test_variavel_liga_o_gate_e_valor_invalido_recusa(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name) / "projeto"
        repo.mkdir()
        scripts = base.SCRIPT.parent
        subprocess.run([sys.executable, str(scripts / "aplicar-template-projeto.py"), str(repo), "--versao", "v0.0.1",
                        "--com-evals"], check=True, capture_output=True, timeout=20)
        workflow = (repo / ".github/workflows/evals.yml").read_text(encoding="utf-8")
        self.assertIn("EVALS_REGRESSAO: ${{ vars.EVALS_REGRESSAO }}", workflow)
        passo = textwrap.dedent(workflow.split("        run: |\n", 1)[1])

        def git(*args):
            return subprocess.check_output(["git", *args], cwd=repo, text=True, timeout=10).strip()

        def commit(mensagem):
            git("add", "--all")
            git("-c", "user.name=Teste", "-c", "user.email=teste@example.test", "commit", "-qm", mensagem)
            return git("rev-parse", "HEAD")

        git("init", "-q")
        (repo / "evals").mkdir()
        (repo / "evals/dataset.json").write_bytes(self.dataset.read_bytes())
        base_sha = commit("Base")
        (repo / "candidato.txt").write_text("nova", encoding="utf-8")
        candidato = commit("Candidato")
        (repo / "evals/evidencia.json").write_text(json.dumps(self.dados | {"commit": candidato}), encoding="utf-8")
        commit("Evidência")

        def executar(valor):
            env = os.environ | {"BASE_SHA": base_sha}
            if valor is not None:
                env["EVALS_REGRESSAO"] = valor
            return subprocess.run(["bash", "-eo", "pipefail", "-c", passo], cwd=repo, env=env,
                                  capture_output=True, text=True, timeout=10)

        self.conferir(executar(None), 0, "Rodadas aprovadas")
        self.conferir(executar("false"), 0, "Rodadas aprovadas")
        # Dataset comum não tem os campos da suíte: com o gate ligado, a validação de regressão recusa.
        self.assertEqual(executar("true").returncode, 2)
        self.conferir(executar("talvez"), 2, "EVALS_REGRESSAO deve ser")


if __name__ == "__main__":
    unittest.main()
