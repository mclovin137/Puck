import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location("verificar_config", ROOT / "manutencao/verificar-config.py")
verificar = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verificar)


POLITICA = "manutencao/politica-classificacao.json"
# Sem elas, mudança em clientes, manutenção, scripts ou fluxos de controle cai abaixo de crítica.
OBRIGATORIAS = ("clientes/**", "manutencao/*.sh", "manutencao/*.py", "agents/scripts/fluxo.py",
                "agents/scripts/registrar-gate.py", "agents/scripts/pasta_segura.py",
                "agents/scripts/validar-plano.py", "agents/scripts/docflow.py",
                "agents/fluxos/*", "infra/**", "agents/scripts/gateway-*.py",
                "agents/hooks/guarda-ficha-delegacao.py", "agents/scripts/especificacao.py",
                "agents/scripts/validar-prd.py", "agents/scripts/validar-card.py",
                "agents/scripts/verificar-rastreabilidade.py")
VALIDADORES = OBRIGATORIAS[-4:]
GATES = {"revisores_criticos": ["neo"], "checks": ["testes-e-segredos"], "politica_classificacao": POLITICA}


def politica_completa():
    """A política versionada, garantindo todas as regras obrigatórias."""
    regras = json.loads((ROOT / POLITICA).read_text(encoding="utf-8"))["regras"]
    presentes = {regra["padrao"] for regra in regras}
    regras += [{"padrao": padrao, "nivel": "critica", "area": "controles", "checks": ["seguranca"]}
               for padrao in OBRIGATORIAS if padrao not in presentes]
    return {"regras": regras}


class VerificarConfigTests(unittest.TestCase):
    def gates(self, conteudo, politica=None, arquivo=POLITICA):
        with tempfile.TemporaryDirectory() as directory:
            raiz = Path(directory)
            if conteudo is not None:
                (raiz / ".puck").mkdir()
                (raiz / ".puck/gates.json").write_text(conteudo, encoding="utf-8")
            (raiz / arquivo).parent.mkdir(parents=True, exist_ok=True)
            texto = politica if isinstance(politica, str) else json.dumps(politica or politica_completa())
            (raiz / arquivo).write_text(texto, encoding="utf-8")
            return verificar.validate_gates(raiz)

    def test_gates_do_repositorio_sao_validos(self):
        self.assertEqual(verificar.validate_gates(ROOT), [])

    def test_validadores_dos_gates_sao_controles_do_fluxo(self):
        regras = {r["padrao"]: r for r in json.loads((ROOT / POLITICA).read_text(encoding="utf-8"))["regras"]}
        for padrao in VALIDADORES:
            with self.subTest(padrao):
                regra = regras.get(padrao, {})
                self.assertEqual((regra.get("nivel"), regra.get("area"), regra.get("checks")),
                                 ("critica", "controles-fluxo", ["seguranca", "revisao-politica"]))

    def test_gates_ausente_ou_ilegivel_falha(self):
        for conteudo in (None, "{", "[]", "{}"):
            with self.subTest(conteudo=conteudo):
                self.assertTrue(self.gates(conteudo))

    def test_gates_exige_revisor_check_e_politica(self):
        self.assertEqual(self.gates(json.dumps(GATES)), [])
        for campo, valor in (("revisores_criticos", []), ("revisores_criticos", "neo"),
                             ("checks", []), ("checks", ["outro"]),
                             ("politica_classificacao", "falta.json"), ("politica_classificacao", None)):
            with self.subTest(campo=campo, valor=valor):
                self.assertTrue(self.gates(json.dumps({**GATES, campo: valor})))

    def test_politica_vazia_ou_malformada_falha(self):  # v1.7.1 M3
        for politica in ({"regras": []}, "{}", "{", "[]", '{"regras": {}}', '{"regras": ["x"]}',
                         '{"regras": [{"padrao": "clientes/**"}]}'):
            with self.subTest(politica=politica):
                self.assertTrue(self.gates(json.dumps(GATES), politica))

    def test_politica_sem_regra_obrigatoria_falha(self):  # v1.7.1 M3
        for padrao in OBRIGATORIAS:
            regras = [r for r in politica_completa()["regras"] if r["padrao"] != padrao]
            with self.subTest(padrao):
                self.assertTrue(self.gates(json.dumps(GATES), {"regras": regras}))

    def test_politica_com_regra_obrigatoria_estreitada_falha(self):  # v1.7.1 M3
        for padrao, estreito in (("clientes/**", "clientes/codex/**"), ("manutencao/*.py", "manutencao/x*.py"),
                                 ("agents/fluxos/*", "agents/fluxos/desenvolvimento.json")):
            regras = [{**r, "padrao": estreito} if r["padrao"] == padrao else r
                      for r in politica_completa()["regras"]]
            with self.subTest(padrao):
                self.assertTrue(self.gates(json.dumps(GATES), {"regras": regras}))

    def test_politica_com_nivel_rebaixado_falha(self):  # v1.7.1 M3
        for padrao in OBRIGATORIAS:
            for nivel in ("normal", "leve"):
                regras = [{**r, "nivel": nivel} if r["padrao"] == padrao else r
                          for r in politica_completa()["regras"]]
                with self.subTest(padrao=padrao, nivel=nivel):
                    self.assertTrue(self.gates(json.dumps(GATES), {"regras": regras}))

    def test_politica_em_outro_arquivo_falha(self):  # v1.7.1 M3
        for arquivo in ("politica.json", "docs/politica-classificacao.json"):
            with self.subTest(arquivo):
                gates = {**GATES, "politica_classificacao": arquivo}
                self.assertTrue(self.gates(json.dumps(gates), arquivo=arquivo))

    def test_rejeita_esforco_acima_do_teto(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            path = Path(directory) / "agent.toml"
            path.write_text('model = "gpt-6.1-sol"\nmodel_reasoning_effort = "high"\n', encoding="utf-8")
            self.assertTrue(any("low/medium" in item for item in verificar.validate_models([path])))

    def test_neo_pode_usar_high_por_excecao_de_seguranca(self):
        path = ROOT / "clientes/codex/agents/neo.toml"
        self.assertEqual(verificar.validate_models([path]), [])

    def test_high_fora_do_neo_continua_proibido(self):
        path = ROOT / "clientes/codex/agents/severino.toml"
        original = path.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory(dir=ROOT / "clientes/codex/agents") as directory:
            copia = Path(directory) / "neo.toml"  # mesmo nome, outro caminho: exceção não vale
            copia.write_text(original.replace('"medium"', '"high"'), encoding="utf-8")
            self.assertTrue(any("low/medium" in item for item in verificar.validate_models([copia])))

    def test_rejeita_toml_invalido(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            path = Path(directory) / "broken.toml"
            path.write_text("model = [", encoding="utf-8")
            self.assertTrue(any("TOML inválido" in item for item in verificar.validate_models([path])))

    def test_link_local_quebrado_falha(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            path = Path(directory) / "doc.md"
            path.write_text("[alvo](ausente.md)\n", encoding="utf-8")
            self.assertTrue(any("link local inexistente" in item for item in verificar.validate_links([path])))

    def test_aceita_link_local_existente(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            folder = Path(directory)
            (folder / "alvo.md").write_text("ok\n", encoding="utf-8")
            source = folder / "doc.md"
            source.write_text("[alvo](alvo.md)\n", encoding="utf-8")
            self.assertEqual([], verificar.validate_links([source]))

    def test_link_quebrado_em_doc_ativo_falha_e_upstream_fica_fora(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "agents/agentes") as directory:
            active = Path(directory) / "doc.md"
            active.write_text("[alvo](ausente.md)\n", encoding="utf-8")
            self.assertTrue(verificar.is_active_markdown(active))
            self.assertTrue(verificar.validate_links([active]))
        with tempfile.TemporaryDirectory(dir=ROOT / "agents/skills") as directory:
            upstream = Path(directory) / "UPSTREAM.md"
            upstream.write_text("[legado](ausente.md)\n", encoding="utf-8")
            self.assertFalse(verificar.is_active_markdown(upstream))

    def test_workflow_precisa_de_sha_e_checkout_sem_credenciais(self):
        workflow = ROOT / ".github/workflows/ci.yml"
        errors = verificar.validate_ci_workflows([workflow])
        self.assertEqual([], errors)
        with tempfile.TemporaryDirectory(dir=ROOT / ".github/workflows") as directory:
            path = Path(directory) / "bad.yml"
            path.write_text("permissions:\n  contents: read\njobs:\n  a:\n    steps:\n      - uses: actions/checkout@v4\n", encoding="utf-8")
            bad = verificar.validate_ci_workflows([path])
            self.assertTrue(any("SHA imutável" in item for item in bad))
            self.assertTrue(any("persist-credentials" in item for item in bad))

    def test_contents_write_so_no_workflow_de_tag(self):
        self.assertEqual([], verificar.validate_ci_workflows([ROOT / ".github/workflows/tag-versao.yml"]))
        formas = ["contents: write", "contents: \"write\"", "contents: 'write'", "contents: write # c",
                  "actions: write", "pull-requests: write", "id-token: write", "permissions: write-all",
                  "permissions: { contents: write }"]
        for forma in formas:
            with self.subTest(forma=forma), tempfile.TemporaryDirectory(dir=ROOT / ".github/workflows") as directory:
                path = Path(directory) / "outro.yml"
                path.write_text(f"permissions:\n  contents: read\njobs:\n  a:\n    permissions:\n      {forma}\n", encoding="utf-8")
                self.assertTrue(any("write" in item for item in verificar.validate_ci_workflows([path])), forma)

    def test_tag_versao_nao_aceita_escrita_extra(self):
        base = (ROOT / ".github/workflows/tag-versao.yml").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory(dir=ROOT / ".github/workflows") as directory:
            path = Path(directory) / "tag-versao.yml"
            path.write_text(base.replace("      contents: write\n", "      contents: write\n      pull-requests: write\n", 1), encoding="utf-8")
            self.assertTrue(any("nenhuma outra escrita" in item for item in verificar.validate_ci_workflows([path])))


if __name__ == "__main__":
    unittest.main()
