"""v1.17.0, fatia 3: gate da suíte de regressão por queda da taxa e relatório por causa."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "verificar-evidencia-evals.py"
CANDIDATO = "a" * 40
ANTERIOR = "b" * 40
CAUSAS = ("SKILL_RULE_GAP", "CTX_MISSING")


def caso(i, critico=False):
    return {"id": f"REG-{i:03d}", "owner": "patrick-jane", "skill": "exemplo",
            "prompt": "Pergunta sintética.", "expected": ["Resposta esperada"], "forbidden": [],
            "critical_failures": ["Falha crítica sintética"] if critico else [],
            "domain": "qualidade", "risk": "medio",
            "sources": [{"locator": "docs/analises/v1-17-0-refinamento.md"}],
            "regressao": {"causa": CAUSAS[i % 2], "classificado_por": "agente" if i % 2 else "revisor",
                          "origem": f"PR #{100 + i}", "corrigido_em": None}}


class GateRegressaoTest(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name)

    def montar(self, n, reprovados_antes=(), reprovados_agora=(), critico_agora=None, com_bloco=True):
        casos = [caso(i, critico=(i == critico_agora)) for i in range(n)]
        if not com_bloco:
            for c in casos:
                del c["regressao"]
        dataset = self.raiz / "dataset.json"
        dataset.write_text(json.dumps({"schema_version": 1, "cases": casos}), encoding="utf-8")
        sha = hashlib.sha256(dataset.read_bytes()).hexdigest()

        def evidencia(commit, reprovados, critico=None):
            metricas = {"uso": {"input_tokens": 1}, "modelos_observados": [], "duracao_ms": None}
            resultados = []
            for c in casos:
                for rodada in (1, 2):
                    falha_critica = critico is not None and c["id"] == f"REG-{critico:03d}" and rodada == 1
                    ok = (c["id"], rodada) not in reprovados and not falha_critica
                    criterios = {"esperados": [ok], "proibidos": [],
                                 "criticas": [falha_critica] if c["critical_failures"] else []}
                    status = "falha_critica" if falha_critica else ("aprovado" if ok else "reprovado")
                    resultados.append({"id": c["id"], "skill": "exemplo", "rodada": rodada, "status": status,
                                       "resposta": metricas, "avaliador": metricas, "criterios": criterios})
            return {"schema_version": 1, "commit": commit, "dataset_sha256": sha, "cliente": "claude",
                    "modelo": "m-1", "modelo_avaliador": "av-1", "esforco": "low", "rodadas": 2,
                    "resultados": resultados}

        (self.raiz / "atual.json").write_text(
            json.dumps(evidencia(CANDIDATO, set(reprovados_agora), critico_agora)), encoding="utf-8")
        (self.raiz / "anterior.json").write_text(
            json.dumps(evidencia(ANTERIOR, set(reprovados_antes))), encoding="utf-8")

    def rodar(self, *extra):
        comando = [sys.executable, "-IB", str(SCRIPT), str(self.raiz / "dataset.json"),
                   str(self.raiz / "atual.json"), "--commit", CANDIDATO,
                   "--anterior", str(self.raiz / "anterior.json"), "--regressao", *extra]
        proc = subprocess.run(comando, capture_output=True, text=True, timeout=30)
        return proc.returncode, proc.stdout + proc.stderr

    def test_queda_de_10_pontos_com_10_casos_bloqueia(self):
        self.montar(10, reprovados_agora={("REG-000", 1), ("REG-002", 2)})  # 20/20 -> 18/20
        codigo, saida = self.rodar()
        self.assertEqual(codigo, 1, saida)
        self.assertIn("Queda da suíte: 10.0 pontos", saida)
        self.assertIn("bloqueia", saida)
        self.assertIn("SKILL_RULE_GAP: 10/10 → 8/10", saida)
        self.assertIn("CTX_MISSING (proposta): 10/10 → 10/10", saida)

    def test_queda_menor_nao_bloqueia_mesmo_com_regressao_de_um_caso(self):
        self.montar(10, reprovados_agora={("REG-000", 1)})  # 20/20 -> 19/20; o caso cai à metade
        codigo, saida = self.rodar()
        self.assertEqual(codigo, 0, saida)
        self.assertIn("Queda da suíte: 5.0 pontos", saida)
        self.assertIn("Regressão em REG-000", saida)

    def test_suite_pequena_so_bloqueia_falha_critica(self):
        self.montar(5, reprovados_agora={("REG-000", 1), ("REG-001", 1), ("REG-002", 1)})
        codigo, saida = self.rodar()
        self.assertEqual(codigo, 0, saida)
        self.assertIn("menos de 10 casos", saida)

    def test_falha_critica_bloqueia_sempre(self):
        self.montar(5, critico_agora=3)
        codigo, saida = self.rodar()
        self.assertEqual(codigo, 1, saida)
        self.assertIn("Falha crítica em REG-003", saida)

    def test_dataset_sem_bloco_e_recusado_no_modo_regressao(self):
        self.montar(10, com_bloco=False)
        codigo, saida = self.rodar()
        self.assertEqual(codigo, 2, saida)

    def test_sem_anterior_comparavel_nao_bloqueia_por_queda(self):
        self.montar(10, reprovados_agora={("REG-000", 1), ("REG-002", 2)})
        comando = [sys.executable, "-IB", str(SCRIPT), str(self.raiz / "dataset.json"),
                   str(self.raiz / "atual.json"), "--commit", CANDIDATO, "--regressao"]
        proc = subprocess.run(comando, capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("sem linha de base", proc.stdout)


if __name__ == "__main__":
    unittest.main()
