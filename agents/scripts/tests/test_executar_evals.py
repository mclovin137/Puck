"""Contrato da CLI de evals com candidato Git e cliente local simulados."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "executar-evals.py"
CLIENTE = """
import json
import os
from pathlib import Path
import sys

entrada = json.load(sys.stdin)
with Path(os.environ["EVAL_TEST_CHAMADAS"]).open("a", encoding="utf-8") as arquivo:
    arquivo.write(json.dumps({"args": sys.argv[1:], "entrada": entrada, "cwd": os.getcwd(),
                             "acervo": os.path.isfile("scripts/acervo.py"),
                             "git": os.path.exists(".git")}) + "\\n")
stream = "stream-json" in sys.argv
if os.environ["EVAL_TEST_MODO"] == "saida_grande":
    sys.stdout.write("x" * (2 * 1024 * 1024))
    sys.stdout.flush()
    Path(os.environ["EVAL_TEST_CHAMADAS"] + ".completa").touch()
if "resposta" in entrada:
    modo = os.environ["EVAL_TEST_MODO"]
    if modo == "cliente_falha":
        sys.exit(7)
    resultado = json.dumps({"esperados": [1 if modo == "json_invalido" else modo != "erro_comum"],
                             "proibidos": [], "criticas": [modo == "critica"]})
else:
    resultado = "resposta-canario"
if stream:
    usos = [
        {"type": "tool_use", "name": "Read", "input": {"file_path": os.path.join(os.getcwd(), "docs/guia.md")}},
        {"type": "tool_use", "name": "Read", "input": {"file_path": "/etc/hostname"}},
        {"type": "tool_use", "name": "Bash", "input": {"command": 'python3 scripts/acervo.py ler "Projeto/Roadmap.md" --secao "Fase 1"'}},
        {"type": "tool_use", "name": "Bash", "input": {"command": 'python3 scripts/acervo.py buscar "termo-canario"'}},
        {"type": "tool_use", "name": "Bash", "input": {"command": "cat segredo-canario"}},
    ]
    print(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "x"}, *usos]}}))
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

    def preparar_acervo(self):
        (self.repo / "scripts").mkdir()
        (self.repo / "scripts/acervo.py").write_text("print('leitor')\n", encoding="utf-8")
        (self.repo / ".acervo.json").write_text(json.dumps({"schema": 2, "commit": "c" * 40}), encoding="utf-8")
        (self.repo / "docs").mkdir()
        (self.repo / "docs/guia.md").write_text("guia\n", encoding="utf-8")
        self.git("add", ".")
        self.git("-c", "user.name=Teste", "-c", "user.email=teste@example.test", "commit", "-qm", "Acervo")
        self.commit = self.git("rev-parse", "HEAD").strip()

    def test_com_base_consulta_o_acervo_numa_copia_e_registra_leituras(self):
        self.preparar_acervo()
        proc = self.executar("--condicao", "com-base")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        evidencia = json.loads(proc.stdout)
        self.assertEqual((evidencia["schema_version"], evidencia["condicao"], evidencia["acervo_lock"]),
                         (2, "com-base", "c" * 40))
        leituras = evidencia["resultados"][0]["resposta"]["leituras"]
        self.assertEqual(leituras, {"documentos": ["acervo:Projeto/Roadmap.md", "docs/guia.md"],
                                    "consultas_acervo": 1})
        self.assertNotIn("leituras", evidencia["resultados"][0]["avaliador"])
        self.assertNotIn("canario", proc.stdout + proc.stderr)
        resposta, avaliacao = self.ler_chamadas()[:2]
        argumentos = resposta["args"]
        self.assertEqual(argumentos[argumentos.index("--tools") + 1], "Bash,Read,Grep,Glob")
        permitidas = argumentos[argumentos.index("--allowedTools") + 1:argumentos.index("--model")]
        self.assertEqual(permitidas, ["Bash(python3 scripts/acervo.py buscar:*)",
                                      "Bash(python3 scripts/acervo.py ler:*)", "Read", "Grep", "Glob"])
        self.assertTrue(resposta["acervo"])
        self.assertFalse(resposta["git"])
        self.assertNotEqual(resposta["cwd"], str(self.repo))
        self.assertEqual(avaliacao["args"][avaliacao["args"].index("--tools") + 1], "")
        self.assertNotIn("--allowedTools", avaliacao["args"])
        evidencia_arquivo = self.raiz / "evidencia.json"
        evidencia_arquivo.write_text(proc.stdout, encoding="utf-8")
        verificador = Path(__file__).resolve().parents[1] / "verificar-evidencia-evals.py"
        conferencia = subprocess.run([sys.executable, "-IB", str(verificador), str(self.dataset),
                                      str(evidencia_arquivo), "--commit", self.commit],
                                     capture_output=True, text=True, timeout=20)
        self.assertEqual(conferencia.returncode, 0, conferencia.stdout + conferencia.stderr)

    def test_com_base_sem_leitor_ou_lock_nao_chama_cliente(self):
        proc = self.executar("--condicao", "com-base")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("scripts/acervo.py", proc.stderr)
        self.assertFalse(self.chamadas.exists())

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
