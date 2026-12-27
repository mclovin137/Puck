"""Contrato dos esqueletos Java com frameworks, sem sobreposição da opção legada."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree


AGENTS = Path(__file__).resolve().parents[2]
APLICADOR = AGENTS / "scripts/aplicar-template-projeto.py"


class StacksJavaFrameworksTest(unittest.TestCase):
    def test_aplica_framework_correto_e_reutiliza_scripts_maven(self):
        for stack, artefato, caminho in (
            ("java-spring", "spring-boot-starter-parent", "Aplicacao"),
            ("java-quarkus", "quarkus-bom", "saudacao/rest/SaudacaoREST"),
        ):
            with self.subTest(stack=stack), tempfile.TemporaryDirectory() as pasta:
                alvo = Path(pasta)
                processo = subprocess.run([sys.executable, "-IB", str(APLICADOR), pasta, "--stack", stack,
                                           "--versao", "v1.10.1"], capture_output=True, text=True, timeout=15)
                self.assertEqual(processo.returncode, 0, processo.stderr)
                pom = ElementTree.parse(alvo / "pom.xml")
                self.assertIn(artefato, [n.text for n in pom.findall(".//{*}artifactId")])
                self.assertEqual(pom.findtext(".//{*}maven.compiler.release"), "21")
                if stack == "java-spring":
                    self.assertEqual(pom.findtext("./{*}parent/{*}version"), "4.0.10")
                else:
                    self.assertEqual(pom.findtext(".//{*}quarkus.platform.version"), "3.40.2")
                self.assertTrue((alvo / f"src/main/java/app/{caminho}.java").is_file())
                self.assertTrue((alvo / "src/test/java/app/SaudacaoTest.java").is_file())
                padroes = subprocess.run([sys.executable, "-I", str(alvo / "scripts/ci/verificar-padroes.py"), "--raiz", pasta],
                                         capture_output=True, text=True, timeout=15)
                self.assertEqual(padroes.returncode, 0, padroes.stdout + padroes.stderr)
                self.assertTrue((alvo / "docs/padrao-backend.md").is_file())
                for nome in ("lint.sh", "code-review.sh", "test-review.sh", "security-review.sh"):
                    esperado = AGENTS / "templates/ci/stacks/java" / nome
                    self.assertEqual((alvo / "scripts/ci" / nome).read_bytes(), esperado.read_bytes())

    def test_opcao_java_legada_preserva_esqueleto_generico(self):
        with tempfile.TemporaryDirectory() as pasta:
            alvo = Path(pasta)
            processo = subprocess.run([sys.executable, "-IB", str(APLICADOR), pasta, "--stack", "java",
                                       "--versao", "v1.10.1"], capture_output=True, text=True, timeout=15)
            self.assertEqual(processo.returncode, 0, processo.stderr)
            pom = ElementTree.parse(alvo / "pom.xml")
            self.assertEqual(pom.findtext(".//{*}maven.compiler.release"), "17")
            self.assertNotIn("spring-boot-starter-parent", (alvo / "pom.xml").read_text())
            self.assertNotIn("quarkus-bom", (alvo / "pom.xml").read_text())
            self.assertTrue((alvo / "src/main/java/app/App.java").is_file())
            self.assertFalse((alvo / "src/main/java/app/Aplicacao.java").exists())
