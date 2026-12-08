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
            ("java-quarkus", "quarkus-bom", "Saudacao"),
        ):
            with self.subTest(stack=stack), tempfile.TemporaryDirectory() as pasta:
                alvo = Path(pasta)
                processo = subprocess.run([sys.executable, "-IB", str(APLICADOR), pasta, "--stack", stack,
                                           "--versao", "v1.10.1"], capture_output=True, text=True, timeout=15)
                self.assertEqual(processo.returncode, 0, processo.stderr)
                pom = ElementTree.parse(alvo / "pom.xml")
                self.assertIn(artefato, [n.text for n in pom.findall(".//{*}artifactId")])
                self.assertTrue((alvo / f"src/main/java/app/{caminho}.java").is_file())
                self.assertTrue((alvo / "src/test/java/app/SaudacaoTest.java").is_file())
                for nome in ("lint.sh", "code-review.sh", "test-review.sh", "security-review.sh"):
                    esperado = AGENTS / "templates/ci/stacks/java" / nome
                    self.assertEqual((alvo / "scripts/ci" / nome).read_bytes(), esperado.read_bytes())
