import importlib.util
import json
import os
import re
import shutil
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
        ".gitleaks.toml", "scripts/ci/code-review.sh", "scripts/ci/lint.sh", "scripts/ci/security-review.sh", "scripts/ci/test-review.sh",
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

    def test_entrega_lock_do_auditor_com_o_workflow(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.aplicar(tmp)
            lock = Path(tmp) / "scripts/ci/requirements-pip-audit.txt"
            self.assertTrue(lock.is_file(), lock)
            origem = ROOT / "agents/templates/ci/dependencias" / lock.name
            self.assertEqual(lock.read_bytes(), origem.read_bytes())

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
                        "scripts/pentest/zap-plan.py", "security/pentest/escopo.json", "scripts/pentest/gate.py",
                        "scripts/pentest/comum.sh", "security/pentest/triagem.json", "security/pentest/ambiente.env"):
                self.assertTrue((Path(tmp) / rel).is_file(), rel)
            for nome in ("ambiente-up.sh", "ambiente-down.sh", "seed.sh", "ui-security.sh", "gate.sh"):
                self.assertTrue(os.access(Path(tmp) / "scripts/pentest" / nome, os.X_OK), nome)

    def test_workflow_do_pentest_so_usa_script_que_o_kit_entrega(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.aplicar(tmp, "--com-pentest")
            texto = (Path(tmp) / ".github/workflows/pentest.yml").read_text()
            citados = set(re.findall(r"scripts/pentest/([\w-]+\.(?:sh|py))", texto))
            citados |= set(re.findall(r"[\w-]+\.(?:sh|py)", " ".join(re.findall(r"for s in ([^;]+);", texto))))
            self.assertIn("gate.sh", citados)
            for nome in citados:
                self.assertTrue((Path(tmp) / "scripts/pentest" / nome).is_file(), nome)

    def test_kit_de_pentest_falha_ate_adaptar(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.aplicar(tmp, "--com-pentest")
            env = {"PATH": os.environ["PATH"], "PENTEST_STATE_DIR": str(Path(tmp) / "estado")}
            for nome in ("ambiente-up.sh", "seed.sh", "ui-security.sh"):
                r = subprocess.run([str(Path(tmp) / "scripts/pentest" / nome)], capture_output=True, text=True, env=env)
                self.assertNotEqual(r.returncode, 0, nome)
                self.assertIn("pentest:", r.stderr, nome)
            r = subprocess.run([sys.executable, "-I", str(Path(tmp) / "scripts/pentest/seed.py")], capture_output=True)
            self.assertNotEqual(r.returncode, 0)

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

    def test_sandbox_opcional(self):
        sandbox = {".devcontainer/devcontainer.json": "devcontainer.json",
                   ".devcontainer/Dockerfile": "Dockerfile",
                   ".devcontainer/iniciar-firewall.sh": "iniciar-firewall.sh",
                   ".devcontainer/conferir-canais-host.sh": "conferir-canais-host.sh",
                   ".devcontainer/dominios-permitidos.txt": "dominios-permitidos.txt",
                   ".devcontainer/README.md": "README.md",
                   "scripts/ci/verificar-sandbox.py": "verificar-sandbox.py"}
        with tempfile.TemporaryDirectory() as tmp:
            self.aplicar(tmp)
            for rel in sandbox:
                self.assertFalse((Path(tmp) / rel).exists(), rel)
            self.assertFalse((Path(tmp) / ".devcontainer").exists())
        with tempfile.TemporaryDirectory() as tmp:
            self.aplicar(tmp, "--com-sandbox")
            for rel, origem in sandbox.items():
                self.assertTrue((Path(tmp) / rel).is_file(), rel)
                self.assertEqual((Path(tmp) / rel).read_bytes(),
                                 (ROOT / "agents/templates/sandbox" / origem).read_bytes(), rel)
            r = subprocess.run([sys.executable, "-I", "-B", str(Path(tmp) / "scripts/ci/verificar-sandbox.py"),
                                str(Path(tmp) / ".devcontainer")], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn((ROOT / "agents/templates/sandbox/devcontainer.json", ".devcontainer/devcontainer.json"),
                      aplicador.mapa(ROOT / "agents/templates", False, com_sandbox=True))
        com = {d for _, d in aplicador.mapa(ROOT / "agents/templates", False, com_sandbox=True)}
        sem = {d for _, d in aplicador.mapa(ROOT / "agents/templates", False)}
        self.assertEqual(com - sem, set(sandbox))
        self.assertEqual(len(sandbox), 7)
        self.assertFalse(any(destino.startswith(".devcontainer/") or destino.endswith("verificar-sandbox.py")
                             for _, destino in aplicador.mapa(ROOT / "agents/templates", False)))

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


TEMPLATES = ROOT / "agents/templates"
STACKS = TEMPLATES / "ci/stacks"
SCRIPTS_STACK = ("code-review.sh", "test-review.sh", "security-review.sh")
ESQUELETOS = {
    "python": ("pyproject.toml", "requirements-dev.txt", "requirements-lint.in", "requirements-lint.txt",
               "src/app/__init__.py", "tests/test_app.py"),
    "node": ("package.json", "package-lock.json", ".nvmrc", "eslint.config.js", "src/index.js", "test/index.test.js"),
    "java": ("pom.xml", "src/main/java/app/App.java", "src/test/java/app/AppTest.java"),
}


class StackNoAplicadorTests(unittest.TestCase):
    """v1.9.0 fatia B1 (esqueleto-stack-v1-9): --stack troca os scripts de review e copia o esqueleto."""

    def executar(self, destino, *extra):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), str(destino), "--templates", str(TEMPLATES),
                               "--versao", "v0.0.1", *extra], capture_output=True, text=True, timeout=60)

    def test_stack_invalida_sai_2_sem_escrever(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = self.executar(tmp, "--stack", "ruby")
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertIn("invalid choice", r.stderr)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_sem_stack_mapa_identico_ao_atual(self):
        atual = aplicador.mapa(TEMPLATES, False)
        self.assertEqual(aplicador.mapa(TEMPLATES, False, stack=None), atual)
        origens = dict((d, o) for o, d in atual)
        for nome in SCRIPTS_STACK:
            self.assertEqual(origens[f"scripts/ci/{nome}"], TEMPLATES / "projeto/scripts/ci" / nome)
        self.assertEqual(origens.get("scripts/ci/lint.sh"), TEMPLATES / "projeto/scripts/ci/lint.sh",
                         "consumidor sem --stack precisa receber um stub de lint")
        for arquivos in ESQUELETOS.values():
            for rel in arquivos:
                self.assertNotIn(rel, origens)

    def test_mapa_por_stack_sem_duplicata_com_scripts_e_esqueleto(self):
        for stack, arquivos in ESQUELETOS.items():
            with self.subTest(stack=stack):
                itens = aplicador.mapa(TEMPLATES, False, stack=stack)
                destinos = [d for _, d in itens]
                self.assertEqual(len(destinos), len(set(destinos)), "destino duplicado no mapa")
                origens = dict((d, o) for o, d in itens)
                for nome in SCRIPTS_STACK:
                    self.assertEqual(origens[f"scripts/ci/{nome}"], STACKS / stack / nome)
                self.assertEqual(origens.get("scripts/ci/lint.sh"), STACKS / stack / "lint.sh",
                                 f"{stack}: aplicador sem lint da stack")
                self.assertEqual(origens["scripts/ci/architecture-review.sh"],
                                 TEMPLATES / "projeto/scripts/ci/architecture-review.sh")
                esqueleto = STACKS / stack / "esqueleto"
                no_template = {f.relative_to(esqueleto).as_posix() for f in esqueleto.rglob("*") if f.is_file()}
                self.assertEqual(no_template, set(arquivos))
                for rel in arquivos:
                    self.assertEqual(origens[rel], esqueleto / rel)
                # o restante do mapa não muda com --stack
                base = {d for _, d in aplicador.mapa(TEMPLATES, False)}
                self.assertEqual(set(destinos) - set(arquivos), base)

    def test_aplica_scripts_da_stack_e_esqueleto(self):
        for stack, arquivos in ESQUELETOS.items():
            with self.subTest(stack=stack), tempfile.TemporaryDirectory() as tmp:
                r = self.executar(tmp, "--stack", stack)
                self.assertEqual(r.returncode, 0, r.stderr)
                for nome in SCRIPTS_STACK:
                    alvo = Path(tmp) / "scripts/ci" / nome
                    self.assertEqual(alvo.read_bytes(), (STACKS / stack / nome).read_bytes(), nome)
                    self.assertTrue(os.access(alvo, os.X_OK), nome)
                lint = Path(tmp) / "scripts/ci/lint.sh"
                self.assertTrue(lint.is_file(), f"{stack}: aplicador não instalou lint.sh")
                self.assertTrue(os.access(lint, os.X_OK), f"{stack}: lint.sh não é executável")
                self.assertEqual(lint.read_bytes(), (STACKS / stack / "lint.sh").read_bytes())
                self.assertNotIn("ainda não foi adaptado", lint.read_text(encoding="utf-8"))
                self.assertEqual((Path(tmp) / "scripts/ci/architecture-review.sh").read_bytes(),
                                 (TEMPLATES / "projeto/scripts/ci/architecture-review.sh").read_bytes())
                for rel in arquivos:
                    self.assertEqual((Path(tmp) / rel).read_bytes(),
                                     (STACKS / stack / "esqueleto" / rel).read_bytes(), rel)
                    self.assertIn(f"+ {rel}", r.stdout)

    def test_aplicar_aceita_stack_por_importacao(self):
        with tempfile.TemporaryDirectory() as tmp:
            rel = aplicador.aplicar(Path(tmp), TEMPLATES, False, True, stack="node")
            self.assertIn("package.json", rel["criados"])
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_dry_run_lista_esqueleto_e_scripts_sem_escrever(self):
        for stack, arquivos in ESQUELETOS.items():
            with self.subTest(stack=stack), tempfile.TemporaryDirectory() as tmp:
                r = self.executar(tmp, "--stack", stack, "--dry-run")
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn("(dry-run)", r.stdout)
                for rel in (*arquivos, *(f"scripts/ci/{n}" for n in SCRIPTS_STACK), "scripts/ci/lint.sh"):
                    self.assertIn(f"+ {rel}", r.stdout)
                self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_arquivo_existente_do_esqueleto_e_mantido(self):
        for stack, arquivos in ESQUELETOS.items():
            with self.subTest(stack=stack), tempfile.TemporaryDirectory() as tmp:
                local = Path(tmp) / arquivos[0]
                local.write_text("conteudo local\n")
                r = self.executar(tmp, "--stack", stack)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(local.read_text(), "conteudo local\n")
                self.assertIn(f"= {arquivos[0]}", r.stdout)

    def test_sem_stack_instala_stub_de_lint_executavel_e_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = self.executar(tmp)
            self.assertEqual(r.returncode, 0, r.stderr)
            lint = Path(tmp) / "scripts/ci/lint.sh"
            self.assertTrue(lint.is_file(), "o consumidor sem --stack precisa receber o stub explícito")
            self.assertTrue(os.access(lint, os.X_OK), "lint.sh deve ser executável")
            falha = subprocess.run([str(lint)], cwd=tmp, capture_output=True, text=True, timeout=10)
            self.assertNotEqual(falha.returncode, 0, falha.stdout + falha.stderr)

    def test_aplicador_preserva_lint_existente(self):
        for stack in ESQUELETOS:
            with self.subTest(stack=stack), tempfile.TemporaryDirectory() as tmp:
                lint = Path(tmp) / "scripts/ci/lint.sh"
                lint.parent.mkdir(parents=True)
                conteudo = "#!/usr/bin/env bash\necho lint local\n"
                lint.write_text(conteudo, encoding="utf-8")
                lint.chmod(0o755)
                r = self.executar(tmp, "--stack", stack)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(lint.read_text(encoding="utf-8"), conteudo)

    def test_link_em_pasta_do_esqueleto_recusa_antes_de_escrever(self):
        for stack in ESQUELETOS:
            with self.subTest(stack=stack), tempfile.TemporaryDirectory() as tmp:
                destino, fora = Path(tmp) / "projeto", Path(tmp) / "fora"
                destino.mkdir()
                fora.mkdir()
                (destino / "src").symlink_to(fora, target_is_directory=True)
                r = self.executar(destino, "--stack", stack)
                self.assertNotEqual(r.returncode, 0, r.stdout)
                self.assertIn("link simbólico", r.stderr)
                self.assertNotIn("invalid choice", r.stderr)
                self.assertNotIn("unrecognized", r.stderr)
                self.assertEqual(list(fora.iterdir()), [])
                self.assertEqual(sorted(p.name for p in destino.iterdir()), ["src"])


class LintRapidoTemplateTests(unittest.TestCase):
    """v1.11.0 T7: lint obrigatório no PR rápido, com CI completa preservada."""

    def test_ci_rapida_exige_lint_antes_dos_testes(self):
        texto = (TEMPLATES / "ci/ci-rapida.yml").read_text(encoding="utf-8")
        self.assertIsNotNone(re.search(r"(?m)^      - name: Lint$", texto),
                             "passo Lint ausente na CI rápida")
        m = re.search(r"(?ms)^      - name: Lint\n(.*?)(?=^      - name: |\Z)", texto)
        self.assertIsNotNone(m, "passo Lint ausente na CI rápida")
        passo = m.group(1)
        self.assertIn("test -x scripts/ci/lint.sh", passo)
        self.assertIn("scripts/ci/lint.sh", passo)
        self.assertLess(texto.index("scripts/ci/lint.sh"), texto.index("scripts/ci/test-review.sh"))

    def test_ci_completa_preserva_code_review_e_security_review(self):
        completa = (TEMPLATES / "ci/ci.yml").read_text(encoding="utf-8")
        rapida = (TEMPLATES / "ci/ci-rapida.yml").read_text(encoding="utf-8")
        self.assertRegex(completa, r"(?ms)^  code-review:.*?scripts/ci/code-review\.sh")
        self.assertRegex(completa, r"(?ms)^  security-review:.*?scripts/ci/security-review\.sh")
        self.assertNotIn("scripts/ci/security-review.sh", rapida)
        self.assertTrue((TEMPLATES / "ci/dependencias/auditoria-dependencias.yml").is_file())

class ContratoEsqueletoTests(unittest.TestCase):
    def esq(self, stack, rel):
        return (STACKS / stack / "esqueleto" / rel).read_text(encoding="utf-8")

    def test_python_requirements_fixados_com_hash(self):
        texto = self.esq("python", "requirements-dev.txt")
        self.assertNotRegex(texto, r"(/home/|/mnt/|/Users/|[A-Za-z]:\\)", "caminho local no arquivo")
        logicas = re.sub(r"\\\n", " ", texto).splitlines()
        pacotes = [l.strip() for l in logicas if l.strip() and not l.strip().startswith(("#", "-"))]
        self.assertTrue(pacotes)
        nomes = set()
        for linha in pacotes:
            self.assertRegex(linha, r"^[A-Za-z0-9][A-Za-z0-9._-]*(\[[^\]]+\])?==[^\s;#]+", linha)
            self.assertIn("--hash=sha256:", linha, linha)
            nomes.add(re.split(r"[\[=]", linha, maxsplit=1)[0].lower().replace("_", "-"))
        self.assertTrue({"pytest", "pytest-cov"} <= nomes, nomes)

    def test_python_pyproject(self):
        import tomllib
        dados = tomllib.loads(self.esq("python", "pyproject.toml"))
        self.assertEqual(dados["project"]["name"], "app")
        self.assertEqual(dados["project"]["requires-python"], ">=3.10")
        self.assertIn("pytest", dados["tool"])
        self.assertEqual(dados["tool"]["coverage"]["run"]["source"], ["src"])

    def test_node_package_fixa_lint_sem_scripts_de_ciclo_de_vida(self):
        pkg = json.loads(self.esq("node", "package.json"))
        for chave in ("dependencies", "optionalDependencies", "peerDependencies", "bundleDependencies"):
            self.assertNotIn(chave, pkg)
        self.assertEqual(pkg["devDependencies"], {"@eslint/js": "10.0.1", "eslint": "10.16.0"})
        scripts = pkg.get("scripts", {})
        for ciclo in ("preinstall", "install", "postinstall", "prepare", "prepublish", "preprepare", "postprepare"):
            self.assertNotIn(ciclo, scripts)
        self.assertEqual(
            scripts["test"],
            "node --test --experimental-test-coverage --test-coverage-lines=70 "
            "--test-reporter=spec --test-reporter-destination=stdout "
            "--test-reporter=lcov --test-reporter-destination=coverage.lcov",
        )
        self.assertIs(pkg["private"], True)
        self.assertEqual(pkg["engines"]["node"], "24.x")
        self.assertEqual(self.esq("node", ".nvmrc").strip(), "24")

    def test_node_lock_fecha_dependencias_diretas_e_transitivas(self):
        lock = json.loads(self.esq("node", "package-lock.json"))
        self.assertEqual(lock["lockfileVersion"], 3)
        self.assertIn("node_modules/eslint", lock["packages"])
        self.assertIn("node_modules/@eslint/js", lock["packages"])
        raiz = lock["packages"][""]
        self.assertEqual(raiz["devDependencies"], {"@eslint/js": "10.0.1", "eslint": "10.16.0"})
        for caminho, pacote in lock["packages"].items():
            if caminho:
                self.assertRegex(pacote["integrity"], r"^sha512-")
                self.assertTrue(pacote["resolved"].startswith("https://registry.npmjs.org/"), caminho)

    def test_java_pom_jacoco_check_e_versoes_literais(self):
        pom = self.esq("java", "pom.xml")
        self.assertRegex(pom, r"<groupId>app</groupId>")
        self.assertRegex(pom, r"<maven\.compiler\.release>17</maven\.compiler\.release>")
        self.assertIn("junit-jupiter", pom)
        self.assertIn("maven-surefire-plugin", pom)
        self.assertIn("jacoco-maven-plugin", pom)
        for goal in ("prepare-agent", "report", "check"):
            self.assertRegex(pom, rf"<goal>{goal}</goal>", goal)
        self.assertRegex(pom, r"<phase>verify</phase>")
        self.assertRegex(pom, r"<counter>LINE</counter>")
        self.assertRegex(pom, r"<value>COVEREDRATIO</value>")
        self.assertRegex(pom, r"<minimum>0\.70</minimum>")
        versoes = re.findall(r"<version>([^<]*)</version>", pom)
        self.assertTrue(versoes)
        for v in versoes:
            self.assertRegex(v, r"^[0-9]+(\.[0-9]+)*([.-][A-Za-z0-9]+)*$", v)
            self.assertNotIn(v.upper(), ("LATEST", "RELEASE"))


def _versao_node():
    node = shutil.which("node")
    if not node:
        return (0, 0)
    try:
        saida = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return (0, 0)
    m = re.match(r"v(\d+)\.(\d+)", saida.strip())
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def _node_indisponivel():
    """Motivo pelo qual o teste do esqueleto node não roda aqui, ou None."""
    if not (shutil.which("node") and shutil.which("npm")):
        return "node e npm ausentes"
    if _versao_node() < (22, 8):
        return "node < 22.8"
    return None


def exigir_ou_pular(caso, motivo, env=None):
    """Na CI (CI=true) ferramenta ausente é falha, não pulo silencioso (PJ r2 da B1)."""
    if motivo is None:
        return
    if (os.environ if env is None else env).get("CI") == "true":
        caso.fail(f"CI=true e {motivo}")
    caso.skipTest(motivo)


class ExigirOuPularTests(unittest.TestCase):
    def test_ci_true_falha(self):
        with self.assertRaises(self.failureException):
            exigir_ou_pular(self, "node < 22.8", {"CI": "true"})

    def test_fora_da_ci_pula(self):
        with self.assertRaises(unittest.SkipTest):
            exigir_ou_pular(self, "node < 22.8", {})

    def test_sem_motivo_segue(self):
        self.assertIsNone(exigir_ou_pular(self, None, {"CI": "true"}))


class WorkflowsDoPuckTests(unittest.TestCase):
    """O próprio Puck roda o esqueleto node na CI: precisa de Node >= 22.8 fixado antes da suíte."""

    def test_setup_node_antes_da_suite(self):
        sha_template = re.search(r"actions/setup-node@([0-9a-f]{40})",
                                 (TEMPLATES / "ci/ci-rapida.yml").read_text(encoding="utf-8")).group(1)
        for nome in ("ci-rapida.yml", "ci.yml"):
            with self.subTest(workflow=nome):
                texto = (ROOT / ".github/workflows" / nome).read_text(encoding="utf-8")
                m = re.search(r"uses:\s*actions/setup-node@([0-9a-f]{40}) # v[0-9]", texto)
                self.assertIsNotNone(m, f"{nome}: sem setup-node fixado por SHA")
                self.assertEqual(m.group(1), sha_template, f"{nome}: SHA diferente do template")
                fim = texto.find("\n      - ", m.end())
                passo = texto[m.start():fim if fim != -1 else len(texto)]
                self.assertRegex(passo, r"(?m)^\s+node-version:\s*['\"]?24['\"]?\s*$")
                self.assertRegex(passo, r"(?m)^\s+package-manager-cache: false$")
                self.assertLess(m.start(), texto.index("unittest discover -s agents/scripts/tests"))


class ContratoCiDaStackTests(unittest.TestCase):
    SETUP_NODE = re.compile(r"uses:\s*actions/setup-node@([0-9a-f]+)")

    def job(self, workflow, nome):
        texto = (TEMPLATES / "ci" / workflow).read_text(encoding="utf-8")
        m = re.search(rf"(?ms)^  {re.escape(nome)}:\n(.*?)(?=^  [A-Za-z0-9_-]+:\n|\Z)", texto)
        self.assertIsNotNone(m, f"job {nome} ausente em {workflow}")
        return m.group(1)

    def conferir_setup_node(self, corpo, onde):
        m = self.SETUP_NODE.search(corpo)
        self.assertIsNotNone(m, f"{onde}: sem actions/setup-node")
        self.assertRegex(m.group(1), r"^[0-9a-f]{40}$", onde)
        inicio = corpo.rfind("\n      - ", 0, m.start())
        fim = corpo.find("\n      - ", m.end())
        passo = corpo[inicio:fim if fim != -1 else len(corpo)]
        self.assertIn("if: hashFiles('.nvmrc') != ''", passo, onde)
        self.assertIn("node-version-file: .nvmrc", passo, onde)
        self.assertNotRegex(passo, r"(?m)^\s+cache:", onde)
        self.assertRegex(passo, r"(?m)^\s+package-manager-cache: false$", onde)
        self.assertRegex(passo, r"setup-node@[0-9a-f]{40} # v[0-9]", onde)
        self.assertLess(m.start(), corpo.index("scripts/ci/test-review.sh"), f"{onde}: setup-node depois dos testes")
        checkout = re.search(r"uses:\s*actions/checkout@", corpo)
        self.assertIsNotNone(checkout, f"{onde}: sem checkout")
        self.assertLess(checkout.start(), m.start(), f"{onde}: setup-node antes do checkout (.nvmrc ainda ausente)")

    def test_setup_node_na_ci_rapida(self):
        texto = (TEMPLATES / "ci/ci-rapida.yml").read_text(encoding="utf-8")
        jobs = re.split(r"(?m)^  (?=[A-Za-z0-9_-]+:\n)", texto)
        corpo = next(j for j in jobs if "scripts/ci/test-review.sh" in j)
        self.conferir_setup_node(corpo, "ci-rapida.yml")

    def test_setup_node_no_job_test_review_da_ci(self):
        self.conferir_setup_node(self.job("ci.yml", "test-review"), "ci.yml/test-review")

    def test_gitignore_append_com_artefatos_de_build_e_cobertura(self):
        linhas = (TEMPLATES / "projeto/gitignore.append").read_text(encoding="utf-8").splitlines()
        for entrada in ("coverage.xml", ".coverage", "coverage/", "target/", "node_modules/", ".venv/"):
            self.assertIn(entrada, linhas)

    def test_python_test_review_instala_com_hash_e_sem_divida(self):
        texto = (STACKS / "python/test-review.sh").read_text(encoding="utf-8")
        self.assertNotIn("DÍVIDA", texto)
        self.assertIn("--require-hashes --only-binary :all:", texto)
        self.assertIn("requirements-dev.txt", texto)
        self.assertRegex(texto, r'mktemp -d "\$\{RUNNER_TEMP:-\$\{TMPDIR:-/tmp\}\}/venv-testes\.XXXXXX"')
        self.assertRegex(texto, r"trap 'rm -rf \"\$[A-Za-z_]+\"' EXIT")
        self.assertNotIn("--clear", texto)
        self.assertNotIn("--cov=.", texto)
        self.assertIn("--cov-fail-under=\"${COBERTURA_MIN:-70}\"", texto)

    def test_python_test_review_isola_o_interpretador(self):
        texto = (STACKS / "python/test-review.sh").read_text(encoding="utf-8")
        self.assertIn('python3 -I -m venv "$venv"', texto)
        self.assertIn('"$venv/bin/python" -I -m pip install', texto)
        self.assertNotRegex(texto, r"python3? -m ")

    def test_python_lint_fixa_ruff_com_hash_e_venv_isolado(self):
        origem = STACKS / "python/esqueleto"
        entrada = (origem / "requirements-lint.in").read_text(encoding="utf-8")
        lock = (origem / "requirements-lint.txt").read_text(encoding="utf-8")
        script = (STACKS / "python/lint.sh").read_text(encoding="utf-8")
        import tomllib
        config = tomllib.loads((origem / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["ruff"]
        self.assertRegex(entrada, r"(?m)^ruff==0\.17\.6$")
        self.assertIn("ruff==0.17.6 \\\n", lock)
        self.assertGreaterEqual(lock.count("--hash=sha256:"), 1)
        self.assertEqual(config["target-version"], "py310")
        self.assertEqual(config["lint"]["select"], ["E4", "E7", "E9", "F"])
        self.assertEqual(config["lint"]["ignore"], ["E731", "E741"])
        self.assertEqual(set(config["extend-exclude"]), {
            "scripts/atualizar-dependencias.py", "scripts/ci/metricas-fluxo.py",
            "scripts/ci/metricas-qualidade.py", "scripts/ci/verificar-arquitetura.py",
            "scripts/ci/verificar-gate.py",
        })
        self.assertIn("--require-hashes --only-binary :all:", script)
        self.assertIn('"$venv/bin/ruff" check .', script)
        self.assertIn('"$venv/bin/ruff" format --check .', script)

    def test_node_lint_usa_eslint_fixado_no_lock_e_config(self):
        origem = STACKS / "node/esqueleto"
        pacote = json.loads((origem / "package.json").read_text(encoding="utf-8"))
        lock = json.loads((origem / "package-lock.json").read_text(encoding="utf-8"))
        config = (origem / "eslint.config.js").read_text(encoding="utf-8")
        script = (STACKS / "node/lint.sh").read_text(encoding="utf-8")
        self.assertEqual(pacote["devDependencies"], {"@eslint/js": "10.0.1", "eslint": "10.16.0"})
        self.assertEqual(lock["packages"]["node_modules/@eslint/js"]["version"], "10.0.1")
        self.assertEqual(lock["packages"]["node_modules/eslint"]["version"], "10.16.0")
        self.assertIn('import js from "@eslint/js"', config)
        self.assertIn("js.configs.recommended", config)
        self.assertIn("npm ci --ignore-scripts", script)
        self.assertIn("./node_modules/.bin/eslint .", script)
        self.assertNotRegex(script, r"(?m)^\s*npx\b")

    def test_node_test_review_reusa_instalacao_da_ci_rapida(self):
        script = (STACKS / "node/test-review.sh").read_text(encoding="utf-8")
        workflow = (TEMPLATES / "ci/ci-rapida.yml").read_text(encoding="utf-8")
        self.assertIn("PUCK_NODE_DEPS_PREINSTALLED", script)
        self.assertIn("[ ! -x node_modules/.bin/eslint ]", script)
        self.assertIn('PUCK_NODE_DEPS_PREINSTALLED: "true"', workflow)

    def test_java_lint_pina_compilador_e_falha_com_warnings(self):
        pom = (STACKS / "java/esqueleto/pom.xml").read_text(encoding="utf-8")
        script = (STACKS / "java/lint.sh").read_text(encoding="utf-8")
        self.assertIn("<version>3.16.0</version>", pom)
        self.assertIn("<release>17</release>", pom)
        self.assertIn("<failOnWarning>true</failOnWarning>", pom)
        self.assertIn("<arg>-Xlint:all</arg>", pom)
        self.assertIn("<arg>-Werror</arg>", pom)
        self.assertIn("mvn -B -ntp -C -DskipTests compile", script)
        self.assertIn('command -v javac', script)

    def test_todos_scripts_de_lint_sao_executaveis_e_stub_falha(self):
        scripts = [TEMPLATES / "projeto/scripts/ci/lint.sh"] + [STACKS / stack / "lint.sh"
                                                                    for stack in ESQUELETOS]
        for script in scripts:
            with self.subTest(script=script):
                self.assertTrue(os.access(script, os.X_OK), f"{script} não é executável")
        stub = subprocess.run(["bash", str(scripts[0])], capture_output=True, text=True, timeout=10)
        self.assertNotEqual(stub.returncode, 0, stub.stdout + stub.stderr)

    def test_python_test_review_cria_venv_isolado_e_falha_propaga(self):
        """Um python3 falso no PATH registra os argumentos e sai 1: nada é baixado da rede."""
        with tempfile.TemporaryDirectory() as tmp:
            projeto = Path(tmp) / "app"
            projeto.mkdir()
            (projeto / "requirements-dev.txt").write_text("x==1 --hash=sha256:" + "0" * 64 + "\n")
            falsos = Path(tmp) / "bin-falso"
            falsos.mkdir()
            falso = falsos / "python3"
            falso.write_text('#!/bin/sh\necho "PYTHON3-FALSO $*"\nexit 1\n')
            falso.chmod(0o755)
            env = dict(os.environ, RUNNER_TEMP=tmp, PATH=f"{falsos}{os.pathsep}{os.environ.get('PATH', '')}")
            r = subprocess.run(["bash", str(STACKS / "python/test-review.sh")], cwd=projeto, env=env,
                               capture_output=True, text=True, timeout=60)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"PYTHON3-FALSO -I -m venv \S+/venv-testes\.\w+")
        self.assertNotIn("pytest", r.stdout)

    def test_esqueleto_node_roda_npm_test(self):
        exigir_ou_pular(self, _node_indisponivel())
        with tempfile.TemporaryDirectory() as tmp:
            destino = Path(tmp) / "app"
            shutil.copytree(STACKS / "node/esqueleto", destino)
            r = subprocess.run(["npm", "test"], cwd=destino, capture_output=True, text=True, timeout=120)
            self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])

    def test_java_test_review_com_checksums_estritos(self):
        texto = (STACKS / "java/test-review.sh").read_text(encoding="utf-8")
        self.assertRegex(texto, r"(?m)^mvn -B -ntp -C verify\b")
        readme = (STACKS / "README.md").read_text(encoding="utf-8")
        self.assertRegex(readme, r"`-C`[^\n]*checksum publicado[^\n]*risco aceito")


class ArquiteturaNoTemplateTests(unittest.TestCase):
    """v1.9.0 D5: verificador de fronteiras copiado ao consumidor e passo bloqueante na CI rápida."""

    PASSO = "python3 -I scripts/ci/verificar-arquitetura.py --raiz . --se-existir"
    FONTE = ROOT / "agents/scripts/verificar-arquitetura.py"
    COPIA = ROOT / "agents/templates/ci/arquitetura/verificar-arquitetura.py"

    def test_copia_do_template_identica_ao_script(self):
        self.assertEqual(self.COPIA.read_bytes(), self.FONTE.read_bytes())

    def test_aplicador_copia_o_verificador_identico(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["python3", str(SCRIPT), tmp, "--templates", str(ROOT / "agents/templates"),
                            "--versao", "v0.0.1"], capture_output=True, text=True, check=True)
            copiado = Path(tmp) / "scripts/ci/verificar-arquitetura.py"
            self.assertTrue(copiado.is_file())
            self.assertEqual(copiado.read_bytes(), self.FONTE.read_bytes())
            self.assertIn(self.PASSO, (Path(tmp) / ".github/workflows/ci-rapida.yml").read_text(encoding="utf-8"))

    def test_passo_na_ci_rapida_antes_dos_testes(self):
        texto = (ROOT / "agents/templates/ci/ci-rapida.yml").read_text(encoding="utf-8")
        inicio, fim = texto.index("  testes-e-segredos:"), texto.index("  gate-rapida:")
        self.assertEqual(texto.count(self.PASSO), 1)
        posicao = texto.index(self.PASSO)
        self.assertTrue(inicio < posicao < fim, "passo fora do job testes-e-segredos")
        self.assertLess(posicao, texto.index("scripts/ci/test-review.sh"))


if __name__ == "__main__":
    unittest.main()
