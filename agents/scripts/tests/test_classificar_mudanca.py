"""Regressões do classificador usando commits e diffs reais, sem rede."""

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "classificar-mudanca.py"
SPEC = importlib.util.spec_from_file_location("classificador", SCRIPT)
MODULO = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULO)


class ClassificadorTest(unittest.TestCase):
    def setUp(self):
        self.temporario = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporario.cleanup)
        self.repo = Path(self.temporario.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Teste")
        self.git("config", "user.email", "teste@example.invalid")
        self.git("commit", "--allow-empty", "-qm", "Base")
        self.base = self.git("rev-parse", "HEAD").strip()

    def git(self, *args):
        return subprocess.run(
            ["git", "-C", str(self.repo), *args], check=True, capture_output=True, text=True
        ).stdout

    def escrever(self, caminho, conteudo="conteúdo\n"):
        arquivo = self.repo / caminho
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(conteudo, encoding="utf-8")

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "Mudança")
        return self.git("rev-parse", "HEAD").strip()

    def executar(self, nivel="leve", base=None, head="HEAD", politica=None):
        args = [sys.executable, str(SCRIPT), "--repo", str(self.repo), "--base", base or self.base,
                "--head", head, "--nivel", nivel]
        if politica is not None:
            arquivo = self.repo / "politica-teste.json"
            arquivo.write_text(politica, encoding="utf-8")
            args.extend(["--politica", str(arquivo)])
        resultado = subprocess.run(args, capture_output=True, text=True)
        return resultado.returncode, json.loads(resultado.stdout)

    def test_documentacao_nao_exige_testes_de_aplicacao(self):
        self.escrever("README.md")
        self.commit()
        rc, dados = self.executar()
        self.assertEqual(rc, 0)
        self.assertEqual(dados["nivel_efetivo"], "leve")
        self.assertEqual(dados["checks_minimos"], ["diff", "documentacao", "segredos"])

    def test_agente_pode_elevar_documentacao_a_critica(self):
        self.escrever("README.md")
        self.commit()
        rc, dados = self.executar("critica")
        self.assertEqual(rc, 0)
        self.assertEqual(dados["piso"], "leve")
        self.assertEqual(dados["nivel_efetivo"], "critica")
        self.assertIn("qa-independente", dados["checks_minimos"])

    def test_caminho_desconhecido_exige_analise_e_revisao(self):
        self.escrever("src/regra.py")
        self.commit()
        rc, dados = self.executar()
        self.assertEqual(rc, 0)
        self.assertEqual(dados["piso"], "normal")
        self.assertIn("analise-impacto", dados["checks_minimos"])
        self.assertIn("revisao-independente", dados["checks_minimos"])

    def test_governanca_em_markdown_nao_recebe_dispensa_documental(self):
        self.escrever("agents/skills/refinar-tarefa/SKILL.md")
        self.commit()
        rc, dados = self.executar()
        self.assertEqual(rc, 0)
        self.assertEqual(dados["piso"], "normal")
        self.assertIn("revisao-politica", dados["checks_minimos"])

    def test_controles_nao_podem_ser_rebaixados_pelo_agente(self):
        for caminho in ("agents/rules.md", ".github/workflows/testes.yml",
                        "agents/scripts/classificar-mudanca.py", "agents/hooks/guarda.sh"):
            with self.subTest(caminho=caminho):
                dados = MODULO.classificar([caminho], "leve", [])
                self.assertEqual(dados["nivel_efetivo"], "critica")
                self.assertIn("seguranca", dados["checks_minimos"])

    def test_lockfile_adiciona_auditoria_sem_impor_critica(self):
        self.escrever("frontend/package-lock.json", "{}\n")
        self.commit()
        rc, dados = self.executar()
        self.assertEqual(rc, 0)
        self.assertEqual(dados["nivel_efetivo"], "normal")
        self.assertIn("dependencias", dados["checks_minimos"])
        self.assertIn("seguranca", dados["checks_minimos"])

    def test_css_isolado_pode_ser_leve_mas_typescript_e_normal(self):
        css = MODULO.classificar(["frontend/src/botao.css"], "leve", [])
        codigo = MODULO.classificar(["frontend/src/botao.ts"], "leve", [])
        self.assertEqual(css["nivel_efetivo"], "leve")
        self.assertIn("visual", css["checks_minimos"])
        self.assertEqual(codigo["nivel_efetivo"], "normal")

    def test_rename_preserva_risco_do_caminho_original(self):
        self.escrever("auth/permissoes.py", "linha estável\n" * 30)
        self.base = self.commit()
        (self.repo / "docs").mkdir()
        self.git("mv", "auth/permissoes.py", "docs/movido.md")
        self.commit()
        rc, dados = self.executar()
        self.assertEqual(rc, 0)
        self.assertEqual(dados["nivel_efetivo"], "critica")
        self.assertEqual(dados["caminhos"], ["auth/permissoes.py", "docs/movido.md"])

    def test_remocao_de_migracao_continua_critica(self):
        self.escrever("src/db/migration/V1.sql")
        self.base = self.commit()
        self.git("rm", "src/db/migration/V1.sql")
        self.commit()
        rc, dados = self.executar()
        self.assertEqual(rc, 0)
        self.assertEqual(dados["nivel_efetivo"], "critica")
        self.assertIn("migracao-recuperacao", dados["checks_minimos"])

    def test_copia_preserva_risco_da_origem_inalterada(self):
        conteudo = "regra de autorização estável\n" * 30
        self.escrever("auth/permissoes.py", conteudo)
        self.base = self.commit()
        self.escrever("docs/copia.md", conteudo)
        self.commit()
        rc, dados = self.executar()
        self.assertEqual(rc, 0)
        self.assertEqual(dados["nivel_efetivo"], "critica")
        self.assertIn("auth/permissoes.py", dados["caminhos"])

    def test_nomes_com_tab_newline_e_acentos_nao_sao_fragmentados(self):
        nomes = ["docs/nota\tcom-tab.md", "docs/nota\ncom-linha.md", "docs/ação.md"]
        for nome in nomes:
            self.escrever(nome)
        self.commit()
        rc, dados = self.executar()
        self.assertEqual(rc, 0)
        self.assertEqual(dados["caminhos"], sorted(nomes))
        self.assertEqual(dados["piso"], "leve")

    def test_politica_adiciona_dominio_financeiro(self):
        self.escrever("src/risco/reserva.py")
        self.commit()
        politica = {"regras": [{"padrao": "src/risco/*", "nivel": "critica",
                                "area": "financeiro", "checks": ["invariantes-financeiras"]}]}
        rc, dados = self.executar(politica=json.dumps(politica))
        self.assertEqual(rc, 0)
        self.assertEqual(dados["nivel_efetivo"], "critica")
        self.assertIn("invariantes-financeiras", dados["checks_minimos"])
        self.assertIn("testes-afetados", dados["checks_minimos"])

    def test_politica_nao_remove_piso_nem_checks_padrao(self):
        self.escrever("auth/acesso.py")
        self.commit()
        politica = {"regras": [{"padrao": "*", "nivel": "leve", "area": "extra", "checks": []}]}
        rc, dados = self.executar(politica=json.dumps(politica))
        self.assertEqual(rc, 0)
        self.assertEqual(dados["nivel_efetivo"], "critica")
        self.assertIn("seguranca", dados["checks_minimos"])

    def test_politicas_malformadas_falham_sem_resultado_verde(self):
        self.escrever("README.md")
        self.commit()
        invalidas = ["{", "[]", '{"regras":{}}', '{"regras":[],"ignorar":true}',
                     '{"regras":[{"padrao":"*","nivel":"baixo","area":"x","checks":[]}]}',
                     '{"regras":[{"padrao":"*","nivel":"leve","area":"x","checks":"a"}]}',
                     '{"regras":[{"padrao":"","nivel":"leve","area":"x","checks":[]}]}']
        for politica in invalidas:
            with self.subTest(politica=politica):
                rc, dados = self.executar(politica=politica)
                self.assertEqual(rc, 2)
                self.assertIn("erro", dados)
                self.assertNotIn("nivel_efetivo", dados)

    def test_diff_vazio_falha(self):
        rc, dados = self.executar()
        self.assertEqual(rc, 2)
        self.assertIn("erro", dados)

    def test_ref_inexistente_ou_com_formato_de_opcao_falha(self):
        for ref in ("nao-existe", "--help"):
            with self.subTest(ref=ref):
                rc, dados = self.executar(head=ref)
                self.assertEqual(rc, 2)
                self.assertIn("erro", dados)

    def test_gates_do_fluxo_sao_criticos_sem_politica(self):  # v1.7.1 M3
        self.escrever(".puck/gates.json", "{}\n")
        self.commit()
        rc, dados = self.executar()
        self.assertEqual(rc, 0)
        self.assertEqual(dados["piso"], "critica")
        self.assertEqual(dados["nivel_efetivo"], "critica")
        self.assertIn("seguranca", dados["checks_minimos"])

    def test_remover_gates_do_fluxo_e_critico(self):  # v1.7.1 M3
        self.escrever(".puck/gates.json", "{}\n")
        base = self.commit()
        self.git("rm", "-q", ".puck/gates.json")
        self.commit()
        rc, dados = self.executar(base=base)
        self.assertEqual(rc, 0)
        self.assertEqual(dados["nivel_efetivo"], "critica")

    def test_scripts_de_manutencao_sao_criticos_com_a_politica_do_repositorio(self):  # v1.7.1 M3
        raiz = SCRIPT.parents[2]
        politica = MODULO.ler_politica(raiz / "manutencao/politica-classificacao.json")
        caminhos = sorted(f"manutencao/{p.name}" for p in (raiz / "manutencao").glob("*.py"))
        self.assertIn("manutencao/mesclar-hooks.py", caminhos)
        for caminho in [*caminhos, "manutencao/novo.py"]:
            with self.subTest(caminho):
                resultado = MODULO.classificar([caminho], "leve", politica)
                self.assertEqual(resultado["nivel_efetivo"], "critica")
                self.assertIn("seguranca", resultado["checks_minimos"])

    def test_contrato_entre_servicos_exige_produtores_consumidores(self):
        self.escrever("contratos/v2/evento.json", "{}\n")
        self.commit()
        rc, dados = self.executar()
        self.assertEqual(rc, 0)
        self.assertEqual(dados["piso"], "critica")
        self.assertIn("produtores-consumidores", dados["checks_minimos"])


class MatrizRevisoresTest(unittest.TestCase):  # INC-03
    def revisores(self, caminhos, nivel="leve", politica=()):
        return MODULO.classificar(list(caminhos), nivel, list(politica))["revisores_minimos"]

    def test_leve_sem_superficie_sensivel_nao_exige_revisor(self):
        self.assertEqual(self.revisores(["README.md"]), [])
        self.assertEqual(self.revisores(["src/app.py"]), [])

    def test_area_sensivel_exige_neo(self):
        for caminho in ("src/auth/login.py", ".github/workflows/ci.yml", "agents/hooks/x.py",
                        "package-lock.json", "requirements.txt", ".env", "config/secrets/db.yml",
                        "Dockerfile", "infra/main.tf"):
            with self.subTest(caminho):
                self.assertIn("neo", self.revisores([caminho]))

    def test_critica_exige_patrick_jane_tambem_quando_o_agente_eleva(self):
        self.assertEqual(self.revisores(["README.md"], "critica"), ["patrick-jane"])
        self.assertEqual(self.revisores(["src/auth/login.py"]), ["neo", "patrick-jane"])

    def test_contratos_exigem_yoda(self):
        self.assertEqual(self.revisores(["contratos/v2/evento.json"]), ["patrick-jane", "yoda"])

    def test_normal_sem_area_sensivel_fica_sem_revisor_nomeado(self):
        resultado = MODULO.classificar(["agents/skills/x/SKILL.md"], "leve", [])
        self.assertEqual(resultado["nivel_efetivo"], "normal")
        self.assertEqual(resultado["revisores_minimos"], [])
        self.assertIn("revisao-independente", resultado["checks_minimos"])

    def test_politica_com_check_de_seguranca_exige_neo(self):
        politica = [{"padrao": "pagamentos/**", "nivel": "normal", "area": "financeiro",
                     "checks": ["seguranca"]}]
        self.assertEqual(self.revisores(["pagamentos/cobranca.py"], politica=politica), ["neo"])

    def test_politica_nao_remove_revisor(self):
        politica = [{"padrao": "**", "nivel": "leve", "area": "qualquer", "checks": ["x"]}]
        self.assertEqual(self.revisores(["src/auth/login.py"], politica=politica), ["neo", "patrick-jane"])

    def test_segredos_e_infraestrutura_sao_criticos(self):
        for caminho, area in ((".env", "segredos"), (".env.local", "segredos"), ("certs/servidor.pem", "segredos"),
                              ("chaves/deploy.key", "segredos"), ("segredos/token.txt", "segredos"),
                              ("Dockerfile", "infraestrutura"), ("docker-compose.yml", "infraestrutura"),
                              ("compose.yaml", "infraestrutura"), ("infra/rede.tf", "infraestrutura"),
                              ("k8s/deploy.yaml", "infraestrutura"), ("charts/helm/values.yaml", "infraestrutura"),
                              (".devcontainer/devcontainer.json", "infraestrutura")):
            with self.subTest(caminho):
                resultado = MODULO.classificar([caminho], "leve", [])
                self.assertEqual(resultado["nivel_efetivo"], "critica")
                self.assertIn(area, resultado["areas"])
                self.assertIn("seguranca", resultado["checks_minimos"])

    def test_variantes_dos_pareceres_sao_criticas_com_neo(self):  # Neo N1, Patrick Jane B1/A1/A2
        casos = {
            "segredos": (".envrc", "prod.env", "config/secrets.yaml", "client-secret.json", "kubeconfig",
                         ".kube/config", ".git-credentials", "id_ecdsa", ".ENV", "SECRETS/x.txt",
                         "terraform.tfstate", ".htpasswd", ".ssh/known_hosts", ".docker/config.json",
                         "AuthKey.p8", "cofre.kdbx", ".env.example", "templates/.env.example", ".env-local", ".env_prod", ".envprod", "config/.env-staging",
                         ".ENV-PROD", "gcp/service-account.json", "dados.enc"),
            "infraestrutura": ("docker-compose.override.yml", "docker-compose.prod.yml", "compose.override.yaml",
                               "api.dockerfile", "dev.Dockerfile", "api.Dockerfile", "Dockerfile-dev",
                               "Dockerfile.dev", "main.tf.json", "Infra/main.TF", "charts/app/values.yaml",
                               "kustomization.yaml", "terraform.tfstate", "docker-compose.yml.dist"),
            "controles": ("Jenkinsfile", ".gitlab-ci.yaml", ".circleci/config.yml", "azure-pipelines.yml",
                          ".github/actions/x/action.yml", ".claude/settings.json", ".codex/config.toml",
                          ".mcp.json", "clientes/codex/hooks.json", "agents/templates/projeto/.gitleaks.toml",
                          "manutencao/mesclar-hooks.py", "manutencao/filtrar-hooks.py", ".pre-commit-config.yaml",
                          "lefthook.yml", ".husky/pre-commit", ".githooks/pre-commit",
                          "scripts/git-hooks/pre-push"),
        }
        for area, caminhos in casos.items():
            for caminho in caminhos:
                with self.subTest(caminho):
                    resultado = MODULO.classificar([caminho], "leve", [])
                    self.assertEqual(resultado["nivel_efetivo"], "critica")
                    self.assertIn(area, resultado["areas"])
                    self.assertIn("neo", resultado["revisores_minimos"])

    def test_migracao_exige_neo(self):  # Neo N2
        self.assertEqual(self.revisores(["db/migrations/001.sql"]), ["neo", "patrick-jane"])

    def test_documentacao_em_pasta_de_infra_nao_e_infraestrutura(self):  # Neo N5, Patrick Jane A5
        for caminho in ("infra/README.md", "docs/infra/rede.md", "k8s/notas.txt", "docs/Dockerfile.md"):
            with self.subTest(caminho):
                resultado = MODULO.classificar([caminho], "leve", [])
                self.assertNotIn("infraestrutura", resultado["areas"])
                self.assertEqual(resultado["revisores_minimos"], [])

    def test_codigo_comum_com_token_parecido_nao_e_segredo(self):
        for caminho in ("src/secrets_manager.py", "docs/segredos.md", "agents/scripts/guarda-segredos.sh",
                        "src/.environment.ts"):
            with self.subTest(caminho):
                self.assertNotIn("segredos", MODULO.classificar([caminho], "leve", [])["areas"])

    def test_webhook_nao_e_hook_do_fluxo(self):  # Patrick Jane r3 N1
        self.assertEqual(self.revisores(["src/webhook_handler.py"]), [])

    def test_diff_misto_soma_revisores(self):  # Patrick Jane A2
        self.assertEqual(self.revisores(["README.md", "contratos/a.json", ".env"]),
                         ["neo", "patrick-jane", "yoda"])

    def test_politica_com_area_da_matriz_exige_o_revisor(self):  # Patrick Jane A4
        politica = [{"padrao": "cofre/**", "nivel": "normal", "area": "segredos", "checks": ["x"]}]
        self.assertEqual(self.revisores(["cofre/a.py"], politica=politica), ["neo"])

    def test_nivel_do_fluxo_sobe_com_os_pisos_novos(self):  # Patrick Jane A6
        spec = importlib.util.spec_from_file_location("fluxo_inc03", SCRIPT.parent / "fluxo.py")
        fluxo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fluxo)
        for caminho in (".env.local", "Dockerfile", ".circleci/config.yml"):
            with self.subTest(caminho):
                self.assertEqual(fluxo.nivel_de([caminho], "leve", []), "critica")
        self.assertEqual(fluxo.nivel_de(["README.md"], "leve", []), "leve")

    def test_tabela_do_rules_em_paridade_com_a_matriz(self):
        texto = (SCRIPT.parents[1] / "rules.md").read_text(encoding="utf-8")
        inicio = texto.index("<!-- matriz-revisores:inicio -->")
        fim = texto.index("<!-- matriz-revisores:fim -->")
        linhas = [l for l in texto[inicio:fim].splitlines() if l.startswith("|")][2:]  # sem cabeçalho
        tabela = {}
        for linha in linhas:  # Patrick Jane A3: linha fora do formato ou repetida reprova
            self.assertRegex(linha, r"^\| `[a-z:-]+` \| `[a-z-]+` \|$")
            gatilho, revisor = [c.strip().strip("`") for c in linha.strip("|").split("|")[:2]]
            self.assertNotIn(gatilho, tabela)
            tabela[gatilho] = revisor
        esperado = {f"area:{a}": r for a, r in MODULO.REVISORES_POR_AREA.items()}
        esperado.update({f"check:{c}": r for c, r in MODULO.REVISORES_POR_CHECK.items()})
        esperado["nivel:critica"] = MODULO.REVISOR_CRITICA
        self.assertEqual(tabela, esperado)


if __name__ == "__main__":
    unittest.main()
