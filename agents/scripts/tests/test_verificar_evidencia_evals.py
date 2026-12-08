"""Contrato offline do verificador de evidências de evals."""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "verificar-evidencia-evals.py"
CANDIDATO = "a" * 40
ANTERIOR = "b" * 40


class EvidenciaEvalsTest(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        raiz = Path(pasta.name)
        self.dataset = raiz / "dataset.json"
        self.evidencia = raiz / "evidencia.json"
        self.anterior = raiz / "anterior.json"
        self.caso = {
            "id": "DOC-01", "owner": "tyrion", "skill": "exemplo",
            "prompt": "pergunta-canario", "expected": ["esperado-canario"],
            "forbidden": [], "critical_failures": ["critico-canario"],
            "domain": "documentacao", "risk": "critico",
            "sources": [{"locator": "fonte-canario"}],
        }
        self.escrever_dataset()
        metricas = {"uso": {"input_tokens": 3}, "modelos_observados": [], "duracao_ms": None}
        self.dados = {
            "schema_version": 1, "commit": CANDIDATO, "cliente": "claude",
            "modelo": "modelo-1", "modelo_avaliador": "avaliador-1", "esforco": "low",
            "rodadas": 2, "resultados": [
                {"id": "DOC-01", "skill": "exemplo", "rodada": rodada, "status": "aprovado",
                 "resposta": metricas, "avaliador": metricas,
                 "criterios": {"esperados": [True], "proibidos": [], "criticas": [False]}}
                for rodada in (1, 2)
            ],
        }
        self.sincronizar_hash()

    def escrever_dataset(self):
        self.dataset.write_text(json.dumps({"schema_version": 1, "cases": [self.caso]}),
                                encoding="utf-8")

    def sincronizar_hash(self):
        self.dados["dataset_sha256"] = hashlib.sha256(self.dataset.read_bytes()).hexdigest()

    def verificar(self, *, escrever=True, base=None):
        comando = [sys.executable, "-IB", str(SCRIPT), str(self.dataset), str(self.evidencia),
                   "--commit", CANDIDATO]
        if escrever:
            self.evidencia.write_text(json.dumps(self.dados), encoding="utf-8")
        if base is not None:
            self.anterior.write_text(json.dumps(base), encoding="utf-8")
            comando += ["--anterior", str(self.anterior)]
        return subprocess.run(comando, capture_output=True, text=True, timeout=10)

    def conferir(self, processo, codigo, mensagem):
        self.assertEqual(processo.returncode, codigo, processo.stdout + processo.stderr)
        self.assertIn(mensagem, processo.stdout + processo.stderr)
        self.assertNotIn("canario", processo.stdout + processo.stderr)

    def test_prova_completa_sem_falha_critica(self):
        self.conferir(self.verificar(), 0, "2/2")

    def test_commit_dataset_ou_arquivo_divergente(self):
        self.conferir(self.verificar(escrever=False), 2, "ler")
        self.dados["commit"] = ANTERIOR
        self.conferir(self.verificar(), 2, "commit")
        self.dados["commit"] = CANDIDATO
        self.dataset.write_bytes(self.dataset.read_bytes() + b"\n")
        self.conferir(self.verificar(), 2, "SHA-256")

    def test_exige_todas_as_rodadas_sem_duplicacao(self):
        removido = self.dados["resultados"].pop()
        self.conferir(self.verificar(), 2, "grade")
        self.dados["resultados"].append(removido | {"rodada": 1})
        self.conferir(self.verificar(), 2, "grade")

    def test_recomputa_o_resultado_critico(self):
        resultado = self.dados["resultados"][0]
        resultado["criterios"]["esperados"] = [False]
        self.conferir(self.verificar(), 2, "status")
        resultado["status"] = "falha_critica"
        self.conferir(self.verificar(), 1, "DOC-01")

    def test_rejeita_dados_alheios_ao_esquema_e_json_ambiguo(self):
        resultado = self.dados["resultados"][0]
        resultado["texto"] = "resposta-canario"
        self.conferir(self.verificar(), 2, "campos")
        del resultado["texto"]
        self.evidencia.write_text('{"commit": "canario", ' + json.dumps(self.dados)[1:],
                                  encoding="utf-8")
        self.conferir(self.verificar(escrever=False), 2, "ler")

    def test_incompleto_e_tamanho_da_rubrica_invalidam_a_prova(self):
        resultado = self.dados["resultados"][0]
        resultado["criterios"]["esperados"] = []
        self.conferir(self.verificar(), 2, "rubrica")
        self.dados["resultados"][0] = {"id": "DOC-01", "skill": "exemplo", "rodada": 1,
                                      "status": "incompleto", "etapa": "resposta"}
        self.conferir(self.verificar(), 2, "incompleta")

    def test_compara_reprovacoes_comuns_so_em_condicoes_equivalentes(self):
        self.caso["risk"] = "baixo"
        self.escrever_dataset()
        self.sincronizar_hash()
        anterior = copy.deepcopy(self.dados) | {"commit": ANTERIOR}
        resultado = self.dados["resultados"][0]
        resultado["criterios"]["esperados"] = [False]
        resultado["status"] = "reprovado"
        self.conferir(self.verificar(base=anterior), 1, "Regressão em DOC-01")
        anterior["modelo"] = "outro"
        self.conferir(self.verificar(base=anterior), 0, "não comparável")

    def reprovar_rodada(self, dados, indice):
        resultado = dados["resultados"][indice]
        resultado["criterios"]["esperados"] = [False]
        resultado["status"] = "reprovado"

    def test_regressao_nao_critica_reprova_so_com_queda_de_metade(self):
        self.caso["risk"] = "baixo"
        self.escrever_dataset()
        self.sincronizar_hash()
        anterior = copy.deepcopy(self.dados) | {"commit": ANTERIOR}
        self.conferir(self.verificar(base=anterior), 0, "DOC-01: 2/2 → 2/2")
        self.reprovar_rodada(self.dados, 0)
        self.conferir(self.verificar(base=anterior), 1, "DOC-01: 2/2 → 1/2")
        self.reprovar_rodada(self.dados, 1)
        self.conferir(self.verificar(base=anterior), 1, "Regressão em DOC-01")

    def test_melhora_e_empate_sem_aprovacao_nao_reprovam(self):
        self.caso["risk"] = "baixo"
        self.escrever_dataset()
        self.sincronizar_hash()
        anterior = copy.deepcopy(self.dados) | {"commit": ANTERIOR}
        self.reprovar_rodada(anterior, 0)
        self.conferir(self.verificar(base=anterior), 0, "DOC-01: 1/2 → 2/2")
        self.reprovar_rodada(anterior, 1)
        self.reprovar_rodada(self.dados, 0)
        self.reprovar_rodada(self.dados, 1)
        processo = self.verificar(base=anterior)
        self.conferir(processo, 0, "DOC-01: 0/2 → 0/2")
        self.assertNotIn("Regressão", processo.stdout)

    def evidencia_com_base(self, dados):
        dados = copy.deepcopy(dados) | {"schema_version": 2, "condicao": "com-base", "acervo_lock": "c" * 40}
        for resultado in dados["resultados"]:
            resultado["resposta"] = resultado["resposta"] | {
                "leituras": {"documentos": ["acervo:Projeto/Roadmap.md"], "consultas_acervo": 2}}
        return dados

    def test_esquema_2_com_base_valida_leituras_e_so_compara_mesma_condicao(self):
        sem_base = copy.deepcopy(self.dados) | {"commit": ANTERIOR}
        self.dados = self.evidencia_com_base(self.dados)
        self.conferir(self.verificar(), 0, "Rodadas aprovadas: 2/2")
        self.conferir(self.verificar(base=sem_base), 0, "não comparável")
        self.conferir(self.verificar(base=self.evidencia_com_base(sem_base)), 0, "DOC-01: 2/2 → 2/2")
        for alteracao in ({"condicao": "sem-base"}, {"acervo_lock": "curto"}):
            with self.subTest(alteracao=alteracao):
                self.conferir(self.verificar_com(self.dados | alteracao), 2, "Evidência recusada")
        leituras = self.dados["resultados"][0]["resposta"]["leituras"]
        leituras["documentos"] = ["b", "a"]
        self.conferir(self.verificar(), 2, "Evidência recusada")
        leituras["documentos"] = ["a"]
        self.dados["resultados"][0]["avaliador"] = self.dados["resultados"][0]["avaliador"] | {
            "leituras": {"documentos": [], "consultas_acervo": 0}}
        self.conferir(self.verificar(), 2, "Evidência recusada")

    def test_esquema_1_recusa_leituras(self):
        self.dados["resultados"][0]["resposta"] = self.dados["resultados"][0]["resposta"] | {
            "leituras": {"documentos": [], "consultas_acervo": 0}}
        self.conferir(self.verificar(), 2, "Evidência recusada")

    def verificar_com(self, dados):
        original, self.dados = self.dados, dados
        try:
            return self.verificar()
        finally:
            self.dados = original

    def test_regra_de_regressao(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("verificar_evidencia_evals", SCRIPT)
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        casos = {(4, 2): True, (4, 3): False, (3, 1): True, (3, 2): False, (1, 0): True, (0, 0): False,
                 (2, 3): False}
        for (antes, agora), esperado in casos.items():
            with self.subTest(antes=antes, agora=agora):
                self.assertIs(modulo.regrediu(antes, agora), esperado)

    def test_template_opcional_e_fluxo_de_promocao(self):
        raiz = self.dataset.parent
        repo = raiz / "projeto"
        repo.mkdir()
        scripts = SCRIPT.parent
        aplicador = [sys.executable, str(scripts / "aplicar-template-projeto.py"), str(repo),
                     "--versao", "v0.0.1"]
        subprocess.run(aplicador, check=True, capture_output=True, timeout=20)
        arquivo_workflow = repo / ".github/workflows/evals.yml"
        self.assertFalse(arquivo_workflow.exists())
        subprocess.run(aplicador + ["--com-evals"], check=True, capture_output=True, timeout=20)
        workflow = arquivo_workflow.read_text(encoding="utf-8")
        self.assertIn("contents: read", workflow)
        self.assertIn("persist-credentials: false", workflow)
        passo = textwrap.dedent(workflow.split("        run: |\n", 1)[1])

        def git(*args):
            return subprocess.check_output(["git", *args], cwd=repo, text=True, timeout=10).strip()

        def commit(mensagem):
            git("add", "--all")
            git("-c", "user.name=Teste", "-c", "user.email=teste@example.test",
                "commit", "-qm", mensagem)
            return git("rev-parse", "HEAD")

        def executar():
            return subprocess.run(["bash", "-eo", "pipefail", "-c", passo], cwd=repo,
                                  env=os.environ | {"BASE_SHA": base},
                                  capture_output=True, text=True, timeout=10)

        git("init", "-q")
        evals = repo / "evals"
        evals.mkdir()
        (evals / "dataset.json").write_bytes(self.dataset.read_bytes())
        anterior = commit("Versão anterior")
        resultado = evals / "evidencia.json"
        resultado.write_text(json.dumps(self.dados | {"commit": anterior}), encoding="utf-8")
        base = commit("Evidência anterior")
        (repo / "candidato.txt").write_text("versão nova", encoding="utf-8")
        candidato = commit("Candidato")
        self.conferir(executar(), 2, "alterar apenas")
        resultado.write_text(json.dumps(self.dados | {"commit": candidato}), encoding="utf-8")
        commit("Evidência candidata")
        self.conferir(executar(), 0, "DOC-01: 2/2 → 2/2")
        (repo / "candidato.txt").write_text("outra versão", encoding="utf-8")
        commit("Alteração depois da evidência")
        self.conferir(executar(), 2, "alterar apenas")

        resultado.unlink()
        resultado.mkdir()
        arquivo_invalido = resultado / "texto.txt"
        arquivo_invalido.write_text("formato antigo inválido", encoding="utf-8")
        base = commit("Evidência anterior inválida")
        arquivo_invalido.unlink()
        resultado.rmdir()
        candidato = commit("Próximo candidato")
        resultado.write_text(json.dumps(self.dados | {"commit": candidato}), encoding="utf-8")
        commit("Outra evidência candidata")
        self.conferir(executar(), 0, "Comparação indisponível")


if __name__ == "__main__":
    unittest.main()
