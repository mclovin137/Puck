"""v1.13.0 fatia 2: escrita no Figma só em arquivo registrado em docs/design/figma.json (fail-closed);
Tyrion com allowlist nominal exata para ferramentas de diagrama (decisão do dono de 12/12/2026)."""

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TESTES_DIR = Path(__file__).resolve().parent
HOOK_PATH = TESTES_DIR.parents[1] / "hooks/guarda-escrita-papel.py"


def _carregar_base():
    spec = importlib.util.spec_from_file_location("test_guarda_escrita_papel_figma", TESTES_DIR / "test_guarda_escrita_papel.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


base = _carregar_base()
GUARDA = base.GUARDA
REGISTRADO = "".join(("Arquivo", "Teste", "0001"))  # montado em tempo de execução (gitleaks)
OUTRO = "".join(("Arquivo", "Outro", "0002"))


class GuardaFigma(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.proj = Path(self._tmp.name).resolve() / "proj"
        (self.proj / "docs/design").mkdir(parents=True)
        (self.proj / "docs/telas.md").write_text("# Telas\n", encoding="utf-8")
        self.registrar([REGISTRADO])
        antigo = os.environ.pop("CLAUDE_PROJECT_DIR", None)
        self.addCleanup(lambda: antigo is not None and os.environ.__setitem__("CLAUDE_PROJECT_DIR", antigo))

    def registrar(self, chaves):
        itens = [{"documento": "docs/telas.md", "fonte": "figma", "file_key": c, "node_id": f"{i}:1",
                  "finalidade": "telas", "sincronizado_em": None} for i, c in enumerate(chaves, 1)]
        (self.proj / "docs/design/figma.json").write_text(json.dumps({"versao": 1, "itens": itens}), encoding="utf-8")

    def decidir(self, ferramenta, papel=None, tool_input=None, **entrada):
        payload = {"tool_name": ferramenta, "tool_input": entrada if tool_input is None else tool_input,
                   "cwd": str(self.proj)}
        if papel is not None:
            payload["agent_type"] = papel
        return base.decidir_no_processo(payload)

    def rodar_subprocesso(self, texto_bruto):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
        return subprocess.run([sys.executable, "-I", str(HOOK_PATH)], input=texto_bruto,
                              capture_output=True, text=True, timeout=15, env=env)

    def test_escrita_em_arquivo_registrado_passa_para_todo_papel_livre(self):
        for papel in (None, "zima-blue", "severino", "oraculo"):
            with self.subTest(papel=papel):
                self.assertEqual(self.decidir("mcp__Figma__use_figma", papel, fileKey=REGISTRADO), 0)
                self.assertEqual(self.decidir("mcp__Figma__use_figma", papel, file_key=REGISTRADO), 0)

    def test_escrita_em_arquivo_nao_registrado_e_negada(self):
        for ferramenta in (
            "mcp__Figma__use_figma",
            " mcp__Figma__use_figma",
            "mcp__figma__upload_assets",
            "mcp__Figma__use_figma_v2",
            "mcp__plugin_figma_figma__use_figma",
        ):
            for papel in (None, "zima-blue"):
                with self.subTest(ferramenta=ferramenta, papel=papel):
                    self.assertEqual(self.decidir(ferramenta, papel, fileKey=OUTRO), 2)

    def test_fail_closed_sem_filekey_nulo_conflitante_aliases_e_tool_input_invalido(self):
        casos = [
            ("sem fileKey", {}),
            ("fileKey nulo", {"fileKey": None}),
            ("fileKey nulo com file_key outro", {"fileKey": None, "file_key": OUTRO}),
            ("fileKey e file_key divergentes", {"fileKey": REGISTRADO, "file_key": OUTRO}),
            ("alias fileUrl", {"fileUrl": f"https://figma.com/file/{OUTRO}"}),
            ("alias url", {"url": f"https://figma.com/file/{OUTRO}"}),
            ("alias fileId", {"fileId": OUTRO}),
            ("alias aninhado", {"opts": {"fileKey": OUTRO}}),
            ("fileKey malformado", {"fileKey": "../escape"}),
        ]
        for nome, entrada in casos:
            with self.subTest(nome=nome):
                self.assertEqual(self.decidir("mcp__Figma__use_figma", "zima-blue", tool_input=entrada), 2)
        self.assertEqual(self.decidir("mcp__Figma__use_figma", "zima-blue", tool_input="texto"), 2)

    def test_generate_diagram_e_create_new_file_validam_ou_negam_chave(self):
        # Sem chave/URL: criação nova passa
        self.assertEqual(self.decidir("mcp__Figma__generate_diagram", "tyrion", name="C4"), 0)
        self.assertEqual(self.decidir("mcp__Figma__create_new_file", "zima-blue", fileName="x"), 0)
        # generate_diagram com fileKey registrada passa; fora do vínculo nega
        self.assertEqual(self.decidir("mcp__Figma__generate_diagram", "tyrion", name="C4", fileKey=REGISTRADO), 0)
        self.assertEqual(self.decidir("mcp__Figma__generate_diagram", "tyrion", name="C4", fileKey=OUTRO), 2)
        self.assertEqual(self.decidir("mcp__Figma__generate_diagram", None, name="C4", fileKey=OUTRO), 2)
        # create_new_file com qualquer chave/URL nega
        self.assertEqual(self.decidir("mcp__Figma__create_new_file", "zima-blue", fileKey=REGISTRADO), 2)
        self.assertEqual(self.decidir("mcp__Figma__create_new_file", "zima-blue", url="https://figma.com/x"), 2)

    def test_sem_vinculo_ou_vinculo_invalido_duplicado_booleano_ou_grande_nega_escrita(self):
        (self.proj / "docs/design/figma.json").unlink()
        self.assertEqual(self.decidir("mcp__Figma__use_figma", "zima-blue", fileKey=REGISTRADO), 2)
        for conteudo in (
            "{quebrado",
            '{"versao": 1, "versao": 1, "itens": []}',
            json.dumps({"versao": True, "itens": [{"file_key": REGISTRADO}]}),
            json.dumps({"versao": 2, "itens": [{"file_key": REGISTRADO}]}),
            json.dumps({"versao": 1, "itens": [{"file_key": "../x"}]}),
            "{" + " " * (300 * 1024) + "}",
        ):
            with self.subTest(conteudo=conteudo[:35]):
                (self.proj / "docs/design/figma.json").write_text(conteudo, encoding="utf-8")
                self.assertEqual(self.decidir("mcp__Figma__use_figma", "zima-blue", fileKey=REGISTRADO), 2)

    def test_vinculo_por_symlink_pai_symlink_e_fifo_sao_negados(self):
        real = self.proj / "fora.json"
        (self.proj / "docs/design/figma.json").rename(real)
        os.symlink(real, self.proj / "docs/design/figma.json")
        self.assertEqual(self.decidir("mcp__Figma__use_figma", "zima-blue", fileKey=REGISTRADO), 2)

        # Diretório pai symlink
        (self.proj / "docs/design/figma.json").unlink()
        (self.proj / "docs/design").rmdir()
        fora_dir = self.proj / "fora_dir"
        fora_dir.mkdir()
        (fora_dir / "figma.json").write_text(real.read_text(encoding="utf-8"), encoding="utf-8")
        os.symlink(fora_dir, self.proj / "docs/design")
        self.assertEqual(self.decidir("mcp__Figma__use_figma", "zima-blue", fileKey=REGISTRADO), 2)

        # FIFO não trava (O_NONBLOCK) e nega
        (self.proj / "docs/design").unlink()
        (self.proj / "docs/design").mkdir()
        os.mkfifo(self.proj / "docs/design/figma.json")
        self.assertEqual(self.decidir("mcp__Figma__use_figma", "zima-blue", fileKey=REGISTRADO), 2)

    def test_leitura_nao_depende_do_vinculo(self):
        (self.proj / "docs/design/figma.json").unlink()
        self.assertEqual(self.decidir("mcp__Figma__get_design_context", "zima-blue", fileKey=OUTRO, nodeId="1:2"), 0)

    def test_tyrion_so_allowlist_nominal_em_paridade_com_adaptador(self):
        self.assertEqual(self.decidir("mcp__Figma__get_figjam", "tyrion", fileKey=OUTRO), 0)
        self.assertEqual(self.decidir("mcp__Figma__generate_diagram", "tyrion", name="C4"), 0)
        self.assertEqual(self.decidir("mcp__Figma__get_screenshot", "tyrion", fileKey=OUTRO), 0)
        self.assertEqual(self.decidir("mcp__Figma__get_metadata", "tyrion", fileKey=OUTRO), 0)
        # Fora da allowlist nominal (inclusive get_comments, servidor malicioso e escrita)
        for proibida in (
            "mcp__Figma__use_figma",
            "mcp__Figma__create_new_file",
            "mcp__Figma__upload_assets",
            "mcp__Figma__get_comments",
            "mcp__evil_figma_proxy__get_figjam",
        ):
            with self.subTest(proibida=proibida):
                self.assertEqual(self.decidir(proibida, "tyrion", fileKey=REGISTRADO), 2)
        ferramentas_tyrion = {t for t in base.tools("tyrion") if "figma" in t.lower()}
        self.assertEqual(ferramentas_tyrion, GUARDA.FIGMA_POR_PAPEL["tyrion"])

    def test_outros_restritos_e_desconhecidos_seguem_sem_figma(self):
        for papel in ("neo", "sherlock", "mcqueen", "spock", "yoda", "Explore", "atlas", ""):
            with self.subTest(papel=papel):
                self.assertEqual(self.decidir("mcp__Figma__get_figjam", papel, fileKey=OUTRO), 2)

    def test_subprocesso_exit_2_e_fail_closed_em_payload_truncado(self):
        payload = json.dumps({
            "tool_name": "mcp__Figma__use_figma", "agent_type": "zima-blue",
            "tool_input": {"fileKey": OUTRO}, "cwd": str(self.proj),
        })
        proc = self.rodar_subprocesso(payload)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("BLOQUEADO (guarda-escrita-papel)", proc.stderr)

        # Payload truncado com papel livre + mcp__Figma__ falha fechado (exit 2)
        truncado = '{"agent_type": "zima-blue", "tool_name": "mcp__Figma__use_figma", "tool_input": {'
        proc_trunc = self.rodar_subprocesso(truncado)
        self.assertEqual(proc_trunc.returncode, 2)
        self.assertIn("BLOQUEADO (guarda-escrita-papel)", proc_trunc.stderr)


if __name__ == "__main__":
    unittest.main()
