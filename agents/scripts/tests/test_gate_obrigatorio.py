"""RED do gate-obrigatorio (v1.9.0 bloco 2b, RNF09): script verificar-gate.py e contrato dos templates de CI.

O workflow chama `python3 scripts/ci/verificar-gate.py <jobs>`; o bit de execucao nao e conferido.
Contrato dos templates sem biblioteca YAML (decisoes 6 e 7 do refino).
"""
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "agents/templates/ci/gate/verificar-gate.py"
CI = ROOT / "agents/templates/ci/ci.yml"
RAPIDA = ROOT / "agents/templates/ci/ci-rapida.yml"
JOBS_CI = ["code-review", "security-review", "test-review", "architecture-review"]
PRAZO = 10


def rodar(*args, needs=None):
    env = {k: v for k, v in os.environ.items() if k != "NEEDS"}
    if needs is not None:
        env["NEEDS"] = needs if isinstance(needs, str) else json.dumps(needs)
    return subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), *args], capture_output=True, text=True,
                          env=env, timeout=PRAZO)


def ok(*jobs):
    return {j: {"result": "success", "outputs": {}} for j in jobs}


class GateScriptTests(unittest.TestCase):
    def recusa(self, r, *trechos):
        self.assertEqual(r.returncode, 1, (r.stdout, r.stderr))
        for t in trechos:
            self.assertIn(t, r.stderr)

    def test_script_existe(self):
        self.assertTrue(SCRIPT.is_file(), SCRIPT)

    def test_todos_success_aprova_na_ordem_dos_argumentos(self):
        r = rodar("b", "a", needs=ok("a", "b"))
        self.assertEqual((r.returncode, r.stdout.splitlines()), (0, ["b=success", "a=success"]), r.stderr)

    def test_job_ausente(self):
        self.recusa(rodar("a", "b", needs=ok("a")), "b")

    def test_cancelled(self):
        n = ok("a", "b"); n["b"]["result"] = "cancelled"
        self.recusa(rodar("a", "b", needs=n), "b", "cancelled")

    def test_skipped(self):
        n = ok("a", "b"); n["a"]["result"] = "skipped"
        self.recusa(rodar("a", "b", needs=n), "a", "skipped")

    def test_failure(self):
        n = ok("a"); n["a"]["result"] = "failure"
        self.recusa(rodar("a", needs=n), "a", "failure")

    def test_resultado_com_caixa_ou_espaco_diferente_de_success(self):
        for valor in ("Success", "success ", " success", "SUCCESS"):
            with self.subTest(valor=valor):
                n = ok("a"); n["a"]["result"] = valor
                self.recusa(rodar("a", needs=n), "a", repr(valor))

    def test_saida_sem_quebra_de_linha_crua_nem_comando_de_workflow(self):
        n = ok("a"); n["a"]["result"] = "x\n::error::pwn"
        n["b\n::error::job"] = {"result": "success"}
        r = rodar("a", needs=n)
        self.assertEqual(r.returncode, 1)
        for linha in (r.stdout + r.stderr).splitlines():
            self.assertFalse(linha.lstrip().startswith("::"), linha)
        self.assertEqual(len(r.stdout.splitlines()), 1)

    def test_resultado_desconhecido(self):
        n = ok("a"); n["a"]["result"] = "talvez"
        self.recusa(rodar("a", needs=n), "a", "talvez")

    def test_job_extra_fora_da_lista(self):
        self.recusa(rodar("a", needs=ok("a", "novo")), "novo")

    def test_json_invalido(self):
        self.recusa(rodar("a", needs="{nao e json"))

    def test_needs_ausente(self):
        self.recusa(rodar("a"), "NEEDS")

    def test_needs_vazio(self):
        self.recusa(rodar("a", needs=""))

    def test_needs_nao_objeto(self):
        for valor in ("[]", '"success"', "null", "1"):
            with self.subTest(valor=valor):
                self.recusa(rodar("a", needs=valor))

    def test_valor_sem_result_ou_nao_string(self):
        for valor in ({"a": {}}, {"a": {"result": 1}}, {"a": {"result": None}}, {"a": "success"}, {"a": None}):
            with self.subTest(valor=valor):
                self.recusa(rodar("a", needs=valor), "a")

    def test_sem_argumentos_rc2(self):
        self.assertEqual(rodar(needs=ok("a")).returncode, 2)

    def test_argumento_duplicado_rc2(self):
        self.assertEqual(rodar("a", "a", needs=ok("a")).returncode, 2)

    def test_nome_de_job_invalido_rc2(self):
        for nome in ("a b", "a;b", "a$(x)", "a/b", "a\nb", "", "ação"):
            with self.subTest(nome=nome):
                self.assertEqual(rodar(nome, needs=ok("a")).returncode, 2)

    def test_argumentos_validados_antes_de_needs(self):
        self.assertEqual(rodar("a", "a", needs="{nao e json").returncode, 2)
        self.assertEqual(rodar("a b").returncode, 2)  # sem NEEDS, mas o argumento invalido vence

    def test_recusa_nao_vai_para_stdout_de_aprovacao(self):
        r = rodar("a", needs={"a": {"result": "failure"}})
        self.assertNotIn("a=success", r.stdout)


def bloco_gate(texto, job="gate"):
    m = re.search(r"(?m)^  " + re.escape(job) + r":\n(?P<corpo>(?:(?:    .*|)\n?)*)", texto)
    return m.group("corpo") if m else None


class GateTemplatesTests(unittest.TestCase):
    def verificar(self, caminho, esperados, job="gate"):
        texto = caminho.read_text()
        gate = bloco_gate(texto, job)
        self.assertIsNotNone(gate, f"{caminho.name}: job gate ausente")
        self.assertRegex(gate, r"(?m)^    if: \$\{\{ always\(\) \}\}\s*$")
        self.assertNotRegex(gate, r"(?m)^    permissions:")
        self.assertRegex(gate, r"(?m)^    name: " + re.escape(job) + r"$")
        needs = re.search(r"(?m)^    needs:\s*\[([^\]]*)\]", gate)
        self.assertIsNotNone(needs, "needs em lista de linha unica")
        needs = [n.strip() for n in needs.group(1).split(",") if n.strip()]
        linha = re.search(r"(?m)python3 scripts/ci/verificar-gate\.py (?P<args>[^\n]+)$", gate)
        self.assertIsNotNone(linha, "chamada do script ausente")
        args = linha.group("args").split()
        self.assertEqual(sorted(needs), sorted(esperados))
        self.assertEqual(sorted(args), sorted(needs))
        self.assertEqual(len(args), len(set(args)))
        self.assertRegex(gate, r"(?m)^\s+NEEDS: \$\{\{ toJSON\(needs\) \}\}\s*$")
        run = re.search(r"(?ms)^\s+run:\s*(?P<corpo>.*?)(?=^\s+- |\Z)", gate)
        self.assertIsNotNone(run, "run ausente")
        self.assertNotIn("${{", run.group("corpo"))
        # checkout: mesmo SHA do restante do arquivo e sem credenciais persistidas
        shas = set(re.findall(r"actions/checkout@([0-9a-f]{40})", texto))
        self.assertEqual(len(shas), 1, shas)
        self.assertRegex(gate, r"actions/checkout@" + next(iter(shas)))
        self.assertRegex(gate, r"persist-credentials: false")
        self.assertNotIn("fetch-depth", gate)

    def test_ci_completa_tem_gate_com_script(self):
        self.verificar(CI, JOBS_CI)

    def test_ci_rapida_tem_gate_com_script(self):
        self.verificar(RAPIDA, ["testes-e-segredos"], "gate-rapida")
        self.assertIn("testes-e-segredos:", RAPIDA.read_text())  # job existente permanece


if __name__ == "__main__":
    unittest.main()
