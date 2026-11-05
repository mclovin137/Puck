import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location("revisar_arquitetura", ROOT / "manutencao/revisar-arquitetura.py")
arquitetura = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(arquitetura)


class RevisarArquiteturaTests(unittest.TestCase):
    def test_configuracao_invalida_falha_sem_defaults(self):
        for raw in ("{", '{"version": 1, "python": {}}',
                    '{"version": 1, "python": {"include": ["../fora"], "exclude": [], "forbid_imports": {}, "max_new_cycles": 0}}'):
            with self.subTest(raw=raw), self.assertRaises(arquitetura.InvalidConfig):
                arquitetura.load_config(raw)

    def test_detecta_import_proibido_e_metrica_sem_executar_conteudo(self):
        facts = arquitetura.Facts({"agents.scripts.helper": "agents/scripts/helper.py"})
        facts.analyze('import socket\nfrom agents.scripts import helper\ndef f(x):\n    if x and not x:\n        return 1\n', "agents.scripts.sample")
        self.assertIn("socket", facts.imports)
        self.assertIn("agents.scripts.helper", facts.edges)
        self.assertEqual(3, facts.functions["f"])

    def test_encontra_componentes_ciclicos(self):
        graph = {"a": {"b"}, "b": {"a", "c"}, "c": set(), "isolated": set()}
        self.assertEqual({("a", "b")}, arquitetura.cyclic_components(graph))

    def test_mudanca_de_configuracao_sem_declaracao_nao_passaria_parser(self):
        with self.assertRaises(arquitetura.InvalidConfig):
            arquitetura.load_config('{"version": 1, "python": {"include": [], "exclude": [], "forbid_imports": {}, "max_new_cycles": "0"}}')

    def test_escopo_sem_cobertura_nao_aprova_revisao_vazia(self):
        from unittest.mock import patch
        cfg = {"include": ["typo"], "exclude": [], "forbid_imports": {}, "max_new_cycles": 0}
        metrics, issues = arquitetura.analyze_tree(".", "0" * 40, ["src/a.py"], cfg)
        self.assertEqual(0, metrics["python_files"])
        self.assertTrue(issues)
        cfg["include"] = ["src"]
        cfg["exclude"] = ["src"]
        _, issues = arquitetura.analyze_tree(".", "0" * 40, ["src/a.py"], cfg)
        self.assertTrue(issues)
        _, base_issues = arquitetura.analyze_tree(".", "0" * 40, [], cfg, require_coverage=False)
        self.assertFalse(base_issues)

    def test_imports_relativos_detectam_ciclo_e_respeitam_init(self):
        modules = {"pkg": "pkg/__init__.py", "pkg.a": "pkg/a.py", "pkg.b": "pkg/b.py"}
        left = arquitetura.Facts(modules)
        left.analyze("from . import b\n", "pkg.a")
        right = arquitetura.Facts(modules)
        right.analyze("from . import a\n", "pkg.b")
        self.assertIn("pkg.b", left.edges)
        self.assertIn("pkg.a", right.edges)
        self.assertTrue(arquitetura.cyclic_components({"pkg.a": left.edges, "pkg.b": right.edges, "pkg": set()}))
        package = arquitetura.Facts(modules)
        package.analyze("from . import a\n", "pkg")
        self.assertEqual({"pkg.a"}, package.edges)
        self.assertEqual("pkg", {v: k for k, v in arquitetura.module_map(list(modules.values())).items()}["pkg/__init__.py"])

    def test_contrato_imports_precisa_arquivo_coberto(self):
        from unittest.mock import patch
        cfg = {"include": ["src"], "exclude": [], "forbid_imports": {"src/missing.py": ["socket"]}, "max_new_cycles": 0}
        with patch.object(arquitetura, "source_at", return_value="VALUE=1\n"):
            _, issues = arquitetura.analyze_tree(".", "0" * 40, ["src/a.py"], cfg)
            self.assertTrue(any("contrato de imports" in issue for issue in issues))
            cfg["forbid_imports"] = {"other/a.py": ["socket"]}
            _, issues = arquitetura.analyze_tree(".", "0" * 40, ["src/a.py", "other/a.py"], cfg)
            self.assertTrue(issues)

    def test_imports_irmaos_e_ambiguidade_falham_fechado(self):
        modules = {"src.a": "src/a.py", "src.b": "src/b.py"}
        left = arquitetura.Facts(modules)
        left.analyze("import b\n", "src.a")
        right = arquitetura.Facts(modules)
        right.analyze("import a\n", "src.b")
        self.assertEqual({("src.a", "src.b")}, arquitetura.cyclic_components({"src.a": left.edges, "src.b": right.edges}))
        ambiguous = arquitetura.Facts(modules | {"b": "b.py"})
        with self.assertRaises(arquitetura.InvalidConfig):
            ambiguous.analyze("import b\n", "src.a")

    def test_arvore_candidata_bloqueia_import_proibido_e_ciclo_novo(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.name", "CI test"], check=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.email", "ci@example.invalid"], check=True)
            config = {"version": 1, "python": {"include": ["src"], "exclude": [], "forbid_imports": {"src/a.py": ["socket"]}, "max_new_cycles": 0}}
            (repo / "src").mkdir()
            (repo / "manutencao").mkdir()
            (repo / "manutencao/arch-fitness.config.json").write_text(json.dumps(config), encoding="utf-8")
            (repo / "src/a.py").write_text("VALUE = 1\n", encoding="utf-8")
            (repo / "src/b.py").write_text("VALUE = 2\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-qm", "base"], check=True)
            base = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
            (repo / "src/a.py").write_text("import socket\nfrom src import b\n", encoding="utf-8")
            (repo / "src/b.py").write_text("from src import a\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-qm", "candidate"], check=True)
            head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
            active_config = arquitetura.load_config(arquitetura.source_at(str(repo), head, "manutencao/arch-fitness.config.json"))
            facts, issues = arquitetura.analyze_tree(str(repo), head, arquitetura.tree_files(str(repo), head), active_config)
            old, _ = arquitetura.analyze_tree(str(repo), base, arquitetura.tree_files(str(repo), base), active_config)
            self.assertTrue(any("socket" in issue for issue in issues))
            self.assertEqual(1, len(facts["cycles"] - old["cycles"]))


if __name__ == "__main__":
    unittest.main()
