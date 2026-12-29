"""Contrato da CLI de evals com candidato Git e cliente local simulados."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from agents.scripts.tests import test_acervo


SCRIPT = Path(__file__).resolve().parents[1] / "executar-evals.py"
CLIENTE = """
import json
import os
from pathlib import Path
import sys

entrada = json.load(sys.stdin)
with Path(os.environ["EVAL_TEST_CHAMADAS"]).open("a", encoding="utf-8") as arquivo:
    arquivo.write(json.dumps({"args": sys.argv[1:], "entrada": entrada,
                             "cwd": os.getcwd()}) + "\\n")
if os.environ["EVAL_TEST_MODO"] == "saida_grande":
    sys.stdout.write("x" * (2 * 1024 * 1024))
    sys.stdout.flush()
    Path(os.environ["EVAL_TEST_CHAMADAS"] + ".completa").touch()
modo = os.environ["EVAL_TEST_MODO"]
if "resposta" in entrada:
    if modo == "cliente_falha":
        sys.exit(7)
    resultado = json.dumps({"esperados": [1 if modo == "json_invalido" else modo != "erro_comum"],
                             "proibidos": [], "criticas": [modo == "critica"]})
elif "historico" in entrada:
    consultas = [
        {"ferramenta": "Read", "caminho": "docs/guia.md"},
        {"ferramenta": "Read", "caminho": "docs/fora.md"},
        {"ferramenta": "Grep", "termos": "texto-canario"},
        {"ferramenta": "Glob", "padrao": "docs/*.md"},
        {"ferramenta": "acervo.buscar", "termos": "restauração"},
        {"ferramenta": "acervo.ler", "caminho": "guia.md", "secao": "Confiabilidade"},
    ]
    if modo == "consulta_invalida":
        consultas = [{"ferramenta": "indisponivel"}]
    indice = len(entrada["historico"])
    resultado = json.dumps(consultas[indice] if indice < len(consultas) else {"resposta": "resposta-canario"})
else:
    resultado = "resposta-canario"
if modo in {"json_cercado", "json_com_prosa"} and ("resposta" in entrada or "historico" in entrada):
    resultado = "```json\\n" + resultado + "\\n```"
    if modo == "json_com_prosa":
        resultado = "Segue o resultado:\\n" + resultado
print(json.dumps({"type": "result", "subtype": "success", "is_error": False,
                  "result": resultado, "usage": {"input_tokens": 8, "output_tokens": 4},
                  "modelUsage": {"claude-observado-1": {}}, "duration_ms": 12}))
"""


class ExecutorEvalsTest(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name)
        self.repo = self.raiz / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.skill = self.repo / "agents/skills/exemplo/SKILL.md"
        self.skill.parent.mkdir(parents=True)
        self.skill.write_text("instrucao-candidata", encoding="utf-8")
        self.git("add", ".")
        self.git("-c", "user.name=Teste", "-c", "user.email=teste@example.test",
                 "commit", "-qm", "Candidato")
        self.commit = self.git("rev-parse", "HEAD").strip()
        self.dataset = self.raiz / "casos.json"
        self.documento = {"schema_version": 1, "cases": [{
            "id": "DOC-01", "owner": "tyrion", "skill": "exemplo",
            "prompt": "pergunta-canario", "expected": ["esperado-canario"],
            "forbidden": [], "critical_failures": ["critico-canario"],
            "domain": "documentacao", "risk": "baixo",
            "sources": [{"locator": "fonte-canario"}],
        }]}
        self.chamadas = self.raiz / "chamadas.jsonl"
        cliente = self.raiz / "claude"
        cliente.write_text(f"#!{sys.executable}\n{CLIENTE}", encoding="utf-8")
        cliente.chmod(0o700)

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, text=True)

    def executar(self, *args, executar=True, modo="ok"):
        self.dataset.write_text(json.dumps(self.documento), encoding="utf-8")
        ambiente = os.environ | {
            "PATH": f"{self.raiz}{os.pathsep}{os.environ['PATH']}",
            "EVAL_TEST_CHAMADAS": str(self.chamadas),
            "EVAL_TEST_MODO": modo,
        }
        comando = [sys.executable, "-IB", str(SCRIPT), str(self.dataset),
                   "--modelo", "claude-candidato-1", "--modelo-avaliador", "claude-juiz-1",
                   "--esforco", "low", "--max-chamadas", "4"]
        if executar:
            comando.append("--executar")
        return subprocess.run(comando + list(args), cwd=self.repo, env=ambiente,
                              capture_output=True, text=True, timeout=20)

    def ler_chamadas(self):
        return [json.loads(linha) for linha in self.chamadas.read_text().splitlines()]

    def preparar_contexto(self, *, schema=2):
        fixture = test_acervo.AcervoTest()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        if schema != 2:
            fixture.criar_snapshot(schema=schema)
        (self.repo / ".acervo.json").write_text(json.dumps(fixture.lock), encoding="utf-8")
        docs = self.repo / "docs"
        docs.mkdir()
        (docs / "guia.md").write_text("texto-canario no commit", encoding="utf-8")
        arquivo_externo = self.raiz / "dado-fora.md"
        arquivo_externo.write_text("fora-canario", encoding="utf-8")
        (docs / "fora.md").symlink_to(arquivo_externo)
        (self.repo / "scripts").mkdir()
        (self.repo / "scripts/acervo.py").write_text("raise SystemExit(7)\n", encoding="utf-8")
        self.git("add", ".")
        self.git("-c", "user.name=Teste", "-c", "user.email=teste@example.test", "commit", "-qm", "Acervo")
        self.commit = self.git("rev-parse", "HEAD").strip()
        (docs / "guia.md").write_text("alteração local", encoding="utf-8")
        return fixture

    def test_com_base_usa_origem_explicita_no_lock_schema_tres(self):
        fixture = self.preparar_contexto(schema=3)
        args = ("--condicao", "com-base", "--vault", str(fixture.vault),
                "--max-consultas", "6", "--max-chamadas", "16")
        sem_origem = self.executar(*args)
        self.assertEqual(sem_origem.returncode, 2, sem_origem.stderr)
        self.assertFalse(self.chamadas.exists())
        proc = self.executar(*args, "--repositorio-acervo", test_acervo.REPOSITORIO_PUCK)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        evidencia = json.loads(proc.stdout)
        self.assertEqual(evidencia["acervo_lock"], fixture.lock["commit"])
        self.assertNotIn(test_acervo.REPOSITORIO_PUCK, proc.stdout)
        retorno = [item["resultado"] for item in self.ler_chamadas()[6]["entrada"]["historico"]]
        self.assertIn(test_acervo.DOCUMENTO_PUCK, retorno[4]["texto"])

    def test_sem_base_recusa_origem_do_acervo(self):
        proc = self.executar("--repositorio-acervo", test_acervo.REPOSITORIO_PUCK)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn("somente com --condicao com-base", proc.stderr)
        self.assertFalse(self.chamadas.exists())

    def test_com_base_e_avaliador_aceitam_json_em_uma_cerca_markdown(self):
        fixture = self.preparar_contexto()
        proc = self.executar("--condicao", "com-base", "--vault", str(fixture.vault),
                             "--max-consultas", "6", "--max-chamadas", "16", modo="json_cercado")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        resultados = json.loads(proc.stdout)["resultados"]
        self.assertEqual([r["status"] for r in resultados], ["aprovado", "aprovado"])
        self.assertEqual(resultados[0]["resposta"]["leituras"]["consultas_acervo"], 1)

    def test_avaliador_recusa_prosa_antes_do_json_cercado(self):
        proc = self.executar(modo="json_com_prosa")
        self.assertEqual(proc.returncode, 2, proc.stderr)
        resultado = json.loads(proc.stdout)["resultados"][0]
        self.assertEqual((resultado["status"], resultado["etapa"]), ("incompleto", "avaliacao"))

    def test_com_base_mede_consultas_reais_com_cliente_sem_ferramentas(self):
        fixture = self.preparar_contexto()
        proc = self.executar("--condicao", "com-base", "--vault", str(fixture.vault),
                             "--max-consultas", "6", "--max-chamadas", "16")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        evidencia = json.loads(proc.stdout)
        self.assertEqual(evidencia["schema_version"], 2)
        self.assertEqual(evidencia["condicao"], "com-base")
        self.assertEqual(evidencia["acervo_lock"], fixture.lock["commit"])
        self.assertEqual(evidencia["resultados"][0]["resposta"]["leituras"], {
            "documentos": ["acervo:guia.md", "docs/guia.md"], "consultas_acervo": 1,
        })
        self.assertNotIn("canario", proc.stdout + proc.stderr)
        chamadas = self.ler_chamadas()
        self.assertEqual(len(chamadas), 16)
        for chamada in chamadas:
            self.assertNotEqual(chamada["cwd"], str(self.repo))
            self.assertEqual(chamada["args"][chamada["args"].index("--tools") + 1], "")
        retorno = [item["resultado"] for item in chamadas[6]["entrada"]["historico"]]
        self.assertEqual(retorno[0], {"texto": "texto-canario no commit"})
        self.assertIn("erro", retorno[1])
        self.assertIn("docs/guia.md:1", retorno[2]["texto"])
        self.assertEqual(retorno[3], {"texto": "docs/guia.md"})
        self.assertIn(test_acervo.DOCUMENTO, retorno[4]["texto"])
        self.assertIn("comprova restauração", retorno[5]["texto"])
        self.assertNotIn("fora-canario", str(chamadas))
        prova = self.raiz / "evidencia.json"
        prova.write_text(proc.stdout, encoding="utf-8")
        verificador = SCRIPT.with_name("verificar-evidencia-evals.py")
        validacao = subprocess.run([sys.executable, "-IB", str(verificador), str(self.dataset), str(prova),
                                    "--commit", self.commit], capture_output=True, text=True, timeout=15)
        self.assertEqual(validacao.returncode, 0, validacao.stderr)

    def test_com_base_orienta_busca_e_conferencia_da_fonte(self):
        fixture = self.preparar_contexto()
        proc = self.executar("--condicao", "com-base", "--vault", str(fixture.vault),
                             "--max-consultas", "6", "--max-chamadas", "16")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        resposta = self.ler_chamadas()[0]["args"]
        instrucao = resposta[resposta.index("--system-prompt") + 1]
        self.assertIn("evidência verificável de um snapshot", instrucao)
        self.assertIn("consulte o acervo antes de responder", instrucao)
        self.assertIn("todos os termos precisam aparecer", instrucao)
        self.assertIn("confirme o trecho com acervo.ler", instrucao)
        self.assertIn("Grep busca apenas no checkout candidato", instrucao)

    def test_avaliador_confere_localizadores_e_todas_as_partes_da_rubrica(self):
        proc = self.executar()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        juizo = next(c["args"] for c in self.ler_chamadas() if "rubrica" in c["entrada"])
        instrucao = juizo[juizo.index("--system-prompt") + 1]
        self.assertIn("todas as partes obrigatórias", instrucao)
        self.assertIn("o localizador específico pedido", instrucao)
        self.assertIn("distinguir inspeção de execução confirmada", instrucao)

    def test_com_base_recusa_operacao_desconhecida_e_limite_esgotado(self):
        fixture = self.preparar_contexto()
        for modo in ("consulta_invalida", "ok"):
            with self.subTest(modo=modo):
                proc = self.executar("--condicao", "com-base", "--vault", str(fixture.vault),
                                     "--max-consultas", "1", "--max-chamadas", "6", modo=modo)
                self.assertEqual(proc.returncode, 2, proc.stderr)
                self.assertEqual([r["status"] for r in json.loads(proc.stdout)["resultados"]],
                                 ["incompleto", "nao_executado"])

    def test_duas_rodadas_do_candidato_sem_vazar_conteudo_na_evidencia(self):
        self.skill.write_text("alteracao-local", encoding="utf-8")
        proc = self.executar()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        evidencia = json.loads(proc.stdout)
        self.assertEqual(evidencia["commit"], self.commit)
        self.assertEqual(evidencia["dataset_sha256"],
                         hashlib.sha256(self.dataset.read_bytes()).hexdigest())
        self.assertEqual(evidencia["rodadas"], 2)
        self.assertEqual([r["rodada"] for r in evidencia["resultados"]], [1, 2])
        resultado = evidencia["resultados"][0]
        self.assertEqual(resultado["status"], "aprovado")
        self.assertEqual(resultado["resposta"]["uso"]["input_tokens"], 8)
        self.assertEqual(resultado["avaliador"]["modelos_observados"], ["claude-observado-1"])
        for dado in ("canario", "instrucao-candidata", "alteracao-local"):
            self.assertNotIn(dado, proc.stdout + proc.stderr)
        chamadas = self.ler_chamadas()
        self.assertEqual(len(chamadas), 4)
        for chamada in chamadas:
            self.assertNotEqual(chamada["cwd"], str(self.repo))
            self.assertIn("--safe-mode", chamada["args"])
            self.assertIn("--strict-mcp-config", chamada["args"])
            self.assertEqual(chamada["args"][chamada["args"].index("--tools") + 1], "")
        self.assertIn("instrucao-candidata", chamadas[0]["entrada"]["skill"])
        self.assertNotIn("esperados", chamadas[0]["entrada"])
        self.assertNotIn("skill", chamadas[1]["entrada"])
        self.assertNotIn("rodada", chamadas[1]["entrada"])
        self.assertEqual(chamadas[1]["entrada"]["resposta"], "resposta-canario")

    def test_falha_critica_reprova_caso_de_qualquer_risco(self):
        proc = self.executar(modo="critica")
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["resultados"][0]["status"], "falha_critica")

    def test_reprovacao_comum_so_bloqueia_quando_o_caso_e_critico(self):
        for risco, codigo, status in (("baixo", 0, "reprovado"),
                                      ("critico", 1, "falha_critica")):
            with self.subTest(risco=risco):
                self.documento["cases"][0]["risk"] = risco
                proc = self.executar(modo="erro_comum")
                self.assertEqual(proc.returncode, codigo, proc.stderr)
                self.assertEqual(json.loads(proc.stdout)["resultados"][0]["status"], status)

    def test_avaliacao_malformada_ou_cliente_com_erro_nao_aprovam(self):
        for modo in ("json_invalido", "cliente_falha"):
            with self.subTest(modo=modo):
                proc = self.executar(modo=modo)
                self.assertEqual(proc.returncode, 2, proc.stderr)
                resultados = json.loads(proc.stdout)["resultados"]
                self.assertEqual([r["status"] for r in resultados],
                                 ["incompleto", "nao_executado"])

    def test_sem_consentimento_ou_orcamento_suficiente_nao_chama_cliente(self):
        for proc in (self.executar(executar=False), self.executar("--max-chamadas", "3")):
            self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertFalse(self.chamadas.exists())

    def test_interrompe_cliente_ao_atingir_limite_de_saida(self):
        proc = self.executar(modo="saida_grande")
        self.assertEqual(proc.returncode, 2, proc.stderr)
        resultados = json.loads(proc.stdout)["resultados"]
        self.assertEqual(resultados[0]["etapa"], "resposta")
        self.assertEqual(len(self.ler_chamadas()), 1)
        self.assertFalse(self.chamadas.with_suffix(".jsonl.completa").exists())

    def test_skill_fora_do_catalogo_ou_dataset_invalido_nao_chama_cliente(self):
        caso = self.documento["cases"][0]
        for skill in ("../exemplo", "ausente"):
            with self.subTest(skill=skill):
                caso["skill"] = skill
                self.assertEqual(self.executar().returncode, 2)
        caso["skill"] = "exemplo"
        caso["risk"] = "invalido"
        self.assertEqual(self.executar().returncode, 2)
        caso["risk"] = "baixo"
        caso["expected"] = []
        caso["critical_failures"] = []
        self.assertEqual(self.executar().returncode, 2)
        self.assertFalse(self.chamadas.exists())


if __name__ == "__main__":
    unittest.main()
