"""Contrato de agents/templates/design/verificar-visual.py (RNF11, v1.9.0)."""
import contextlib
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RAIZ_PUCK = Path(__file__).resolve().parents[3]
DESIGN = RAIZ_PUCK / "agents" / "templates" / "design"
SCRIPT = DESIGN / "verificar-visual.py"
APLICADOR = RAIZ_PUCK / "agents" / "scripts" / "aplicar-template-projeto.py"


class VerificarVisualTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp.name) / "proj"
        self.design = self.raiz / "design"
        self.design.mkdir(parents=True)
        shutil.copy(DESIGN / "tokens.css", self.design / "tokens.css")

    def tearDown(self):
        self._tmp.cleanup()

    def escrever(self, rel, texto):
        p = self.raiz / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(texto, encoding="utf-8")
        return p

    def rodar(self, *args, raiz=None, script=SCRIPT):
        argv = [sys.executable, "-I", "-B", str(script), "--raiz", str(raiz or self.raiz),
                "--design", str(self.design), *args]
        return subprocess.run(argv, capture_output=True, text=True, timeout=60)

    def assertViolacao(self, r, trecho, linha=None):
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(trecho, r.stdout)
        if linha is not None:
            self.assertRegex(r.stdout, rf":{linha}: ")

    # Projeto limpo e cores

    def test_projeto_limpo_passa(self):
        self.escrever("web/app.css", ".a { color: var(--cor-texto); background: transparent; }\n"
                                     ".b { border-color: currentColor; font-family: var(--fonte-texto); }\n")
        r = self.rodar()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_hex_em_css_reprova_com_linha(self):
        self.escrever("web/app.css", ".a {\n  color: var(--cor-texto);\n  background: #ff0000;\n}\n")
        r = self.rodar()
        self.assertViolacao(r, "web/app.css:3: cor fora dos tokens", linha=3)
        self.assertIn("#ff0000", r.stdout)

    def test_funcoes_de_cor_reprovam(self):
        for valor in ("rgb(1 2 3)", "rgba(0,0,0,.5)", "hsl(10 20% 30%)", "hsla(1,2%,3%,1)",
                      "oklch(70% 0.1 200)", "oklab(50% 0.1 0.1)", "lch(50% 30 200)", "hwb(1 2% 3%)", "lab(50% 1 2)", "color(display-p3 1 0 0)", "#abc", "#abcd",
                      "#a1b2c3d4"):
            with self.subTest(valor=valor):
                self.escrever("web/app.css", f".a {{ color: {valor}; }}\n")
                self.assertViolacao(self.rodar(), "cor fora dos tokens")

    def test_custom_property_com_literal_fora_do_design_reprova(self):
        self.escrever("web/app.css", ":root { --minha-cor: #123456; }\n")
        self.assertViolacao(self.rodar(), "cor fora dos tokens")

    def test_seletor_id_nao_conta(self):
        self.escrever("web/app.css", "#abc { color: var(--cor-texto); }\n#fff-topo:hover { margin: 0; }\n"
                                     ".x:not(#add) { padding: 0 }\n")
        r = self.rodar()
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_fragmento_em_url_nao_conta(self):
        self.escrever("web/app.css", ".a { fill: url(#abc); mask: url('icone.svg#fff'); }\n")
        r = self.rodar()
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_comentario_nao_conta_e_linhas_preservadas(self):
        self.escrever("web/app.css", "/* antiga: #ff0000\n   rgb(1,2,3) */\n.a {\n  color: #00ff00;\n}\n")
        r = self.rodar()
        self.assertViolacao(r, "web/app.css:4:", linha=4)
        self.assertNotIn("ff0000", r.stdout)

    def test_scss_e_less_varridos(self):
        self.escrever("web/a.scss", ".a { color: #111; }\n")
        self.escrever("web/b.less", ".b { color: #222; }\n")
        r = self.rodar()
        self.assertViolacao(r, "web/a.scss:1:")
        self.assertIn("web/b.less:1:", r.stdout)

    # HTML

    def test_html_style_e_atributo_contam(self):
        self.escrever("web/index.html", "<html>\n<style>\n.a { color: #123; }\n</style>\n"
                                        "<p style=\"background: rgb(1 2 3)\">x</p>\n</html>\n")
        r = self.rodar()
        self.assertViolacao(r, "web/index.html:3:")
        self.assertIn("web/index.html:5:", r.stdout)

    def test_html_texto_e_entidade_nao_contam(self):
        self.escrever("web/index.html", "<p>Issue #123 e &#123; e cor #fff no texto</p>\n"
                                        "<a href=\"#abc\">x</a>\n<p style=\"color: var(--cor-texto)\">y</p>\n")
        r = self.rodar()
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_vue_e_svelte_style(self):
        self.escrever("web/A.vue", "<template><p>#123</p></template>\n<style scoped>\n.a { color: #456; }\n</style>\n")
        self.escrever("web/B.svelte", "<style>\n.b { font-family: Arial; }\n</style>\n")
        r = self.rodar()
        self.assertViolacao(r, "web/A.vue:3:")
        self.assertIn("web/B.svelte:2: fonte fora dos tokens", r.stdout)

    # Fontes

    def test_fonte_literal_reprova(self):
        self.escrever("web/app.css", ".a { font-family: \"Comic Sans MS\", cursive; }\n")
        self.assertViolacao(self.rodar(), "fonte fora dos tokens")

    def test_fonte_abreviada(self):
        self.escrever("web/a.css", ".a { font: 600 1rem/1.2 var(--fonte-texto); }\n.b { font: inherit; }\n"
                                   ".c { font-family: revert-layer; font-weight: 700; }\n")
        self.assertEqual(self.rodar().returncode, 0)
        self.escrever("web/b.css", ".d { font: 12px Arial; }\n")
        self.assertViolacao(self.rodar(), "web/b.css:1: fonte fora dos tokens")

    # Exceção e exclusões

    def test_marcador_permitir(self):
        self.escrever("web/app.css", ".a { color: #ff0000; } /* verificar-visual: permitir */\n")
        r = self.rodar()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("1 permitida", r.stdout)

    def test_pastas_excluidas(self):
        self.escrever("design/extra.css", ".a { color: #ff0000; }\n")
        self.escrever("node_modules/pkg/a.css", ".a { color: #ff0000; }\n")
        self.escrever(".oculta/a.css", ".a { color: #ff0000; }\n")
        for pasta in ("venv", "dist", "build", "vendor", "coverage"):
            self.escrever(f"{pasta}/a.css", ".a { color: #ff0000; }\n")
        self.escrever("web/a.css", ".a { color: var(--cor-texto); }\n")
        r = self.rodar()
        self.assertEqual(r.returncode, 0, r.stdout)

    @unittest.skipIf(os.name == "nt", "links simbólicos")
    def test_nao_segue_links(self):
        fora = Path(self._tmp.name) / "fora"
        fora.mkdir()
        (fora / "a.css").write_text(".a { color: #ff0000; }\n", encoding="utf-8")
        (self.raiz / "web").mkdir()
        os.symlink(fora, self.raiz / "web" / "link-pasta")
        os.symlink(fora / "a.css", self.raiz / "web" / "link.css")
        r = self.rodar()
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_arquivo_grande_pulado(self):
        self.escrever("web/grande.css", ".a { color: #ff0000; }\n" + "/*" + "x" * (2 * 1024 * 1024) + "*/\n")
        r = self.rodar()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("1 pulado", r.stdout)

    # Contraste

    def test_contraste_ruim_reprova(self):
        css = (self.design / "tokens.css").read_text(encoding="utf-8")
        inicio = css.index("--cor-texto:")
        fim = css.index(";", inicio)
        (self.design / "tokens.css").write_text(
            css[:inicio] + "--cor-texto: light-dark(#ffffff, #000000)" + css[fim:], encoding="utf-8")
        r = self.rodar()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("contraste", r.stdout.lower())
        self.assertEqual(self.rodar("--sem-contraste").returncode, 0)

    def test_token_ausente_no_contraste_reprova(self):
        css = (self.design / "tokens.css").read_text(encoding="utf-8")
        self.assertIn("--cor-borda-forte:", css)
        (self.design / "tokens.css").write_text(css.replace("--cor-borda-forte:", "--cor-borda-outra:"),
                                                encoding="utf-8")
        r = self.rodar()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("contraste: tema 1 claro: token --cor-borda-forte ausente", r.stdout)
        self.assertRegex(r.stdout, r"pares de contraste, [1-9]\d* falha\(s\)")
        self.assertEqual(self.rodar("--sem-contraste").returncode, 0)

    # Erros de uso

    def test_tokens_nao_utf8_sai_2_sem_traceback(self):
        bruto = (self.design / "tokens.css").read_bytes()
        (self.design / "tokens.css").write_bytes(b"\xff\xfe" + bruto)
        r = self.rodar()
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("erro: tokens.css", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_tokens_ausente_sai_2(self):
        (self.design / "tokens.css").unlink()
        self.assertEqual(self.rodar().returncode, 2)

    def test_tokens_sem_permissao_sai_2(self):
        spec = importlib.util.spec_from_file_location("verificar_visual_teste", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        tokens = self.design / "tokens.css"
        self.assertTrue(tokens.is_file())
        ler_texto = Path.read_text

        def negar_leitura_tokens(caminho, *args, **kwargs):
            if caminho == tokens:
                raise PermissionError("leitura negada")
            return ler_texto(caminho, *args, **kwargs)

        erro = io.StringIO()
        with mock.patch.object(Path, "read_text", negar_leitura_tokens), contextlib.redirect_stderr(erro):
            codigo = mod.main(["--raiz", str(self.raiz), "--design", str(self.design)])
        self.assertEqual(codigo, 2)
        self.assertIn("erro: tokens.css ilegível", erro.getvalue())
        self.assertIn("PermissionError", erro.getvalue())

    def test_falha_no_verificador_de_contraste_sai_2(self):
        script = self.design / SCRIPT.name
        shutil.copy(SCRIPT, script)
        casos = {
            "SyntaxError": "def verificar(\n",
            "RuntimeError": (
                "def ler_temas(css):\n    return css\n"
                "def verificar(temas):\n    raise RuntimeError('mensagem interna')\n"
            ),
        }
        for tipo, fonte in casos.items():
            with self.subTest(tipo=tipo):
                (self.design / "contraste.py").write_text(fonte, encoding="utf-8")
                r = self.rodar(script=script)
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertIn("erro: verificação de contraste", r.stderr)
                self.assertIn(tipo, r.stderr)
                self.assertNotIn("Traceback", r.stderr)
                self.assertNotIn("mensagem interna", r.stderr)
                self.assertEqual(self.rodar("--sem-contraste", script=script).returncode, 0)

    def test_raiz_inexistente_sai_2(self):
        self.assertEqual(self.rodar(raiz=self.raiz / "nao-existe").returncode, 2)

    # Saída

    def test_saida_sem_controle_nem_bidi(self):
        self.escrever("web/app‮.css", ".a { color: #ff0000; content: \"‮\u0085\x1b[31m\"; }\n")
        r = self.rodar()
        self.assertEqual(r.returncode, 1, r.stdout)
        for c in ("‮", "\u0085", "\x1b"):
            self.assertNotIn(c, r.stdout)

    def test_trecho_cortado_em_80_mostra_a_cor(self):
        valor = "var(--a), " * 15 + "#ff0000"
        self.escrever("web/app.css", f".a {{ box-shadow: {valor}; }}\n")
        r = self.rodar()
        self.assertEqual(r.returncode, 1, r.stdout)
        linha = next(l for l in r.stdout.splitlines() if "cor fora dos tokens" in l)
        trecho = linha.split("cor fora dos tokens: ", 1)[1]
        self.assertLessEqual(len(trecho), 80)
        self.assertIn("#ff0000", trecho)
        self.escrever("web/app.css", ".a { font-family: " + "Fonte, " * 30 + "serif; }\n")
        linha = next(l for l in self.rodar().stdout.splitlines() if "fonte fora" in l)
        trecho = linha.split("fonte fora dos tokens: ", 1)[1]
        self.assertEqual(len(trecho), 80)
        self.assertTrue(trecho.endswith("…"))

    # Limite de arquivos e padrões

    def test_limite_de_arquivos_sai_2(self):
        spec = importlib.util.spec_from_file_location("verificar_visual_teste", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.MAX_ARQUIVOS = 1
        self.escrever("web/a.css", ".a { margin: 0; }\n")
        self.escrever("web/b.css", ".b { margin: 0; }\n")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            rc = mod.main(["--raiz", str(self.raiz), "--design", str(self.design), "--sem-contraste"])
        self.assertEqual(rc, 2)
        self.assertIn("arquivos candidatos", err.getvalue())

    def test_raiz_padrao_e_o_diretorio_atual(self):
        self.escrever("web/app.css", ".a { color: #ff0000; }\n")
        r = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), "--design", str(self.design)],
                           capture_output=True, text=True, timeout=60, cwd=self.raiz)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("web/app.css:1:", r.stdout)

    # Correções do parecer r1 (N1–N4)

    def test_comentario_de_linha_em_scss_e_less(self):
        self.escrever("web/a.scss", "// antiga: #fff\n.a { color: var(--cor-texto); background: url(//cdn/x.png); }\n")
        self.escrever("web/b.less", ".b { margin: 0; } // cor: rgb(1 2 3)\n")
        r = self.rodar()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.escrever("web/c.css", "// cor: #fff;\n")  # em CSS puro, // não é comentário
        self.assertViolacao(self.rodar(), "web/c.css:1:")

    def test_url_com_barras_nao_esconde_violacao_em_scss(self):
        self.escrever("web/a.scss", ".a { background: url( //cdn/x.png); color: #f00; }\n")
        self.assertViolacao(self.rodar(), "web/a.scss:1:")

    def test_barras_coladas_a_valor_comentam_em_scss(self):
        self.escrever("web/a.scss", ".a { margin: 10px// #f00\n}\n")
        self.assertEqual(self.rodar().returncode, 0)

    def test_comentario_dentro_de_string_nao_esconde_violacao(self):
        self.escrever("web/app.css", ".a { content: \"/*\"; color: #ff0000; }\n.b { background: #00ff00; } /* fim */\n")
        r = self.rodar()
        self.assertViolacao(r, "web/app.css:1:")
        self.assertIn("web/app.css:2:", r.stdout)

    def test_marcador_na_linha_certa_com_form_feed(self):
        self.escrever("web/app.css", ".a { margin: 0; }\x0c /* verificar-visual: permitir */\n.b { color: #ff0000; }\n")
        self.assertViolacao(self.rodar(), "web/app.css:2:")

    def test_fonte_herdada_com_important(self):
        self.escrever("web/app.css", ".a { font: inherit !important; font-family: var(--fonte-mono) ! important; }\n")
        self.assertEqual(self.rodar().returncode, 0)

    # Integração com o aplicador

    def test_projeto_gerado_com_design_passa(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, "-B", str(APLICADOR), tmp, "--com-design"],
                           check=True, capture_output=True, text=True)
            script = Path(tmp) / "design" / "verificar-visual.py"
            self.assertTrue(script.exists())
            r = subprocess.run([sys.executable, "-I", "-B", str(script), "--raiz", tmp],
                               capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
