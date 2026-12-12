"""v1.16.0, fatia 5 (M6): condição com-exemplos no executor de evals e na evidência."""

import hashlib
import importlib.util
import json
from pathlib import Path
import unittest

from agents.scripts.tests import test_executar_evals as base

VERIFICAR = Path(__file__).resolve().parents[1] / "verificar-evidencia-evals.py"


def exemplos(**extra):
    dados = {"schema_version": 1, "exemplos": [
        {"skill": "exemplo", "resumo": "exemplo-canario-1: separar estado de decisão"},
        {"skill": "exemplo", "resumo": "exemplo-canario-2: citar a fonte"},
        {"skill": "outra", "resumo": "exemplo-canario-3: não deve aparecer"},
    ]}
    dados.update(extra)
    return dados


class ComExemplosTest(unittest.TestCase):
    setUp = base.ExecutorEvalsTest.setUp
    git = base.ExecutorEvalsTest.git
    executar = base.ExecutorEvalsTest.executar
    ler_chamadas = base.ExecutorEvalsTest.ler_chamadas

    def arquivo(self, dados):
        caminho = self.raiz / "exemplos.json"
        caminho.write_text(json.dumps(dados), encoding="utf-8")
        return caminho

    def test_resposta_recebe_os_exemplos_da_skill_e_a_evidencia_registra_o_hash(self):
        caminho = self.arquivo(exemplos())
        proc = self.executar("--condicao", "com-exemplos", "--exemplos", str(caminho))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        evidencia = json.loads(proc.stdout)
        self.assertEqual((evidencia["schema_version"], evidencia["condicao"]), (3, "com-exemplos"))
        self.assertEqual(evidencia["exemplos_sha256"], hashlib.sha256(caminho.read_bytes()).hexdigest())
        chamadas = self.ler_chamadas()
        self.assertEqual(len(chamadas[0]["entrada"]["exemplos"]), 2)
        self.assertNotIn("exemplos", chamadas[1]["entrada"])  # o avaliador não vê os exemplos
        self.assertNotIn("canario", proc.stdout)

    def test_exemplo_com_dado_real_e_recusado_sem_chamar_o_cliente(self):
        ruim = exemplos()
        ruim["exemplos"][0]["resumo"] = "Mande para fulano@empresa.com.br"
        proc = self.executar("--condicao", "com-exemplos", "--exemplos", str(self.arquivo(ruim)))
        self.assertEqual(proc.returncode, 2)
        self.assertFalse(self.chamadas.exists())

    def test_exemplos_exigem_a_condicao(self):
        proc = self.executar("--exemplos", str(self.arquivo(exemplos())))
        self.assertEqual(proc.returncode, 2)
        proc = self.executar("--condicao", "com-exemplos")
        self.assertEqual(proc.returncode, 2)


class EvidenciaComExemplosTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("verificar_exemplos", VERIFICAR)
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    def cabecalho(self, **extra):
        dados = {"schema_version": 3, "commit": "a" * 40, "dataset_sha256": "c" * 64, "cliente": "claude",
                 "modelo": "m-1", "modelo_avaliador": "av-1", "esforco": "low", "rodadas": 2,
                 "resultados": [], "condicao": "com-exemplos", "exemplos_sha256": "d" * 64}
        dados.update(extra)
        return dados

    def test_esquema_3_aceito(self):
        self.mod.conferir_cabecalho(self.cabecalho())

    def test_esquema_3_invalido(self):
        for extra in ({"condicao": "com-base"}, {"exemplos_sha256": "x"}):
            with self.subTest(extra), self.assertRaises(ValueError):
                self.mod.conferir_cabecalho(self.cabecalho(**extra))

    def test_condicao_e_hash_entram_na_comparabilidade(self):
        self.assertIn("exemplos_sha256", self.mod.CAMPOS_COMPARAVEIS)
        self.assertIn("condicao", self.mod.CAMPOS_COMPARAVEIS)


if __name__ == "__main__":
    unittest.main()
