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


if __name__ == "__main__":
    unittest.main()
