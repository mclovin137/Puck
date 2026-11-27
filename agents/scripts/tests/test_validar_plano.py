import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "validar-plano.py"


def carregar():
    spec = importlib.util.spec_from_file_location("validar_plano", SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def sub(ident="S1", papel="severino", arquivos=("src/a.py",), depende=()):
    return {"id": ident, "papel": papel, "skill": "tdd-workflow", "depende_de": list(depende),
            "arquivos": list(arquivos), "pronto": "testes verdes"}


def plano(*subtarefas):
    return {"versao_esquema": 1, "task_id": "T-1", "objetivo": "objetivo",
            "subtarefas": list(subtarefas) or [sub()]}


class ValidarPlanoTest(unittest.TestCase):
    def setUp(self):
        self.m = carregar()

    def recusa(self, dados, trecho=""):
        with self.assertRaises(self.m.PlanoInvalido) as erro:
            self.m.validar(dados)
        self.assertIn(trecho, str(erro.exception))

    def test_plano_valido(self):
        dados = plano(sub(), sub("S2", arquivos=["docs/**"], depende=["S1"]))
        self.assertEqual(self.m.validar(dados)["arquivos"], ["src/a.py", "docs/**"])

    def test_chaves_fechadas_ids_e_papel(self):
        self.recusa({**plano(), "extra": 1})
        self.recusa(plano({**sub(), "extra": 1}))
        self.recusa(plano(sub("T1")))
        self.recusa(plano(sub("S1234")))
        self.recusa(plano(sub(), sub(arquivos=["b"])), "repetido")
        self.recusa(plano(sub(papel="hacker")), "papel")
        self.recusa(plano(sub(arquivos=[])))
        self.recusa({**plano(), "subtarefas": []})
        self.recusa({**plano(), "versao_esquema": True})

    def test_ciclo_e_dependencia_inexistente(self):
        self.recusa(plano(sub(depende=["S2"]), sub("S2", arquivos=["b"], depende=["S1"])), "ciclo")
        self.recusa(plano(sub(depende=["S1"])), "ciclo")
        self.recusa(plano(sub(depende=["S9"])), "inexistente")

    def test_sobreposicao(self):
        for a, b in (("src/a.py", "src/a.py"), ("src/a.py", "SRC/A.py"), ("src/**", "src/a.py"),
                     ("src/**", "src/x/**"), ("src/x/y", "src/**")):
            with self.subTest(a=a, b=b):
                self.recusa(plano(sub(arquivos=[a]), sub("S2", arquivos=[b])), "sobrepos")

    def test_caminhos_invalidos(self):
        for caminho in ("../a", "a/../b", "/etc/passwd", "a\\b", "a//b", "./a", "a/", "", "**", "*",
                        "a/*.py", "a/**/b", "a?", "a[0]", "a\nb", "C:/a", ".git/config",
                        "x/.GIT/config", ".puck/estado/t.json", ".Puck/Estado/**", ".git/**"):
            with self.subTest(caminho=caminho):
                self.recusa(plano(sub(arquivos=[caminho])))

    def test_sensivel_so_literal_e_com_qualquer_caixa(self):
        for caminho in (".github/**", ".GitHub/workflows/**", ".puck/**", ".claude/**", ".codex/**",
                        "clientes/**", "Clientes/claude/**", "agents/hooks/**", "agents/**",
                        "AGENTS/Hooks/x/**", "x/.claude/**"):
            with self.subTest(glob=caminho):
                self.recusa(plano(sub(arquivos=[caminho])), "sensível")
        for caminho in (".github/workflows/ci.yml", ".puck/gates.json", "AGENTS.md", "sub/Claude.md",
                        "agents/hooks/guarda.py", "CLIENTES/x"):
            with self.subTest(literal=caminho):
                self.assertTrue(self.m.validar(plano(sub(arquivos=[caminho])))["sensivel"])
        self.assertFalse(self.m.validar(plano())["sensivel"])

    def test_papel_restrito_so_dentro_da_fronteira(self):
        self.m.validar(plano(sub(papel="yoda", arquivos=["docs/adr/001.md"])))
        self.m.validar(plano(sub(papel="tyrion", arquivos=["README.md", "docs/guias/**"])))
        for papel, caminho in (("yoda", "src/a.py"), ("yoda", "docs/**"), ("mcqueen", "docs/a.md"),
                               ("tyrion", "docs/**"), ("tyrion", "docs/rules.md"),
                               ("tyrion", "docs/Agentes/x.md"), ("sherlock", "docs/prdx/a.md")):
            with self.subTest(papel=papel, caminho=caminho):
                self.recusa(plano(sub(papel=papel, arquivos=[caminho])), "fronteira")

    def test_no_maximo_30_entradas(self):
        self.m.validar(plano(sub(arquivos=[f"a/{n}" for n in range(30)])))
        self.recusa(plano(sub(arquivos=[f"a/{n}" for n in range(31)])), "30")
        self.recusa(plano(sub(arquivos=[f"a/{n}" for n in range(16)]),
                          sub("S2", arquivos=[f"b/{n}" for n in range(15)])), "30")

    def test_cli_codigos_de_saida(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "p.json"
            rodar = lambda *a: subprocess.run([sys.executable, "-B", str(SCRIPT), *a],
                                              capture_output=True, text=True).returncode
            arquivo.write_text(json.dumps(plano()), encoding="utf-8")
            self.assertEqual(rodar(str(arquivo)), 0)
            self.assertEqual(rodar(str(arquivo), "--task", "T-1"), 0)
            self.assertEqual(rodar(str(arquivo), "--task", "T-2"), 1)
            arquivo.write_text('{"versao_esquema":1,"versao_esquema":1}', encoding="utf-8")
            self.assertEqual(rodar(str(arquivo)), 1)
            self.assertEqual(rodar(str(Path(pasta) / "ausente.json")), 2)
            link = Path(pasta) / "link.json"
            link.symlink_to(arquivo)
            self.assertEqual(rodar(str(link)), 2)
            self.assertEqual(rodar(), 2)


if __name__ == "__main__":
    unittest.main()
