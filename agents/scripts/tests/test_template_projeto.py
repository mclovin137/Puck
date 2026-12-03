import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "agents/scripts/aplicar-template-projeto.py"
METRICAS = ROOT / "agents/templates/ci/metricas/metricas-fluxo.py"


def carregar(caminho, nome):
    spec = importlib.util.spec_from_file_location(nome, caminho)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


aplicador = carregar(SCRIPT, "aplicar_template")
metricas = carregar(METRICAS, "metricas_fluxo")
BASE = ["AGENTS.md", "CLAUDE.md", ".claude/settings.json", ".codex/config.toml", ".agents/skills/README.md",
        ".gitleaks.toml", "scripts/ci/code-review.sh", "scripts/ci/security-review.sh", "scripts/ci/test-review.sh",
        "scripts/ci/architecture-review.sh", "docs/rules.md", "docs/lib.md", "docs/verificacao.md", "docs/roadmap.md", "CHANGELOG.md",
        ".github/workflows/ci.yml", ".github/workflows/ci-rapida.yml", ".github/workflows/metricas-fluxo.yml",
        "scripts/ci/metricas-fluxo.py", "scripts/ci/metricas-qualidade.py", "scripts/ci/requisitos-metricas.txt",
        "scripts/ci/verificar-gate.py", "scripts/ci/sintaxe.sh", ".github/dependabot.yml",
        ".github/workflows/auditoria-dependencias.yml", "scripts/atualizar-dependencias.py"]


class AplicarTemplateTests(unittest.TestCase):
    def aplicar(self, destino, *extra):
        return subprocess.run(["python3", str(SCRIPT), str(destino), "--templates", str(ROOT / "agents/templates"), "--versao", "v0.0.1", *extra],
                              capture_output=True, text=True, check=True).stdout

    def test_cria_arquivos_base_para_claude_e_codex(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.aplicar(tmp)
            for rel in BASE:
                self.assertTrue((Path(tmp) / rel).is_file(), rel)
            self.assertEqual((Path(tmp) / "CLAUDE.md").read_text().strip(), "@AGENTS.md")
            deny = json.loads((Path(tmp) / ".claude/settings.json").read_text())["permissions"]["deny"]
            self.assertIn("Read(./.env)", deny)
            self.assertFalse((Path(tmp) / ".github/workflows/pentest.yml").exists())
            self.assertFalse((Path(tmp) / "README.md").exists())  # README do template não vai para o projeto
            self.assertTrue(os.access(Path(tmp) / "scripts/ci/code-review.sh", os.X_OK))

    def test_nunca_sobrescreve_e_e_idempotente(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "AGENTS.md").write_text("regra local\n")
            (Path(tmp) / ".gitignore").write_text("node_modules/\n.env")
            saida = self.aplicar(tmp)
            self.assertIn("= AGENTS.md", saida)
            self.assertEqual((Path(tmp) / "AGENTS.md").read_text(), "regra local\n")
            gitignore = (Path(tmp) / ".gitignore").read_text()
            self.assertTrue(gitignore.startswith("node_modules/\n.env\n"))
            self.assertEqual(gitignore.count(".env\n"), 1)
            depois = gitignore
            self.assertIn("Criados: 0", self.aplicar(tmp))
            self.assertEqual((Path(tmp) / ".gitignore").read_text(), depois)

    def test_dry_run_nao_escreve(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIn("(dry-run)", self.aplicar(tmp, "--dry-run"))
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_design_opcional_sem_capturas(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.aplicar(tmp)
            self.assertFalse((Path(tmp) / "design").exists())
            self.aplicar(tmp, "--com-design")
            for rel in ("design/tokens.css", "design/componentes.css", "design/animacoes.css", "design/PADRAO-VISUAL.md"):
                self.assertTrue((Path(tmp) / rel).is_file(), rel)
            self.assertFalse((Path(tmp) / "design/exemplo/capturas").exists())
            self.assertIn(".contexto/", (Path(tmp) / ".gitignore").read_text())

    def test_pentest_opcional(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.aplicar(tmp, "--com-pentest")
            for rel in (".github/workflows/pentest.yml", "scripts/pentest/validar-escopo.py",
                        "scripts/pentest/zap-plan.py", "security/pentest/escopo.json"):
                self.assertTrue((Path(tmp) / rel).is_file(), rel)

    def test_cd_opcional_e_stubs_falham_ate_adaptar(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.aplicar(tmp)
            self.assertFalse((Path(tmp) / ".github/workflows/cd-production.yml").exists())
        with tempfile.TemporaryDirectory() as tmp:
            self.aplicar(tmp, "--com-cd")
            for rel in (".github/workflows/cd-production.yml", ".github/workflows/rollback.yml", "scripts/cd/publicar.sh"):
                self.assertTrue((Path(tmp) / rel).is_file(), rel)
            for s in ("construir", "publicar", "migrar", "smoke", "rollback"):
                r = subprocess.run(["bash", str(Path(tmp) / f"scripts/cd/{s}.sh")], capture_output=True)
                self.assertEqual(r.returncode, 1, s)
            cd = (Path(tmp) / ".github/workflows/cd-production.yml").read_text()
            self.assertRegex(cd, r"(?m)^on:\n  push:\n    tags:")
            self.assertNotIn("workflow_dispatch", cd)
            self.assertNotRegex((Path(tmp) / ".github/workflows/rollback.yml").read_text(), r"run:.*\$\{\{ *inputs")

    def test_detectivo_opcional(self):
        detectivo = ("scripts/ci/verificar-merges-pr.py", ".github/workflows/historico-merges.yml")
        with tempfile.TemporaryDirectory() as tmp:
            self.aplicar(tmp)
            for rel in detectivo:
                self.assertFalse((Path(tmp) / rel).exists(), rel)
        with tempfile.TemporaryDirectory() as tmp:
            saida = self.aplicar(tmp, "--com-detectivo")
            for rel in detectivo:
                self.assertTrue((Path(tmp) / rel).is_file(), rel)
            self.assertIn(".github/merges-base.json", saida)
            self.assertFalse((Path(tmp) / ".github/merges-base.json").exists())
            self.assertEqual((Path(tmp) / "scripts/ci/verificar-merges-pr.py").read_bytes(),
                             (ROOT / "agents/templates/ci/detectivo/verificar-merges-pr.py").read_bytes())
            wf = (Path(tmp) / ".github/workflows/historico-merges.yml").read_text()
            self.assertIn("persist-credentials: false", wf)
            self.assertIn("python3 scripts/ci/verificar-merges-pr.py", wf)
            self.assertNotRegex(wf, r":\s*write\b")
            for uso in re.findall(r"uses:\s*(\S+)", wf):
                self.assertRegex(uso, r"@[0-9a-f]{40}$", uso)
        self.assertIn((ROOT / "agents/templates/ci/detectivo/historico-merges.yml",
                       ".github/workflows/historico-merges.yml"),
                      aplicador.mapa(ROOT / "agents/templates", False, com_detectivo=True))

    def test_stubs_de_ci_falham_ate_serem_adaptados(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.aplicar(tmp)
            r = subprocess.run(["bash", str(Path(tmp) / "scripts/ci/security-review.sh")], capture_output=True)
            self.assertEqual(r.returncode, 1)


class LinkSimbolicoNoDestinoTests(unittest.TestCase):
    """v1.9.0 bloco 2c, D4 (#101): componente link entre o destino e o alvo recusa a execução inteira."""

    def executar(self, destino):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), str(destino), "--templates", str(ROOT / "agents/templates"),
                               "--versao", "v0.0.1"], capture_output=True, text=True)

    def test_pasta_intermediaria_link_para_fora_e_recusada_sem_escrever(self):
        with tempfile.TemporaryDirectory() as tmp:
            destino, fora = Path(tmp) / "projeto", Path(tmp) / "fora"
            destino.mkdir()
            fora.mkdir()
            (destino / "docs").symlink_to(fora, target_is_directory=True)
            r = self.executar(destino)
            self.assertNotEqual(r.returncode, 0, r.stdout)
            self.assertIn("link simbólico", r.stderr)
            self.assertEqual(list(fora.iterdir()), [])
            self.assertEqual(sorted(p.name for p in destino.iterdir()), ["docs"])  # nem .puck/versao

    def test_q1_link_em_segundo_nivel_e_recusado_sem_escrever(self):
        # `.github` real com `workflows` link: o template grava em .github/workflows/*.yml.
        with tempfile.TemporaryDirectory() as tmp:
            destino, fora = Path(tmp) / "projeto", Path(tmp) / "fora"
            destino.mkdir()
            fora.mkdir()
            (destino / ".github").mkdir()
            (destino / ".github/workflows").symlink_to(fora, target_is_directory=True)
            r = self.executar(destino)
            self.assertNotEqual(r.returncode, 0, r.stdout)
            self.assertIn("link simbólico", r.stderr)
            self.assertIn(".github/workflows", r.stderr)
            self.assertEqual(list(fora.iterdir()), [])
            self.assertEqual(sorted(p.name for p in destino.iterdir()), [".github"])
            self.assertEqual([p.name for p in (destino / ".github").iterdir()], ["workflows"])

    def test_gitignore_link_e_recusado_sem_escrever_no_alvo(self):
        with tempfile.TemporaryDirectory() as tmp:
            destino, fora = Path(tmp) / "projeto", Path(tmp) / "fora"
            destino.mkdir()
            fora.mkdir()
            alvo = fora / "alvo.txt"
            alvo.write_text("original\n")
            (destino / ".gitignore").symlink_to(alvo)
            r = self.executar(destino)
            self.assertNotEqual(r.returncode, 0, r.stdout)
            self.assertIn("link simbólico", r.stderr)
            self.assertEqual(alvo.read_text(), "original\n")
            self.assertEqual(sorted(p.name for p in destino.iterdir()), [".gitignore"])

    def test_l5_gitignore_nao_regular_recusado_antes_de_copiar(self):
        for tipo in ("diretorio", "fifo"):
            with self.subTest(tipo=tipo), tempfile.TemporaryDirectory() as tmp:
                destino = Path(tmp) / "projeto"
                destino.mkdir()
                if tipo == "diretorio":
                    (destino / ".gitignore").mkdir()
                else:
                    os.mkfifo(destino / ".gitignore")
                try:
                    r = subprocess.run([sys.executable, "-I", str(SCRIPT), str(destino), "--templates",
                                        str(ROOT / "agents/templates"), "--versao", "v0.0.1"],
                                       capture_output=True, text=True, timeout=30)
                except subprocess.TimeoutExpired:
                    self.fail("instalador travou com .gitignore FIFO")
                self.assertNotEqual(r.returncode, 0, r.stdout)
                self.assertIn("regular", r.stderr)
                self.assertNotIn("Traceback", r.stderr)
                self.assertEqual(sorted(p.name for p in destino.iterdir()), [".gitignore"])

    def test_l5_copia_nao_segue_link_criado_no_alvo(self):
        # O_CREAT|O_EXCL|O_NOFOLLOW: alvo que vire link entre a checagem e a cópia não é seguido.
        aplicador_mod = carregar(SCRIPT, "aplicar_template_l5")
        with tempfile.TemporaryDirectory() as tmp:
            origem, fora = Path(tmp) / "origem.txt", Path(tmp) / "fora.txt"
            origem.write_text("novo\n")
            fora.write_text("intacto\n")
            alvo = Path(tmp) / "alvo.txt"
            alvo.symlink_to(fora)
            with self.assertRaises(OSError):
                aplicador_mod._copiar(origem, alvo)
            self.assertEqual(fora.read_text(), "intacto\n")


class GatilhosDeCiTests(unittest.TestCase):
    def test_ci_completa_so_no_pr_de_versao_e_rapida_em_dev(self):
        import re
        for base in (ROOT / ".github/workflows", ROOT / "agents/templates/ci"):
            completa = (base / "ci.yml").read_text()
            self.assertRegex(completa, r"(?m)^  pull_request:\n    branches: \[main\]$", base)
            rapida = (base / "ci-rapida.yml").read_text()
            self.assertRegex(rapida, r"(?m)^  pull_request:\n    branches: \[dev\]$", base)
            self.assertIn("gitleaks", rapida)
            self.assertRegex(rapida, r"(?m)^permissions:\n  contents: read$")
        # v1.9.0 bloco 2b: o job gate novo em ci-rapida.yml do template nao afeta estas asserções (gitleaks
        # continua em testes-e-segredos, permissions e gatilhos intactos). .github/workflows/ do Puck nao muda.


class MetricasFluxoTests(unittest.TestCase):
    PR = {"number": 1, "createdAt": "2026-11-01T10:00:00Z", "mergedAt": "2026-11-02T10:00:00Z",
          "headRefName": "feat/x", "additions": 10, "deletions": 2, "labels": [{"name": "nivel:normal"}],
          "commits": [{"committedDate": "2026-11-01T09:00:00Z"}, {"committedDate": "2026-11-01T12:00:00Z"},
                      {"committedDate": "2026-11-01T15:00:00Z"}],
          "reviews": [{"submittedAt": "2026-11-01T13:00:00Z"}],
          "files": [{"path": "src/app.py"}, {"path": "tests/test_app.py"}, {"path": "README.md"}, {"path": "docs/x.md"}]}

    def test_metricas_por_pr(self):
        runs = [{"event": "pull_request", "conclusion": "failure"}, {"event": "pull_request", "conclusion": "success"},
                {"event": "schedule", "conclusion": "failure"}]
        m = metricas.por_pr(self.PR, runs)
        self.assertEqual(m["horas_ate_merge"], 24.0)
        self.assertEqual(m["commits_apos_abertura"], 2)
        self.assertEqual(m["retrabalho_commits"], 1)
        self.assertEqual((m["ci_execucoes"], m["ci_falhas"]), (2, 1))
        self.assertEqual(m["arquivos_por_categoria"], {"codigo": 1, "teste": 1, "documentacao": 2, "configuracao": 0})
        self.assertEqual(m["nivel"], "normal")

    def test_agregado_com_alertas_e_sem_amostras(self):
        r = metricas.agregar([metricas.por_pr(self.PR, [])])
        self.assertEqual(r["participacao_documentacao"], 0.5)
        self.assertTrue(any("participacao_documentacao" in a for a in r["alertas"]))
        self.assertEqual(metricas.agregar([])["amostras"], 0)

    def test_cli_com_entrada(self):
        with tempfile.TemporaryDirectory() as tmp:
            entrada = Path(tmp) / "e.json"
            entrada.write_text(json.dumps({"prs": [self.PR], "runs": {"feat/x": []}}))
            resumo = Path(tmp) / "resumo.md"
            subprocess.run(["python3", str(METRICAS), "--entrada", str(entrada), "--saida", str(Path(tmp) / "m.json"),
                            "--resumo", str(resumo)], check=True, capture_output=True)
            self.assertIn("Métricas do fluxo", resumo.read_text())
            self.assertEqual(json.loads((Path(tmp) / "m.json").read_text())["resumo"]["amostras"], 1)


if __name__ == "__main__":
    unittest.main()
