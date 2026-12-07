"""Testes das métricas de qualidade do template de CI (v1.9.0, fatia A).

Mecanismo do lizard falso (a implementação deve ser compatível com ele, sem gancho de teste):
- metricas-qualidade.py chama o lizard como subprocesso `[sys.executable, "-m", "lizard", ...]`, sem shell,
  herdando o ambiente (não usar `-I`, `-E` nem limpar PYTHONPATH no processo filho).
- Os testes põem na frente do PYTHONPATH uma pasta temporária com o pacote `lizard/` falso
  (`__init__.py` vazio e `__main__.py` abaixo). Só o falso lê as variáveis LIZARD_FALSO_*; o script real
  não conhece nenhuma delas.
- O falso distingue a chamada pelo argumento: `--csv` (complexidade) ou `-Eduplicate` (duplicação).
  Imprime em stdout o conteúdo do arquivo em LIZARD_FALSO_CSV / LIZARD_FALSO_DUP e sai com o código de
  LIZARD_FALSO_COD_CSV / LIZARD_FALSO_COD_DUP (padrão 0). Grava os argv recebidos (JSON por linha) em
  LIZARD_FALSO_REGISTRO.
- "Lizard ausente": LIZARD_FALSO_MODO=ausente faz o falso reproduzir o que o interpretador faz quando o
  módulo não existe: stderr "<python>: No module named lizard", stdout vazio e saída 1, nas duas chamadas.

Fixtures copiadas do formato medido do lizard 1.26.1 (ver .contexto/metricas-esqueleto-v1-9.md):
CSV sem cabeçalho `nloc,ccn,token,param,length,"nome@ini-fim@arquivo",arquivo,nome,assinatura,ini,fim`
e texto do -Eduplicate com blocos `Duplicate block:` e a linha `Total duplicate rate: N.NN%`.
"""
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
METRICAS_DIR = ROOT / "agents/templates/ci/metricas"
SCRIPT = METRICAS_DIR / "metricas-qualidade.py"
REQUISITOS = METRICAS_DIR / "requisitos-metricas.txt"
CI_YML = ROOT / "agents/templates/ci/ci.yml"
DEPENDABOT = ROOT / "agents/templates/ci/dependencias/dependabot.yml"
PY_TEST_REVIEW = ROOT / "agents/templates/ci/stacks/python/test-review.sh"
APLICADOR = ROOT / "agents/scripts/aplicar-template-projeto.py"

IGNORADOS = [".git", "node_modules", ".venv", "venv", "target", "build", "dist", "vendor", "__pycache__"]

LIZARD_FALSO = textwrap.dedent('''\
    import json
    import os
    import sys

    args = sys.argv[1:]
    registro = os.environ.get("LIZARD_FALSO_REGISTRO")
    if registro:
        with open(registro, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(args) + "\\n")
    if os.environ.get("LIZARD_FALSO_MODO") == "ausente":
        sys.stderr.write(sys.executable + ": No module named lizard\\n")
        sys.exit(1)
    if "--csv" in args:
        tipo = "CSV"
    elif "-Eduplicate" in args:
        tipo = "DUP"
    else:
        sys.stderr.write("lizard falso: chamada inesperada %r\\n" % (args,))
        sys.exit(3)
    caminho = os.environ.get("LIZARD_FALSO_" + tipo)
    if caminho:
        with open(caminho, encoding="utf-8") as fh:
            sys.stdout.write(fh.read())
    sys.exit(int(os.environ.get("LIZARD_FALSO_COD_" + tipo, "0")))
''')


def linha_csv(raiz, rel, nome, ccn, ini, fim):
    arq = f"{raiz}/{rel}"
    return f'{fim - ini + 1},{ccn},40,1,{fim - ini + 1},"{nome}@{ini}-{fim}@{arq}","{arq}","{nome}","{nome}( x )",{ini},{fim}\n'


def csv_padrao(raiz):
    # 7 funções; média 62/7 = 8.857 -> 8.9; máximo 20; top 5 com empate em CCN 12.
    return "".join([
        linha_csv(raiz, "src/b.py", "fnBravoCinco", 12, 5, 10),
        linha_csv(raiz, "src/a.py", "fnAlfaTrinta", 12, 30, 40),
        linha_csv(raiz, "src/a.py", "fnAlfaDez", 12, 10, 20),
        linha_csv(raiz, "web/app.js", "fnMaiorVinte", 20, 1, 50),
        linha_csv(raiz, "java/Main.java", "fnTres", 3, 7, 9),
        linha_csv(raiz, "src/c.py", "fnForaUm", 1, 1, 2),
        linha_csv(raiz, "src/c.py", "fnForaDois", 2, 4, 6),
    ])


def dup_padrao(raiz, taxa="12.36"):
    return (
        "Duplicates\n===================================\n"
        "Duplicate block:\n--------------------------\n"
        f"{raiz}/src/a.py:1 ~ 10\n{raiz}/src/b.py:1 ~ 10\n^^^^^^^^^^^^^^^^^^^^^^^^^^\n\n"
        "Duplicate block:\n--------------------------\n"
        f"{raiz}/web/app.js:3 ~ 15\n{raiz}/web/util.js:8 ~ 20\n^^^^^^^^^^^^^^^^^^^^^^^^^^\n\n"
        f"Total duplicate rate: {taxa}%\nTotal unique rate: {100 - float(taxa):.2f}%\n"
    )


COBERTURA = '<?xml version="1.0" ?>\n<coverage version="7.6" line-rate="{rate}" branch-rate="0" timestamp="1"><packages/></coverage>\n'

JACOCO = textwrap.dedent('''\
    <?xml version="1.0" encoding="UTF-8" standalone="yes"?><!DOCTYPE report PUBLIC "-//JACOCO//DTD Report 1.1//EN" "report.dtd"><report name="exemplo"><sessioninfo id="s" start="1" dump="2"/><package name="ex"><class name="ex/Main" sourcefilename="Main.java"><counter type="LINE" missed="1" covered="1"/></class><counter type="LINE" missed="1" covered="1"/></package><counter type="INSTRUCTION" missed="90" covered="10"/><counter type="LINE" missed="25" covered="75"/><counter type="METHOD" missed="0" covered="4"/></report>
''')


def valor(saida, rotulo):
    """Valor da linha `| rotulo | valor |` da tabela de métricas (None se a linha não existir)."""
    for linha in saida.splitlines():
        m = re.match(r"^\| (.+?) \| (.*) \|$", linha)
        if m and m.group(1) == rotulo:
            return m.group(2)
    return None


def linha_com(saida, rotulo):
    """Primeira linha que contém o rótulo (sem diferenciar maiúsculas)."""
    for linha in saida.splitlines():
        if rotulo.lower() in linha.lower():
            return linha
    return ""


class MetricasQualidadeScriptTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.raiz = base / "projeto"
        self.raiz.mkdir()
        self.falso = base / "falso"
        (self.falso / "lizard").mkdir(parents=True)
        (self.falso / "lizard/__init__.py").write_text("")
        (self.falso / "lizard/__main__.py").write_text(LIZARD_FALSO)
        self.csv = base / "saida.csv"
        self.dup = base / "saida-dup.txt"
        self.registro = base / "registro.jsonl"
        self.csv.write_text(csv_padrao(self.raiz))
        self.dup.write_text(dup_padrao(self.raiz))
        self.env_extra = {}

    def tearDown(self):
        self._tmp.cleanup()

    def rodar(self, *args, cwd=None, env_extra=None):
        self.assertTrue(SCRIPT.is_file(), f"implementação ausente: {SCRIPT}")
        env = {k: v for k, v in os.environ.items() if not k.startswith("LIZARD_FALSO_") and k != "GITHUB_STEP_SUMMARY"}
        env["PYTHONPATH"] = os.pathsep.join([str(self.falso)] + ([os.environ["PYTHONPATH"]] if os.environ.get("PYTHONPATH") else []))
        env.update({"LIZARD_FALSO_CSV": str(self.csv), "LIZARD_FALSO_DUP": str(self.dup),
                    "LIZARD_FALSO_REGISTRO": str(self.registro)})
        env.update(self.env_extra)
        env.update(env_extra or {})
        r = subprocess.run([sys.executable, "-B", str(SCRIPT), *args], capture_output=True, text=True,
                           cwd=cwd or str(self.raiz), env=env, timeout=60)
        self.assertNotIn("Traceback", r.stderr)
        return r

    # --- CLI ---------------------------------------------------------------------------------------
    def test_argumento_desconhecido_sai_2(self):
        self.assertEqual(self.rodar("--nao-existe").returncode, 2)

    def test_raiz_inexistente_sai_2(self):
        self.assertEqual(self.rodar("--raiz", str(self.raiz / "nao-existe")).returncode, 2)

    def test_raiz_padrao_e_diretorio_atual(self):
        (self.raiz / "coverage.xml").write_text(COBERTURA.format(rate="0.4"))
        r = self.rodar(cwd=str(self.raiz))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("40.0", linha_com(r.stdout, "cobertura"))

    # --- complexidade ------------------------------------------------------------------------------
    def test_complexidade_top5_desempate_media_e_maximo(self):
        r = self.rodar("--raiz", str(self.raiz))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        out = r.stdout
        ordem = ["fnMaiorVinte", "fnAlfaDez", "fnAlfaTrinta", "fnBravoCinco", "fnTres"]
        posicoes = [out.find(n) for n in ordem]
        self.assertTrue(all(p >= 0 for p in posicoes), out)
        self.assertEqual(posicoes, sorted(posicoes), out)
        self.assertNotIn("fnForaUm", out)
        self.assertNotIn("fnForaDois", out)
        self.assertIn("src/a.py:10", out)
        self.assertIn("web/app.js:1", out)
        self.assertNotIn(str(self.raiz), out)  # arquivos relativos à raiz
        self.assertEqual(valor(out, "CCN médio"), "8.9")
        self.assertEqual(valor(out, "CCN máximo"), "20")
        self.assertEqual(valor(out, "Funções analisadas"), "7")

    def test_chama_lizard_sem_shell_com_exclusoes_ancoradas_na_raiz(self):
        # Exclusões ancoradas na raiz absoluta (com glob.escape): nome de pasta acima da raiz não exclui nada.
        self.raiz = Path(self._tmp.name) / "build" / "a[b]" / "proj"
        self.raiz.mkdir(parents=True)
        self.rodar("--raiz", str(self.raiz))
        chamadas = [json.loads(l) for l in self.registro.read_text().splitlines()]
        self.assertEqual(sorted(c[0] for c in chamadas), ["--csv", "-Eduplicate"], chamadas)
        base = glob.escape(str(self.raiz))
        esperado = [a for d in IGNORADOS for a in ("-x", f"{base}/{d}/*", "-x", f"{base}/*/{d}/*")]
        for c in chamadas:
            self.assertEqual(c[1:], esperado + [str(self.raiz)], c)

    def test_modulo_lizard_plantado_na_raiz_nao_e_importado(self):
        marcador = Path(self._tmp.name) / "plantado-rodou"
        plantado = f"open({str(marcador)!r}, 'w').write('x')\nprint('1,99,1,1,1,\"x@1-1@x\",\"x\",\"plantado\",\"p()\",1,1')\n"
        (self.raiz / "lizard.py").write_text(plantado)
        (self.raiz / "lizard").mkdir()
        (self.raiz / "lizard/__init__.py").write_text("")
        (self.raiz / "lizard/__main__.py").write_text(plantado)
        r = self.rodar("--raiz", str(self.raiz), cwd=str(self.raiz))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(marcador.exists(), "módulo da raiz analisada foi importado no lugar do lizard")
        self.assertNotIn("plantado", r.stdout)
        self.assertEqual(valor(r.stdout, "CCN máximo"), "20")  # veio do falso do PYTHONPATH

    def test_complexidade_sem_funcoes(self):
        self.csv.write_text("")
        r = self.rodar("--raiz", str(self.raiz))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(valor(r.stdout, "Funções analisadas"), "0")
        self.assertEqual(valor(r.stdout, "CCN médio"), "-")
        self.assertEqual(valor(r.stdout, "CCN máximo"), "-")

    def test_complexidade_erros_ficam_indisponiveis_sem_numero_parcial(self):
        validas = csv_padrao(self.raiz).splitlines(keepends=True)
        casos = {
            "colunas": ("".join(validas[:3]) + "1,2,3,4,5,6,7,8,9,10\n" + "".join(validas[3:]), {}),
            "ccn": ("".join(validas[:3]) + linha_csv(self.raiz, "src/z.py", "fnZ", 1, 1, 2).replace(",1,40,", ",x,40,", 1) + "".join(validas[3:]), {}),
            "codigo2": ("".join(validas), {"LIZARD_FALSO_COD_CSV": "2"}),
            "codigo1_vazio": ("", {"LIZARD_FALSO_COD_CSV": "1"}),
        }
        for nome, (conteudo, extra) in casos.items():
            with self.subTest(nome):
                self.csv.write_text(conteudo)
                r = self.rodar("--raiz", str(self.raiz), env_extra=extra)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertTrue(valor(r.stdout, "Complexidade").startswith("indisponível ("), r.stdout)
                self.assertIsNone(valor(r.stdout, "Funções analisadas"))
                self.assertIsNone(valor(r.stdout, "CCN médio"))
                self.assertNotIn("fnMaiorVinte", r.stdout)
                self.assertEqual(valor(r.stdout, "Duplicação (taxa total)"), "12.4%")

    # --- duplicação --------------------------------------------------------------------------------
    def test_duplicacao_taxa_arredondada_e_blocos(self):
        r = self.rodar("--raiz", str(self.raiz))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("12.4", r.stdout)
        self.assertNotIn("12.36", r.stdout)
        self.assertEqual(valor(r.stdout, "Duplicação (taxa total)"), "12.4%")
        self.assertEqual(valor(r.stdout, "Blocos duplicados"), "2")

    def test_duplicacao_aceita_codigo_1_do_lizard(self):
        r = self.rodar("--raiz", str(self.raiz), env_extra={"LIZARD_FALSO_COD_DUP": "1"})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("12.4", r.stdout)
        self.assertNotIn("indisponível", r.stdout)

    def test_duplicacao_codigo_2_fica_indisponivel_e_sai_1(self):
        r = self.rodar("--raiz", str(self.raiz), env_extra={"LIZARD_FALSO_COD_DUP": "2"})
        self.assertEqual(r.returncode, 1)
        self.assertIn("indisponível", linha_com(r.stdout, "duplica"))
        self.assertNotIn("12.4", r.stdout)
        self.assertIn("fnMaiorVinte", r.stdout)  # as outras métricas seguem impressas

    def test_duplicacao_sem_linha_de_taxa_sai_1(self):
        self.dup.write_text(dup_padrao(self.raiz).replace("Total duplicate rate: 12.36%\n", ""))
        r = self.rodar("--raiz", str(self.raiz))
        self.assertEqual(r.returncode, 1)
        self.assertIn("indisponível", linha_com(r.stdout, "duplica"))
        self.assertIn("8.9", r.stdout)

    def test_lizard_ausente_sai_1_com_mensagem(self):
        r = self.rodar("--raiz", str(self.raiz), env_extra={"LIZARD_FALSO_MODO": "ausente"})
        self.assertEqual(r.returncode, 1)
        self.assertIn("lizard", (r.stdout + r.stderr).lower())
        self.assertEqual(valor(r.stdout, "Complexidade"), "indisponível (lizard ausente)")
        self.assertEqual(valor(r.stdout, "Duplicação (taxa total)"), "indisponível (lizard ausente)")
        self.assertEqual(valor(r.stdout, "Cobertura de linhas"), "sem relatório")

    # --- cobertura ---------------------------------------------------------------------------------
    def test_cobertura_lcov_pondera_linhas_e_preserva_precedencia_do_xml(self):
        (self.raiz / "coverage.lcov").write_text(
            "TN:\nSF:src/a.js\nDA:1,1\nLH:1\nLF:1\nend_of_record\n"
            "SF:src/b.js\nDA:1,1\nDA:2,0\nDA:3,0\nLH:1\nLF:3\nend_of_record\n",
            encoding="utf-8",
        )
        r = self.rodar()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(valor(r.stdout, "Cobertura de linhas"), "50.0% (coverage.lcov)")

        (self.raiz / "coverage.xml").write_text(COBERTURA.format(rate="0.7"), encoding="utf-8")
        r = self.rodar()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(valor(r.stdout, "Cobertura de linhas"), "70.0% (coverage.xml)")

    def test_cobertura_lcov_invalida_fica_indisponivel(self):
        for dados in (
            "",
            "SF:src/a.js\nLH:1\nLF:3\n",
            "SF:src/a.js\nLH:99\nLF:3\nend_of_record\n",
            "SF:src/a.js\nLH:1\nLH:2\nLF:3\nend_of_record\n",
            "SF:src/a.js\nLH:1\nLF:-3\nend_of_record\n",
        ):
            with self.subTest(dados=dados):
                (self.raiz / "coverage.lcov").write_text(dados, encoding="utf-8")
                r = self.rodar()
                self.assertEqual(r.returncode, 1)
                self.assertIn("indisponível", linha_com(r.stdout, "cobertura"))

    def test_cobertura_sem_relatorio_nao_e_erro(self):
        r = self.rodar("--raiz", str(self.raiz))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("sem relatório", linha_com(r.stdout, "cobertura"))

    def test_cobertura_coverage_xml(self):
        (self.raiz / "coverage.xml").write_text(COBERTURA.format(rate="0.8567"))
        r = self.rodar("--raiz", str(self.raiz))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("85.7", r.stdout)
        self.assertIn("coverage.xml", r.stdout)

    def test_cobertura_istanbul(self):
        (self.raiz / "coverage").mkdir()
        (self.raiz / "coverage/cobertura-coverage.xml").write_text(COBERTURA.format(rate="0.5"))
        r = self.rodar("--raiz", str(self.raiz))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("50.0", r.stdout)
        self.assertIn("coverage/cobertura-coverage.xml", r.stdout)

    def test_cobertura_precedencia(self):
        (self.raiz / "coverage.xml").write_text(COBERTURA.format(rate="0.8567"))
        (self.raiz / "coverage").mkdir()
        (self.raiz / "coverage/cobertura-coverage.xml").write_text(COBERTURA.format(rate="0.5"))
        (self.raiz / "target/site/jacoco").mkdir(parents=True)
        (self.raiz / "target/site/jacoco/jacoco.xml").write_text(JACOCO)
        r = self.rodar("--raiz", str(self.raiz))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(valor(r.stdout, "Cobertura de linhas"), "85.7% (coverage.xml)")
        self.assertNotIn("50.0", r.stdout)
        self.assertNotIn("75.0", r.stdout)

    def test_cobertura_jacoco_contador_line_do_report(self):
        (self.raiz / "target/site/jacoco").mkdir(parents=True)
        (self.raiz / "target/site/jacoco/jacoco.xml").write_text(JACOCO)
        r = self.rodar("--raiz", str(self.raiz))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(valor(r.stdout, "Cobertura de linhas"), "75.0% (target/site/jacoco/jacoco.xml)")
        self.assertNotIn("50.0", r.stdout)  # contador de pacote/classe não vale

    def test_cobertura_jacoco_sem_linhas_e_zero(self):
        (self.raiz / "target/site/jacoco").mkdir(parents=True)
        (self.raiz / "target/site/jacoco/jacoco.xml").write_text(JACOCO.replace('missed="25" covered="75"', 'missed="0" covered="0"'))
        r = self.rodar("--raiz", str(self.raiz))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(valor(r.stdout, "Cobertura de linhas"), "0.0% (target/site/jacoco/jacoco.xml)")

    def test_cobertura_xml_invalidos_ficam_indisponiveis(self):
        casos = {
            "coverage.xml": ['<coverage version="1"/>', '<coverage line-rate="1.5"/>', '<coverage line-rate="nan"/>',
                             '<report line-rate="0.9"/>'],
            "target/site/jacoco/jacoco.xml": ['<report name="x"><counter type="INSTRUCTION" missed="1" covered="9"/></report>',
                                              '<coverage line-rate="0.9"/>'],
        }
        for rel, conteudos in casos.items():
            for conteudo in conteudos:
                with self.subTest(rel=rel, xml=conteudo):
                    alvo = self.raiz / rel
                    alvo.parent.mkdir(parents=True, exist_ok=True)
                    alvo.write_text(conteudo)
                    r = self.rodar("--raiz", str(self.raiz))
                    self.assertEqual(r.returncode, 1, r.stdout)
                    self.assertTrue(valor(r.stdout, "Cobertura de linhas").startswith("indisponível ("), r.stdout)
                    alvo.unlink()

    def test_cobertura_link_simbolico_intermediario_indisponivel(self):
        fora = Path(self._tmp.name) / "fora-jacoco"
        (fora / "site/jacoco").mkdir(parents=True)
        (fora / "site/jacoco/jacoco.xml").write_text(JACOCO)
        (self.raiz / "target").symlink_to(fora, target_is_directory=True)
        r = self.rodar("--raiz", str(self.raiz))
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertTrue(valor(r.stdout, "Cobertura de linhas").startswith("indisponível ("), r.stdout)
        self.assertNotIn("75.0", r.stdout)

    def test_cobertura_nao_regular_indisponivel(self):
        (self.raiz / "coverage.xml").mkdir()
        r = self.rodar("--raiz", str(self.raiz))
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertTrue(valor(r.stdout, "Cobertura de linhas").startswith("indisponível ("), r.stdout)
        os.rmdir(self.raiz / "coverage.xml")
        os.mkfifo(self.raiz / "coverage.xml")  # sem lstat, o open travaria aqui
        r = self.rodar("--raiz", str(self.raiz))
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertTrue(valor(r.stdout, "Cobertura de linhas").startswith("indisponível ("), r.stdout)

    def test_celulas_neutralizam_markdown_html_e_controle(self):
        nome = "<img src=x onerror=1>[l](https://e)`*_\\" + "\x01\x1f" + "N" * 400
        self.csv.write_text(linha_csv(self.raiz, "src/a.py", nome, 30, 1, 2))
        r = self.rodar("--raiz", str(self.raiz))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        linha = next(l for l in r.stdout.splitlines() if l.startswith("| src/a.py:1 |"))
        celula = linha.split(" | ")[1]
        self.assertNotIn("<img", celula)
        self.assertIn("&lt;img", celula)
        for ch in "[]()`*_":
            self.assertIn("\\" + ch, celula)
            self.assertNotRegex(celula, r"(?<!\\)" + re.escape(ch))
        self.assertIn("\\\\", celula)
        self.assertNotRegex(celula, r"[\x00-\x1f]")
        self.assertLess(len(celula), 400)

    def test_cobertura_malformada_indisponivel(self):
        (self.raiz / "coverage.xml").write_text("<coverage line-rate='0.9'")
        r = self.rodar("--raiz", str(self.raiz))
        self.assertEqual(r.returncode, 1)
        self.assertIn("indisponível", linha_com(r.stdout, "cobertura"))
        self.assertNotIn("90.0", r.stdout)

    def test_cobertura_link_simbolico_indisponivel(self):
        real = Path(self._tmp.name) / "fora.xml"
        real.write_text(COBERTURA.format(rate="0.8567"))
        (self.raiz / "coverage.xml").symlink_to(real)
        r = self.rodar("--raiz", str(self.raiz))
        self.assertEqual(r.returncode, 1)
        self.assertIn("indisponível", linha_com(r.stdout, "cobertura"))
        self.assertNotIn("85.7", r.stdout)

    def test_cobertura_maior_que_50mb_indisponivel(self):
        grande = self.raiz / "coverage.xml"
        with open(grande, "w") as fh:
            fh.write(COBERTURA.format(rate="0.8567"))
        os.truncate(grande, 50 * 1024 * 1024 + 1)  # esparso: não ocupa disco
        r = self.rodar("--raiz", str(self.raiz))
        self.assertEqual(r.returncode, 1)
        self.assertIn("indisponível", linha_com(r.stdout, "cobertura"))
        self.assertNotIn("85.7", r.stdout)

    # --- resumo do job -----------------------------------------------------------------------------
    def test_step_summary_recebe_tabela(self):
        resumo = Path(self._tmp.name) / "resumo.md"
        resumo.write_text("anterior\n")
        r = self.rodar("--raiz", str(self.raiz), env_extra={"GITHUB_STEP_SUMMARY": str(resumo)})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        texto = resumo.read_text()
        self.assertTrue(texto.startswith("anterior\n"), texto)  # anexa, não sobrescreve
        self.assertRegex(texto, r"(?m)^\|.*\|\s*$")
        self.assertIn("fnMaiorVinte", texto)
        self.assertIn("12.4", texto)
        self.assertIn("|", r.stdout)


def jobs_do_workflow(texto):
    corpo = texto.split("\njobs:\n", 1)[1]
    partes = re.split(r"(?m)^  ([A-Za-z0-9_-]+):\s*$", corpo)
    return {partes[i]: partes[i + 1] for i in range(1, len(partes), 2)}


GATE_ATUAL = """    name: gate
    if: ${{ always() }}
    needs: [code-review, security-review, test-review, architecture-review]
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2
        with:
          persist-credentials: false
      - name: Exigir todos os checks
        env:
          NEEDS: ${{ toJSON(needs) }}
        run: python3 scripts/ci/verificar-gate.py code-review security-review test-review architecture-review"""


def carregar_script():
    import importlib.util
    spec = importlib.util.spec_from_file_location("metricas_qualidade", SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


CI_RAPIDA = ROOT / "agents/templates/ci/ci-rapida.yml"
PASSO_DEPS = "Dependências das métricas (só se alteradas)"


class NeutralizacaoEExclusoesTests(unittest.TestCase):
    """B2: Neo N1 (C1, formatação e bidi) e PJ 7 (padrões de exclusão casados com fnmatch)."""

    @classmethod
    def setUpClass(cls):
        cls.m = carregar_script()

    def test_celula_remove_c1_formatacao_e_bidi(self):
        faixas = [(0x80, 0x9F), (0x200B, 0x200F), (0x2028, 0x202E), (0x2066, 0x2069)]
        avulsos = [0x00AD, 0x061C, 0x2060, 0x2064, 0x206A, 0xFEFF, 0xFFF9, 0xFFFB, 0xE0001, 0xE0041, 0xE007F]
        pontos = [cp for ini, fim in faixas for cp in sorted({ini, ini + 1, (ini + fim) // 2, fim})] + avulsos
        for cp in pontos:
            with self.subTest(cp=hex(cp)):
                self.assertEqual(self.m._celula(f"a{chr(cp)}b"), "ab")

    def test_fonte_sem_caracteres_invisiveis_gravados(self):
        import unicodedata
        for n, linha in enumerate(SCRIPT.read_text(encoding="utf-8").splitlines(), 1):
            ocultos = [hex(ord(c)) for c in linha if unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp")]
            self.assertEqual(ocultos, [], f"linha {n}")

    def test_celula_preserva_texto_comum(self):
        for texto in ("ação", "函数", "🙂", "naïve", "x\u00a0y", "\u2010", "\u200a", "\u2027", "\u202f"):
            with self.subTest(texto=texto):
                self.assertEqual(self.m._celula(texto), texto)

    def test_exclusoes_casadas_com_fnmatch_em_raiz_com_build_e_colchetes(self):
        import fnmatch
        raiz = Path(tempfile.gettempdir()) / "build" / "a[b]" / "proj"
        args = self.m.exclusoes(raiz)
        padroes = [args[i + 1] for i in range(0, len(args), 2) if args[i] == "-x"]
        self.assertTrue(padroes)

        def excluido(rel):
            return any(fnmatch.fnmatch(f"{raiz}/{rel}", p) for p in padroes)

        for rel in ("src/q.py", "buildx/y.py", "src/distro/e.py"):
            self.assertFalse(excluido(rel), rel)
        for rel in ("build/z.py", "src/vendor/v.py", "node_modules/x/q.py"):
            self.assertTrue(excluido(rel), rel)


class ContratoTemplateTests(unittest.TestCase):
    def test_ci_rapida_instala_requisitos_metricas_quando_alterados(self):
        jobs = jobs_do_workflow(CI_RAPIDA.read_text(encoding="utf-8"))
        passos = re.split(r"(?m)^      - ", jobs["testes-e-segredos"])[1:]
        nomes = [re.match(r"name:\s*(.+)", p).group(1).strip() if p.startswith("name:") else "" for p in passos]
        self.assertIn(PASSO_DEPS, nomes)
        i = nomes.index(PASSO_DEPS)
        self.assertLess(i, nomes.index("Testes automatizados obrigatórios"))
        passo = passos[i]
        self.assertNotIn("continue-on-error", passo)
        self.assertNotIn("uses:", passo)
        self.assertRegex(passo, r"(?m)^\s+BASE:\s*\$\{\{ github\.event\.pull_request\.base\.sha \}\}\s*$")
        self.assertRegex(passo, r"(?m)^\s+HEAD:\s*\$\{\{ github\.event\.pull_request\.head\.sha \}\}\s*$")
        run = passo.split("run:", 1)[1]
        self.assertNotIn("${{", run)
        self.assertIn('git diff --name-only "$BASE...$HEAD" -- scripts/ci/requisitos-metricas.txt', run)
        self.assertIn("--require-hashes --only-binary :all: -r scripts/ci/requisitos-metricas.txt", run)
        self.assertIn('python3 -I -m venv "$RUNNER_TEMP/metricas-rapida"', run)
        self.assertIn('"$RUNNER_TEMP/metricas-rapida/bin/pip" install --require-hashes', run)
        self.assertIn('"$RUNNER_TEMP/metricas-rapida/bin/python" -I -m lizard --version', run)

    def rodar_passo_deps(self, base_valida, alterar_requisitos=False):
        """Executa o run: do passo com bash -e (shell padrão do runner) num repositório temporário.

        Com alterar_requisitos, o commit de HEAD muda requisitos-metricas.txt e um python3 falso
        no início do PATH imprime um marcador com os argumentos e sai 1: nada é baixado da rede.
        """
        import shutil
        bloco = CI_RAPIDA.read_text(encoding="utf-8").split(f"- name: {PASSO_DEPS}", 1)[1].split("\n      - ", 1)[0]
        corpo = bloco.split("run: |\n", 1)[1]
        script = "\n".join(l[10:] for l in corpo.splitlines() if l.startswith(" " * 10))
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "r"
            (repo / "scripts/ci").mkdir(parents=True)
            (repo / "scripts/ci/requisitos-metricas.txt").write_text("x\n")
            (repo / "a.txt").write_text("1")
            git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            subprocess.run([*git, "add", "."], cwd=repo, check=True)
            subprocess.run([*git, "commit", "-qm", "base"], cwd=repo, check=True)
            base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()
            (repo / "a.txt").write_text("2")
            if alterar_requisitos:
                (repo / "scripts/ci/requisitos-metricas.txt").write_text("y\n")
            subprocess.run([*git, "commit", "-qam", "head"], cwd=repo, check=True)
            head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()
            env = dict(os.environ, BASE=base if base_valida else "0" * 40, HEAD=head, RUNNER_TEMP=tmp)
            if alterar_requisitos:
                falsos = Path(tmp) / "bin-falso"
                falsos.mkdir()
                falso = falsos / "python3"
                falso.write_text('#!/bin/sh\necho "PYTHON3-FALSO $*"\nexit 1\n')
                falso.chmod(0o755)
                env["PATH"] = f"{falsos}{os.pathsep}{env.get('PATH', '')}"
            self.assertTrue(shutil.which("bash"))
            return subprocess.run(["bash", "-e", "-c", script], cwd=repo, env=env, capture_output=True, text=True, timeout=60)

    def test_passo_deps_inalterado_sai_0_sem_instalar(self):
        r = self.rodar_passo_deps(base_valida=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("requisitos-metricas.txt inalterado", r.stdout)

    def test_passo_deps_falha_do_git_diff_reprova(self):
        r = self.rodar_passo_deps(base_valida=False)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("inalterado", r.stdout)

    def test_passo_deps_alterado_cria_venv_isolado_e_falha_propaga(self):
        r = self.rodar_passo_deps(base_valida=True, alterar_requisitos=True)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("inalterado", r.stdout)
        self.assertIn("PYTHON3-FALSO -I -m venv ", r.stdout)
        self.assertTrue(r.stdout.rstrip().endswith("/metricas-rapida"), r.stdout)

    def test_dependabot_sem_divida_da_ci_rapida(self):
        self.assertNotIn("DÍVIDA", DEPENDABOT.read_text(encoding="utf-8"))

    def test_ci_yml_passo_de_metricas_no_test_review(self):
        jobs = jobs_do_workflow(CI_YML.read_text(encoding="utf-8"))
        self.assertEqual(set(jobs), {"code-review", "security-review", "test-review", "architecture-review", "gate"})
        self.assertEqual(jobs["gate"].strip("\n").rstrip(), GATE_ATUAL)
        passos = re.split(r"(?m)^      - ", jobs["test-review"])[1:]
        nomes = [re.match(r"name:\s*(.+)", p).group(1).strip() if p.startswith("name:") else "" for p in passos]
        self.assertIn("Métricas de qualidade (informativo)", nomes)
        i_met = nomes.index("Métricas de qualidade (informativo)")
        i_testes = nomes.index("Exigir testes do projeto")
        self.assertGreater(i_met, i_testes)
        passo = passos[i_met]
        self.assertRegex(passo, r"(?m)^\s+continue-on-error:\s*true\s*$")
        self.assertNotRegex(passo, r"(?m)^\s+if:")
        self.assertIn("--require-hashes", passo)
        self.assertIn("--only-binary :all:", passo)
        self.assertIn('python3 -I -m venv "$RUNNER_TEMP/metricas"', passo)
        self.assertRegex(passo, r"(?m)^\s+timeout-minutes:\s*40\s*$")
        self.assertIn('"$RUNNER_TEMP/metricas/bin/pip" install --require-hashes --only-binary :all: '
                      "-r scripts/ci/requisitos-metricas.txt", passo)
        self.assertIn('"$RUNNER_TEMP/metricas/bin/python" scripts/ci/metricas-qualidade.py', passo)
        self.assertIn('|| { echo "::warning::métricas de qualidade indisponíveis (ver log do passo)"; exit 1; }', passo)
        self.assertNotIn("uses:", passo)

    def test_requisitos_fixados_por_hash(self):
        self.assertTrue(REQUISITOS.is_file(), f"ausente: {REQUISITOS}")
        texto = REQUISITOS.read_text(encoding="utf-8")
        for linha in texto.splitlines():
            if linha.lstrip().startswith("#"):
                self.assertNotRegex(linha, r"(/home/|/tmp/|/mnt/|/Users/|[A-Za-z]:\\)", linha)
        logicas = [l.split("#", 1)[0].strip() for l in texto.replace("\\\n", " ").splitlines()]
        pacotes = [l for l in logicas if l]
        self.assertTrue(pacotes)
        nomes = {}
        for p in pacotes:
            m = re.match(r"^([A-Za-z0-9_.-]+)==(\S+)", p)
            self.assertIsNotNone(m, p)
            self.assertRegex(p, r"--hash=sha256:[0-9a-f]{64}", p)
            nomes[m.group(1).lower()] = m.group(2)
        self.assertEqual(nomes.get("lizard"), "1.26.1")
        self.assertIn("pathspec", nomes)
        self.assertIn("pygments", nomes)

    def test_dependabot_bloco_pip_ativo(self):
        linhas = DEPENDABOT.read_text(encoding="utf-8").splitlines()
        inicio = [i for i, l in enumerate(linhas) if re.match(r"^\s*- package-ecosystem:\s*pip\b", l)]
        self.assertTrue(inicio, "bloco pip ativo ausente")
        i = inicio[0]
        fim = next((j for j in range(i + 1, len(linhas)) if re.match(r"^\s*(#\s*)?- package-ecosystem:", linhas[j])), len(linhas))
        bloco = "\n".join(linhas[i:fim])
        self.assertRegex(bloco, r"(?m)^\s+directory:\s*/scripts/ci\s*$")
        self.assertRegex(bloco, r"(?m)^\s+target-branch:\s*dev\s*$")
        self.assertRegex(bloco, r"(?m)^\s+cooldown:\s*\n\s+default-days:\s*7\s*$")

    def test_python_test_review_gera_xml(self):
        texto = PY_TEST_REVIEW.read_text(encoding="utf-8")
        self.assertIn("--cov-report=term", texto)
        self.assertIn("--cov-report=xml", texto)


class AplicadorMetricasTests(unittest.TestCase):
    NOVOS = ["scripts/ci/metricas-qualidade.py", "scripts/ci/requisitos-metricas.txt"]

    def aplicar(self, destino, *extra):
        return subprocess.run([sys.executable, str(APLICADOR), str(destino), "--templates", str(ROOT / "agents/templates"),
                               "--versao", "v0.0.1", *extra], capture_output=True, text=True, check=True).stdout

    def test_dry_run_lista_arquivos_de_metricas(self):
        with tempfile.TemporaryDirectory() as tmp:
            saida = self.aplicar(tmp, "--dry-run")
            for rel in self.NOVOS:
                self.assertIn(f"+ {rel}", saida)

    def test_aplicacao_copia_arquivos_de_metricas(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.aplicar(tmp)
            self.assertEqual((Path(tmp) / self.NOVOS[0]).read_bytes(), SCRIPT.read_bytes())
            self.assertEqual((Path(tmp) / self.NOVOS[1]).read_bytes(), REQUISITOS.read_bytes())


if __name__ == "__main__":
    unittest.main()
