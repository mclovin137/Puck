"""verificar-arquitetura.py: regras de import entre camadas declaradas em docs/arquitetura/restricoes.json.

Contrato que a implementação segue (decisão do Yoda, v1.9.0 D5):
- CLI: `python3 -I agents/scripts/verificar-arquitetura.py --raiz <dir> [--se-existir] [--semear]`.
  O arquivo lido é sempre `<raiz>/docs/arquitetura/restricoes.json`.
- Saída 0 limpo; 1 violação (ou, em `--semear`, todas as regras detectaram a semente); 2 erro de entrada,
  limite estourado ou arquivo não analisável. Achado: `RA-001 <caminho>:<linha> importa <destino>`, com
  caminho relativo à raiz, separador `/`, linha a partir de 1 e texto passado por `repr`.
- Limites como constantes de módulo: `LIMITE_ARQUIVOS = 20_000`, `LIMITE_BYTES_ARQUIVO = 1024 * 1024` e
  `LIMITE_RESTRICOES = 256 * 1024`. Escolha para testar o limite de arquivos sem criar 20 000 arquivos: o
  teste carrega o módulo por importlib, troca `LIMITE_ARQUIVOS` com `mock.patch.object` e chama
  `main(argv) -> int` (devolve o código, sem `sys.exit`; `if __name__ == "__main__"` faz o `sys.exit`).
  Não há variável de ambiente para mudar limite: o script roda com `-I` na CI do consumidor.
"""

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "agents/scripts/verificar-arquitetura.py"
HLD = "docs/arquitetura/hld.md"
RESTRICOES = "docs/arquitetura/restricoes.json"


def regra(ident, de, nao, excecoes=(), fonte=HLD):
    return {"id": ident, "fonte": fonte, "de": list(de), "nao_importa": list(nao), "excecoes": list(excecoes)}


REGRA_PY = regra("RA-001", ["src/app/rest/**"], ["src/app/dao/**"])
REGRA_TS = regra("RA-002", ["web/rest/**"], ["web/dao/**"])
REGRA_JAVA = regra("RA-003", ["src/main/java/com/app/rest/**"], ["src/main/java/com/app/dao/**"])
RAIZES = {"python": ["src"], "java": ["src/main/java"]}


def fotografia(raiz):
    """Hash da listagem: caminho, tamanho, mtime e conteúdo de tudo sob a raiz."""
    soma = hashlib.sha256()
    for atual, pastas, arquivos in os.walk(raiz, followlinks=False):
        pastas.sort()
        for nome in sorted(arquivos + pastas):
            caminho = Path(atual) / nome
            info = caminho.lstat()
            soma.update(f"{caminho.relative_to(raiz)}|{info.st_size}|{info.st_mtime_ns}\n".encode())
            if caminho.is_file() and not caminho.is_symlink():
                soma.update(caminho.read_bytes())
    return soma.hexdigest()


class Base(unittest.TestCase):
    def setUp(self):
        # Sem o script, o Python sai com 2 e os casos que esperam 2 passariam por engano.
        self.assertTrue(SCRIPT.is_file(), f"script ausente: {SCRIPT}")
        temporario = tempfile.TemporaryDirectory()
        self.addCleanup(temporario.cleanup)
        self.tmp = Path(temporario.name).resolve()
        self.raiz = self.tmp / "proj"
        self.raiz.mkdir()

    def escrever(self, rel, conteudo=""):
        arquivo = self.raiz / rel
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(conteudo, bytes):
            arquivo.write_bytes(conteudo)
        else:
            arquivo.write_text(conteudo, encoding="utf-8")
        return arquivo

    def restricoes(self, regras, raizes=None, extra=None):
        ids = sorted({r["id"] for r in regras})
        self.escrever(HLD, "# HLD\n\n## Restrições verificáveis\n\n" + "".join(f"- {i}: fronteira.\n" for i in ids))
        dados = {"versao": 1, "regras": regras}
        if raizes is not None:
            dados["raizes"] = raizes
        dados.update(extra or {})
        self.escrever(RESTRICOES, json.dumps(dados, indent=1))

    def python(self, h="import os\n", excecoes=()):
        for rel in ("src/app/__init__.py", "src/app/rest/__init__.py", "src/app/dao/__init__.py"):
            self.escrever(rel)
        self.escrever("src/app/dao/x.py", "VALOR = 1\n")
        self.escrever("src/app/rest/h.py", h)
        self.restricoes([regra("RA-001", ["src/app/rest/**"], ["src/app/dao/**"], excecoes)], RAIZES)

    def typescript(self, h="import React from 'react';\n"):
        self.escrever("web/dao/x.ts", "export const a = 1;\n")
        self.escrever("web/dao/index.ts", "export const b = 2;\n")
        self.escrever("web/rest/irmao.ts", "export const c = 3;\n")
        self.escrever("web/rest/h.ts", h)
        self.restricoes([REGRA_TS])

    def java(self, h="import java.util.List;\n"):
        self.escrever("src/main/java/com/app/dao/Repo.java", "package com.app.dao;\npublic class Repo {}\n")
        self.escrever("src/main/java/com/app/rest/Outro.java", "package com.app.rest;\npublic class Outro {}\n")
        self.escrever("src/main/java/com/app/rest/H.java", "package com.app.rest;\n" + h + "public class H {}\n")
        self.restricoes([REGRA_JAVA], RAIZES)

    def rodar(self, *args, raiz=None):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), "--raiz", str(raiz or self.raiz), *args],
                              cwd=self.raiz, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)

    def codigo(self, esperado, *args):
        r = self.rodar(*args)
        self.assertEqual(r.returncode, esperado, r.stdout + r.stderr)
        return r


class PythonTest(Base):
    def test_import_absoluto_viola(self):
        self.python("import os\nimport app.dao.x\n")
        r = self.codigo(1)
        self.assertIn("RA-001", r.stdout)
        self.assertIn("src/app/rest/h.py:2", r.stdout)

    def test_from_absoluto_com_submodulo_viola(self):
        self.python("from app.dao import x\n")
        self.assertIn("src/app/rest/h.py:1", self.codigo(1).stdout)

    def test_import_relativo_viola(self):
        self.python("\nfrom ..dao import x\n")
        r = self.codigo(1)
        self.assertIn("RA-001", r.stdout)
        self.assertIn("src/app/rest/h.py:2", r.stdout)

    def test_arvore_limpa_stdlib_e_terceiros(self):
        self.python("import os\nimport json\nimport requests\nfrom django.db import models\n")
        self.assertEqual(self.codigo(0).stdout.count("RA-001"), 0)

    def test_pastas_ignoradas_nao_contam(self):
        self.python()
        for rel in ("src/app/rest/node_modules/v.py", "src/app/rest/.oculto/v.py", "src/app/rest/__pycache__/v.py",
                    "src/app/rest/venv/v.py", "src/app/rest/build/v.py"):
            self.escrever(rel, "import app.dao.x\n")
        self.codigo(0)


class TypescriptTest(Base):
    def test_import_multilinha_preserva_ordem_e_linhas(self):
        self.typescript("import { a }" + " " * 3000 + "from '../dao/x';\n"
                        "const b = require('../dao');\n"
                        "export { a }\n  from '../dao/x';\n")
        linhas = [linha for linha in self.codigo(1).stdout.splitlines() if linha.startswith("RA-002")]
        self.assertEqual(len(linhas), 3)
        for linha, numero in zip(linhas, (1, 2, 4)):
            self.assertIn(f"web/rest/h.ts:{numero} importa", linha)

    def test_formas_de_import_relativo_violam(self):
        for h in ("import { a } from '../dao/x';\n", "const a = require('../dao/x');\n",
                  "export * from '../dao/x';\n", "const m = await import('../dao/x');\n",
                  "import '../dao/x';\n", "import { b } from '../dao';\n"):
            with self.subTest(h=h):
                self.typescript("// cabeçalho\n" + h)
                r = self.codigo(1)
                self.assertIn("RA-002", r.stdout)
                self.assertIn("web/rest/h.ts:2", r.stdout)
                if h == "import { b } from '../dao';\n":
                    self.assertIn("web/dao/index.ts", r.stdout)

    def test_pacote_bare_e_irmao_nao_violam(self):
        self.typescript("import React from 'react';\nimport 'react';\nimport { c } from './irmao';\n"
                        "const d = require('lodash');\n")
        self.codigo(0)


class JavaTest(Base):
    def test_import_de_classe_e_curinga_violam(self):
        for h in ("import com.app.dao.Repo;\n", "import com.app.dao.*;\n",
                  "import static com.app.dao.Repo.CONSTANTE;\n"):
            with self.subTest(h=h):
                self.java(h)
                r = self.codigo(1)
                self.assertIn("RA-003", r.stdout)
                self.assertIn("src/main/java/com/app/rest/H.java:2", r.stdout)

    def test_import_externo_e_mesma_camada_nao_violam(self):
        self.java("import java.util.List;\nimport com.app.rest.Outro;\n")
        self.codigo(0)


class ExcecoesTest(Base):
    def test_excecao_por_caminho_exato_isenta(self):
        self.python("import app.dao.x\n", excecoes=["src/app/rest/h.py"])
        self.codigo(0)

    def test_excecao_obsoleta_e_achado(self):
        self.python("import os\n", excecoes=["src/app/rest/h.py"])
        r = self.codigo(1)
        self.assertIn("exceção obsoleta", r.stdout)
        self.assertIn("src/app/rest/h.py", r.stdout)


class SemearTest(Base):
    def duas_regras(self):
        self.python()
        self.typescript()
        self.restricoes([REGRA_PY, REGRA_TS], RAIZES)

    def test_duas_regras_detectadas_sem_escrever(self):
        self.duas_regras()
        antes = fotografia(self.raiz)
        r = self.codigo(1, "--semear")
        self.assertIn("RA-001 semeada: detectada", r.stdout)
        self.assertIn("RA-002 semeada: detectada", r.stdout)
        self.assertEqual(fotografia(self.raiz), antes)

    def test_nao_importa_sem_arquivo_e_erro(self):
        self.python()
        self.restricoes([REGRA_PY, regra("RA-002", ["src/app/rest/**"], ["src/app/nada/**"])], RAIZES)
        antes = fotografia(self.raiz)
        self.codigo(2, "--semear")
        self.assertEqual(fotografia(self.raiz), antes)

    def test_de_sem_arquivo_e_erro(self):
        self.python()
        self.restricoes([regra("RA-001", ["src/app/vazio/**"], ["src/app/dao/**"])], RAIZES)
        self.codigo(2, "--semear")

    def test_import_sintetizado_resolve_outro_arquivo(self):
        self.python()
        self.escrever("src/app/dao.py")
        self.restricoes([regra("RA-001", ["src/app/rest/h.py"], ["src/app/dao/__init__.py"])], RAIZES)
        antes = fotografia(self.raiz)
        r = self.codigo(0, "--semear")
        self.assertIn("RA-001 sem efeito", r.stdout)
        self.assertEqual(fotografia(self.raiz), antes)

    def test_import_nao_sintetizavel_e_erro(self):
        self.duas_regras()
        self.restricoes([regra("RA-001", ["web/rest/**"], ["src/app/dao/**"])], RAIZES)
        self.codigo(2, "--semear")


class EsquemaTest(Base):
    def test_glob_combina_diretorios_componentes_e_colchete_literal(self):
        self.python()
        self.escrever("src/app/rest/v2/abcdefgh[a].py", "import app.dao.x\n")
        glob = "src/**/rest/**/a*b*c*d*e*f*g*h*[?].py"
        self.restricoes([{**REGRA_PY, "de": [glob]}], RAIZES)
        self.assertIn("src/app/rest/v2/abcdefgh[a].py", self.codigo(1).stdout)

    def assert_erro(self, regras=None, raizes=RAIZES, extra=None, bruto=None):
        self.python()
        if bruto is not None:
            self.escrever(RESTRICOES, bruto)
        else:
            self.restricoes([REGRA_PY] if regras is None else regras, raizes, extra)
        self.codigo(2)

    def test_controle_valido(self):
        self.python()
        self.codigo(0)

    def test_chave_desconhecida(self):
        self.assert_erro(extra={"camadas": []})
        self.assert_erro(regras=[{**REGRA_PY, "ciclo": True}])
        self.assert_erro(extra={"raizes": {"python": ["src"], "kotlin": ["src"]}})

    def test_versao_diferente(self):
        self.assert_erro(extra={"versao": 2})

    def test_id_invalido_ou_repetido(self):
        for ident in ("RA-1", "ra-001", "RA-0001", "RA-00a", ""):
            with self.subTest(ident=ident):
                self.assert_erro(regras=[{**REGRA_PY, "id": ident}])
        self.assert_erro(regras=[REGRA_PY, {**REGRA_PY, "de": ["src/app/**"]}])

    def test_chave_json_duplicada(self):
        regras = json.dumps([REGRA_PY])
        self.assert_erro(bruto=f'{{"versao": 1, "versao": 1, "regras": {regras}}}')
        self.assert_erro(bruto='{"versao": 1, "regras": [{"id": "RA-001", "id": "RA-001", "fonte": "%s", '
                               '"de": ["src/app/rest/**"], "nao_importa": ["src/app/dao/**"], "excecoes": []}]}' % HLD)

    def test_glob_invalido(self):
        for glob in ("/src/app/rest/**", "src/../app/**", "src\\app\\rest\\**", ""):
            with self.subTest(glob=glob):
                self.assert_erro(regras=[{**REGRA_PY, "de": [glob]}])
                self.assert_erro(regras=[{**REGRA_PY, "nao_importa": [glob]}])

    def test_excecao_com_glob(self):
        self.assert_erro(regras=[{**REGRA_PY, "excecoes": ["src/app/rest/*.py"]}])

    def test_fonte_invalida(self):
        self.escrever("docs/arquitetura/outro.md", "# sem o identificador\n")
        self.escrever("docs/arquitetura/notas.txt", "RA-001\n")
        self.escrever("README.md", "RA-001\n")
        for fonte in ("docs/arquitetura/inexistente.md", "docs/arquitetura/outro.md",
                      "docs/arquitetura/notas.txt", "README.md", "docs/../README.md"):
            with self.subTest(fonte=fonte):
                self.assert_erro(regras=[{**REGRA_PY, "fonte": fonte}])

    def test_arquivo_acima_de_256_kb(self):
        self.python()
        texto = json.dumps({"versao": 1, "raizes": RAIZES, "regras": [REGRA_PY]})
        self.escrever(RESTRICOES, texto + " " * (256 * 1024))
        self.codigo(2)

    def test_restricoes_symlink(self):
        self.python()
        real = self.raiz / "docs/arquitetura/real.json"
        (self.raiz / RESTRICOES).rename(real)
        (self.raiz / RESTRICOES).symlink_to(real.name)
        self.codigo(2)
        self.codigo(2, "--se-existir")


class SegurancaTest(Base):
    def test_symlink_em_de_nao_e_seguido(self):
        self.python()
        fora = self.tmp / "fora.py"
        fora.write_text("import app.dao.x\n", encoding="utf-8")
        (self.raiz / "src/app/rest/link.py").symlink_to(fora)
        (self.raiz / "src/app/rest/pasta").symlink_to(self.tmp, target_is_directory=True)
        r = self.codigo(0)
        self.assertNotIn("link.py", r.stdout)
        self.assertNotIn("pasta", r.stdout)

    def test_arquivo_grande_em_de_e_erro(self):
        self.python()
        self.escrever("src/app/rest/grande.py", "#" + "x" * (1024 * 1024) + "\n")
        self.codigo(2)

    def test_sintaxe_invalida_em_de_e_erro(self):
        self.python()
        self.escrever("src/app/rest/ruim.py", "def (:\n")
        self.codigo(2)

    def test_utf8_invalido_em_de_e_erro(self):
        self.python()
        self.escrever("src/app/rest/latin.py", b"# \xe7\xe3o\nimport os\n")
        self.codigo(2)

    def test_codigo_do_projeto_nao_executa(self):
        self.python()
        self.escrever("src/app/rest/efeito.py", "open('sentinela', 'w').write('x')\nimport app.dao.x\n")
        self.escrever("src/app/rest/__init__.py", "open('sentinela', 'w').write('x')\n")
        r = self.codigo(1)
        self.assertIn("src/app/rest/efeito.py:2", r.stdout)
        self.assertEqual(list(self.raiz.rglob("sentinela")) + list(self.tmp.glob("sentinela")), [])

    def test_limite_de_arquivos(self):
        self.python()
        spec = importlib.util.spec_from_file_location("verificar_arquitetura", SCRIPT)
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        self.assertEqual(modulo.LIMITE_ARQUIVOS, 20_000)
        self.assertEqual(modulo.LIMITE_BYTES_ARQUIVO, 1024 * 1024)
        self.assertEqual(modulo.LIMITE_RESTRICOES, 256 * 1024)

        def chamar():
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return modulo.main(["--raiz", str(self.raiz)])

        with mock.patch.object(modulo, "LIMITE_ARQUIVOS", 1000):
            self.assertEqual(chamar(), 0)
        with mock.patch.object(modulo, "LIMITE_ARQUIVOS", 3):
            self.assertEqual(chamar(), 2)


class ModosTest(Base):
    def test_regra_sem_arquivos_correspondentes_e_erro(self):
        self.python()
        casos = (("de", ["src/app/ausente/**"]), ("nao_importa", ["src/app/ausente/**"]))
        for campo, globs in casos:
            with self.subTest(campo=campo):
                self.restricoes([{**REGRA_PY, campo: globs}], RAIZES)
                r = self.codigo(2)
                self.assertIn("RA-001", r.stderr)
                self.assertIn(campo, r.stderr)

    def test_se_existir_sem_restricoes(self):
        self.escrever("src/app/rest/h.py", "import app.dao.x\n")
        r = self.codigo(0, "--se-existir")
        self.assertIn("sem restrições declaradas", r.stdout)

    def test_sem_restricoes_e_sem_flag_e_erro(self):
        self.escrever("src/app/rest/h.py", "import app.dao.x\n")
        self.codigo(2)

    def test_se_existir_com_restricoes_verifica(self):
        self.python("import app.dao.x\n")
        self.assertIn("RA-001", self.codigo(1, "--se-existir").stdout)

    def test_raiz_inexistente_e_erro(self):
        r = self.rodar(raiz=self.tmp / "nao-existe")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)


class SaidaTest(Base):
    def test_caminho_com_quebra_e_comando_de_workflow_sai_escapado(self):
        self.python()
        self.escrever("src/app/rest/a\nb.py", "import app.dao.x\n")
        self.escrever("src/app/rest/x\n::error::y.py", "import app.dao.x\n")
        self.escrever("src/app/rest/::warning file=z::oi.py", "import app.dao.x\n")
        r = self.codigo(1)
        self.assertNotIn("a\nb.py", r.stdout)
        self.assertIn("a\\nb.py", r.stdout)
        linhas = r.stdout.splitlines()
        self.assertFalse([x for x in linhas if x.lstrip().startswith("::")], r.stdout)
        self.assertEqual(sum("RA-001" in x for x in linhas), 3, r.stdout)


class TemplateTest(Base):
    def test_ci_distingue_configuracao_ausente_de_removida(self):
        workflow = (ROOT / "agents/templates/ci/ci-rapida.yml").read_text(encoding="utf-8")
        etapa = workflow.split("      - name: Fronteiras de arquitetura\n", 1)[1]
        proxima = etapa.split("\n      - name: ", 1)[0]
        comando = textwrap.dedent(proxima.split("        run: |\n", 1)[1])

        def git(*args):
            return subprocess.run(["git", *args], cwd=self.raiz, check=True,
                                  capture_output=True, text=True).stdout.strip()

        def verificar(base, esperado):
            r = subprocess.run(["bash", "-e", "-c", comando], cwd=self.raiz,
                               env={**os.environ, "BASE": base}, capture_output=True, text=True, timeout=10)
            self.assertEqual(r.returncode, esperado, r.stdout + r.stderr)
            return r

        git("init", "-q")
        base_sem_configuracao = git("write-tree")
        self.escrever("scripts/ci/verificar-arquitetura.py", SCRIPT.read_bytes())
        self.assertIn("sem restrições declaradas", verificar(base_sem_configuracao, 0).stdout)

        self.python("import app.dao.x\n")
        git("add", "--", RESTRICOES)
        base_com_configuracao = git("write-tree")
        self.assertIn("RA-001", verificar(base_sem_configuracao, 1).stdout)
        self.assertIn("RA-001", verificar(base_com_configuracao, 1).stdout)

        (self.raiz / RESTRICOES).unlink()
        self.assertIn(RESTRICOES, verificar(base_com_configuracao, 2).stderr)


if __name__ == "__main__":
    unittest.main()
