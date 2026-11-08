import importlib.util
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location("verificar_config", ROOT / "manutencao/verificar-config.py")
verificar = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verificar)


class VerificarConfigTests(unittest.TestCase):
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
