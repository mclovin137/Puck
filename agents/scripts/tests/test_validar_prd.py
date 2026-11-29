import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


AGENTS = Path(__file__).resolve().parents[2]
SCRIPT = AGENTS / "scripts" / "validar-prd.py"
MOLDE = AGENTS / "skills" / "gerar-prd" / "references" / "template.md"
ALVO = "docs/prd/cadastro.md"
LIMITE = 256 * 1024

PRD = """# PRD: Puck cadastro
Versão: 1 | Data de emissão: 2026-11-28 | Responsável: Ana

## Resumo
Cadastro de projetos.

## Escopo
- Incluso: cadastro
- Fora de escopo: importação em lote

## Requisitos funcionais
### RF-001 Cadastrar
O usuário cadastra um projeto.
- Prioridade: alta

### RF-002 Listar
O usuário lista projetos.
Prioridade: média

## Requisitos não funcionais
### RNF-001 Latência
Meta: p95 abaixo de 300 ms

## Critérios de aceitação
- [ ] Projeto cadastrado aparece na lista
"""

SECAO_RNF = "## Requisitos não funcionais\n### RNF-001 Latência\nMeta: p95 abaixo de 300 ms\n"


def linha(texto, trecho, ocorrencia=1):
    achadas = [n for n, atual in enumerate(texto.split("\n"), 1) if trecho in atual]
    return achadas[ocorrencia - 1]


def trocar(antigo, novo, base=PRD):
    if antigo not in base:
        raise AssertionError(f"fixture sem o trecho: {antigo!r}")
    return base.replace(antigo, novo, 1)


class Base(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.temp = Path(pasta.name)
        self.raiz = self.temp / "projeto"
        (self.raiz / "docs" / "prd").mkdir(parents=True)

    def gravar(self, conteudo, relativo=ALVO):
        destino = self.raiz / relativo
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(conteudo if isinstance(conteudo, bytes) else conteudo.encode("utf-8"))
        return destino

    def rodar(self, *args, cwd=None):
        # Sem esta checagem o "python não abriu o arquivo" (saída 2) passaria por erro de entrada.
        self.assertTrue(SCRIPT.is_file(), f"script ausente: {SCRIPT}")
        saida = subprocess.run([sys.executable, "-B", str(SCRIPT), *args], capture_output=True,
                               text=True, cwd=cwd or self.temp, timeout=30)
        self.assertNotIn("Traceback", saida.stderr)
        return saida

    def cli(self, *extra, alvo=ALVO):
        return self.rodar("--raiz", str(self.raiz), *extra, alvo)

    def aceita(self, conteudo):
        self.gravar(conteudo)
        saida = self.cli()
        self.assertEqual(saida.returncode, 0, saida.stdout + saida.stderr)

    def reprova(self, conteudo, na_linha=None):
        """Saída 1, achados no formato do contrato (texto e JSON); devolve os erros do JSON."""
        self.gravar(conteudo)
        texto = self.cli()
        self.assertEqual(texto.returncode, 1, texto.stdout + texto.stderr)
        achados = re.findall(rf"^{re.escape(ALVO)}:(\d+): \S.*$", texto.stdout, re.M)
        self.assertTrue(achados, texto.stdout)
        saida = self.cli("--json")
        self.assertEqual(saida.returncode, 1, saida.stdout + saida.stderr)
        dados = json.loads(saida.stdout)
        self.assertEqual(set(dados), {"valido", "erros"})
        self.assertIs(dados["valido"], False)
        self.assertTrue(dados["erros"])
        for erro in dados["erros"]:
            self.assertEqual(set(erro), {"arquivo", "linha", "regra", "mensagem"})
            self.assertEqual(erro["arquivo"], ALVO)
            self.assertIs(type(erro["linha"]), int)
            self.assertGreaterEqual(erro["linha"], 1)
            self.assertTrue(erro["regra"])
            self.assertTrue(erro["mensagem"])
        if na_linha is not None:
            self.assertIn(na_linha, [e["linha"] for e in dados["erros"]], dados)
            self.assertIn(str(na_linha), achados, texto.stdout)
        return dados["erros"]

    def erro_de_entrada(self, alvo=ALVO):
        texto = self.cli(alvo=alvo)
        self.assertEqual(texto.returncode, 2, texto.stdout + texto.stderr)
        saida = self.cli("--json", alvo=alvo)
        self.assertEqual(saida.returncode, 2, saida.stdout + saida.stderr)
        dados = json.loads(saida.stdout)
        self.assertEqual(set(dados), {"valido", "erros"})
        self.assertIs(dados["valido"], False)
        self.assertEqual([(e["linha"], e["regra"]) for e in dados["erros"]], [(0, "entrada")])


class ContratoCliTest(Base):
    def test_prd_valido_em_texto_e_json_sem_gravar_nada(self):
        self.gravar(PRD)
        antes = sorted((str(p), p.stat().st_mtime_ns) for p in self.temp.rglob("*"))
        self.assertEqual(self.cli().returncode, 0)
        saida = self.cli("--json")
        self.assertEqual(saida.returncode, 0, saida.stderr)
        self.assertEqual(json.loads(saida.stdout), {"valido": True, "erros": []})
        self.assertEqual(sorted((str(p), p.stat().st_mtime_ns) for p in self.temp.rglob("*")), antes)

    def test_raiz_padrao_e_o_diretorio_atual(self):
        self.gravar(PRD)
        self.assertEqual(self.rodar(ALVO, cwd=self.raiz).returncode, 0)

    def test_argumentos_invalidos_so_em_stderr(self):
        self.gravar(PRD)
        for args in ((), ("--json",), ("--desconhecido", ALVO), (ALVO, "outro.md"), ("--js", ALVO)):
            with self.subTest(args=args):
                saida = self.rodar(*args, cwd=self.raiz)
                self.assertEqual(saida.returncode, 2)
                self.assertEqual(saida.stdout, "")
                self.assertTrue(saida.stderr)

    def test_arquivo_ausente_diretorio_e_caminho_fora_da_raiz(self):
        self.gravar(PRD)
        (self.temp / "x").write_text(PRD, encoding="utf-8")
        for alvo in ("docs/prd/ausente.md", "docs/prd", "../x", "docs/../../x",
                     str(self.raiz / ALVO), str(self.temp / "x")):
            with self.subTest(alvo=alvo):
                self.erro_de_entrada(alvo)

    def test_raiz_inexistente(self):
        saida = self.rodar("--raiz", str(self.temp / "nada"), ALVO)
        self.assertEqual(saida.returncode, 2)

    def test_symlink_na_folha_e_no_diretorio(self):
        self.gravar(PRD)
        (self.raiz / "link.md").symlink_to(self.raiz / ALVO)
        (self.raiz / "atalho").symlink_to(self.raiz / "docs", target_is_directory=True)
        for alvo in ("link.md", "atalho/prd/cadastro.md"):
            with self.subTest(alvo=alvo):
                self.erro_de_entrada(alvo)

    def test_limite_de_256_kib(self):
        base = PRD.encode("utf-8")
        self.aceita(base + b"\n" * (LIMITE - len(base)))
        for tamanho in (LIMITE + 1, 257 * 1024):
            with self.subTest(tamanho=tamanho):
                self.gravar(base + b"\n" * (tamanho - len(base)))
                self.erro_de_entrada()

    def test_utf8_invalido(self):
        self.gravar(PRD.encode("utf-8") + b"\xff\xfe\n")
        self.erro_de_entrada()

    def test_trechos_sao_truncados_e_sem_controle(self):
        ruim = "urgente\x1b[31m\x07" + "z" * 5000
        erros = self.reprova(trocar("Prioridade: alta", "Prioridade: " + ruim))
        for erro in erros:
            self.assertLess(len(erro["mensagem"]), 500)
            self.assertNotRegex(erro["mensagem"], r"[\x00-\x1f\x7f]")
        saida = self.cli()
        self.assertNotIn("\x1b", saida.stdout + saida.stderr)
        self.assertNotIn("z" * 600, saida.stdout + saida.stderr)


class LeituraTest(Base):
    def test_bom_e_crlf(self):
        self.aceita(b"\xef\xbb\xbf" + PRD.replace("\n", "\r\n").encode("utf-8"))

    def test_cercas_e_comentarios_sao_ignorados(self):
        ruido = "### RF-1 quebrado\n### RF-001 repetido\n## Resumo\nData de emissão: 2020-01-01\n"
        for abre, fecha in (("```markdown", "```"), ("~~~", "~~~"), ("<!--", "-->"),
                            ("```\n<!--", "```")):
            with self.subTest(abre=abre):
                self.aceita(trocar("## Escopo", f"{abre}\n{ruido}{fecha}\n\n## Escopo"))

    def test_comentario_em_codigo_inline_nao_abre(self):
        self.aceita(trocar("Cadastro de projetos.", "Cadastro com `<!--` no texto."))

    def test_conteudo_ignorado_nao_satisfaz_regra(self):
        casos = {
            "rnf_em_comentario": trocar("Meta: p95 abaixo de 300 ms",
                                        "<!--\nMeta: p95 abaixo de 300 ms\n-->"),
            "resumo_em_cerca": trocar("## Resumo\nCadastro de projetos.",
                                      "```\n## Resumo\nCadastro de projetos.\n```"),
            "escopo_em_comentario": trocar("- Fora de escopo: importação em lote",
                                           "<!-- Fora de escopo: importação em lote -->"),
        }
        for nome, conteudo in casos.items():
            with self.subTest(nome):
                self.reprova(conteudo)

    def test_sem_fechamento_reprova(self):
        for abre in ("```", "~~~", "<!--"):
            with self.subTest(abre=abre):
                self.reprova(PRD + f"\n{abre}\nsolto\n")

    def test_numeracao_mantida_depois_de_trechos_ignorados(self):
        conteudo = trocar("## Escopo", "```\na\nb\n```\n<!--\nc\n-->\n\n## Escopo")
        conteudo = trocar("Prioridade: alta", "Prioridade: urgente", conteudo)
        self.reprova(conteudo, linha(conteudo, "Prioridade: urgente"))

    def test_setext_nao_e_cabecalho(self):
        self.reprova(trocar("## Resumo", "Resumo\n------"), 1)


class SecoesTest(Base):
    def test_cabecalho_ignora_caixa_acento_pontuacao_e_cerquilha(self):
        conteudo = trocar("## Resumo", "## RESUMO: ##")
        conteudo = trocar("## Critérios de aceitação", "## criterios de aceitacao.", conteudo)
        conteudo = trocar("## Requisitos não funcionais",
                          "## Requisitos não funcionais <!-- os que se aplicam -->", conteudo)
        self.aceita(conteudo)

    def test_extras_e_ordem_livres(self):
        sem_rnf = trocar(SECAO_RNF + "\n", "")
        conteudo = trocar("## Resumo", SECAO_RNF + "\n## Anexos\nqualquer coisa\n\n## Resumo", sem_rnf)
        self.aceita(conteudo)

    def test_cabecalho_e_comparado_inteiro(self):
        self.reprova(trocar("## Resumo", "## Resumo executivo"), 1)

    def test_secao_obrigatoria_ausente_aponta_linha_1(self):
        for nome in ("Resumo", "Escopo", "Requisitos funcionais", "Requisitos não funcionais",
                     "Critérios de aceitação"):
            with self.subTest(secao=nome):
                self.reprova(trocar(f"## {nome}\n", "## Outra coisa\n"), 1)

    def test_secao_obrigatoria_duplicada(self):
        self.reprova(PRD + "\n## Resumo\nOutro.\n")

    def test_secao_obrigatoria_vazia(self):
        for antigo, novo in (("Cadastro de projetos.\n", ""),
                             ("Cadastro de projetos.", "<!-- a preencher -->")):
            with self.subTest(novo=novo):
                self.reprova(trocar(antigo, novo))


class CamposTest(Base):
    DATA = "Data de emissão: 2026-11-28"

    def test_data_em_linha_propria_ou_item(self):
        cabecalho = f"Versão: 1 | {self.DATA} | Responsável: Ana"
        for novo in (self.DATA, "- " + self.DATA):
            with self.subTest(novo=novo):
                self.aceita(trocar(cabecalho, novo))

    def test_data_invalida(self):
        for valor in ("2026-02-30", "28/11/2026", "20261128", "<AAAA-MM-DD>", ""):
            with self.subTest(valor=valor):
                self.reprova(trocar(self.DATA, "Data de emissão: " + valor))

    def test_data_ausente_duplicada_ou_depois_da_primeira_secao(self):
        self.reprova(trocar(self.DATA, "Data: 2026-11-28"), 1)
        self.reprova(trocar("## Resumo", self.DATA + "\n\n## Resumo"))
        sem = trocar(f" {self.DATA} |", "")
        self.reprova(trocar("Cadastro de projetos.", self.DATA, sem))

    def test_fora_de_escopo(self):
        item = "- Fora de escopo: importação em lote"
        self.aceita(trocar(item, "Fora de escopo: importação em lote"))
        for novo in ("- Incluso: outro", "- Fora de escopo:", "- Fora de escopo:\n  importação"):
            with self.subTest(novo=novo):
                self.reprova(trocar(item, novo))
        fora = trocar(item + "\n", "")
        self.reprova(trocar("Cadastro de projetos.", "Cadastro.\n" + item, fora))

    def test_sem_requisito_funcional(self):
        inicio = PRD.index("### RF-001")
        fim = PRD.index("## Requisitos não funcionais")
        self.reprova(PRD[:inicio] + "Nenhum ainda.\n\n" + PRD[fim:])

    def test_cabecalho_de_rf_malformado(self):
        for novo in ("### RF-1 Listar", "### RF-0002 Listar", "### RF002 Listar", "### rf 002",
                     "### RF-002"):
            with self.subTest(novo=novo):
                conteudo = trocar("### RF-002 Listar", novo)
                self.reprova(conteudo)

    def test_rf_repetido_aponta_a_segunda_ocorrencia(self):
        conteudo = trocar("### RF-002 Listar", "### RF-001 Listar")
        self.reprova(conteudo, linha(conteudo, "### RF-001", 2))

    def test_rnf_repetido(self):
        conteudo = trocar("Meta: p95 abaixo de 300 ms",
                          "Meta: p95 abaixo de 300 ms\n### RNF-001 Outra\nMeta: 99 por cento")
        self.reprova(conteudo, linha(conteudo, "### RNF-001", 2))

    def test_requisito_fora_da_propria_secao(self):
        for novo in ("### RF-003 Solto\nPrioridade: baixa", "### RNF-002 Solto\nMeta: 1 s"):
            with self.subTest(novo=novo):
                conteudo = trocar("## Escopo", "## Escopo\n" + novo)
                self.reprova(conteudo, linha(conteudo, "Solto"))

    def test_prioridades_aceitas(self):
        for valor in ("alta", "média", "baixa"):
            with self.subTest(valor=valor):
                self.aceita(trocar("Prioridade: alta", "Prioridade: " + valor))

    def test_prioridade_invalida_aponta_a_linha(self):
        for valor in ("urgente", "alta|média|baixa", ""):
            with self.subTest(valor=valor):
                conteudo = trocar("- Prioridade: alta", "- Prioridade: " + valor)
                self.reprova(conteudo, linha(conteudo, "- Prioridade:"))

    def test_exatamente_uma_prioridade_por_rf(self):
        self.reprova(trocar("- Prioridade: alta\n", ""))
        self.reprova(trocar("- Prioridade: alta", "- Prioridade: alta\n- Prioridade: baixa"))

    def test_meta_precisa_de_numero_e_sem_lacuna(self):
        for valor in ("rápido", "", "LACUNA (300 ms?)", "300 ms TBD", "TBD"):
            with self.subTest(valor=valor):
                conteudo = trocar("Meta: p95 abaixo de 300 ms", "Meta: " + valor)
                self.reprova(conteudo, linha(conteudo, "Meta:"))

    def test_exatamente_uma_meta_por_rnf(self):
        meta = "Meta: p95 abaixo de 300 ms"
        self.reprova(trocar(meta, "Descrição sem meta."))
        self.reprova(trocar(meta, meta + "\nMeta: 1 s"))

    def test_rnf_nao_se_aplica_exige_motivo(self):
        def com(corpo):
            return trocar(SECAO_RNF, f"## Requisitos não funcionais\n{corpo}\n")

        self.aceita(com("não se aplica: mudança só de texto"))
        self.aceita(com("- não se aplica: mudança só de texto"))
        for corpo in ("não se aplica", "não se aplica:", "Nenhum.", ""):
            with self.subTest(corpo=corpo):
                self.reprova(com(corpo))

    def test_criterios_exigem_item_de_lista(self):
        item = "- [ ] Projeto cadastrado aparece na lista"
        self.aceita(trocar(item, "- Projeto cadastrado aparece na lista"))
        self.reprova(trocar(item, "Projeto cadastrado aparece na lista."))


class RecuoEComentarioTest(Base):
    RUIM = "### RF-003 Sem prioridade\n"

    def test_cerca_recuada_4_nao_fecha(self):
        self.reprova("```\n    ```\n" + PRD + "```\n    ```\n")

    def test_cerca_recuada_4_ou_tab_nao_abre(self):
        for recuo in ("    ", "\t", "  \t"):
            with self.subTest(recuo=recuo):
                cerca = recuo + "```\n"
                self.reprova(trocar("## Requisitos não funcionais",
                                    f"\n{cerca}{self.RUIM}{cerca}\n## Requisitos não funcionais"))

    def test_cerca_recuada_ate_3_em_lista_continua_valendo(self):
        for recuo in ("  ", "   "):
            with self.subTest(recuo=recuo):
                bloco = f"- exemplo:\n{recuo}```\n{recuo}### RF-9 exemplo\n{recuo}```"
                self.aceita(trocar("O usuário lista projetos.", bloco))

    def test_cerca_recuada_com_conteudo_menos_recuado(self):
        self.reprova(trocar("## Requisitos não funcionais",
                            f"- x\n  ```\n{self.RUIM}```\n## Requisitos não funcionais"))

    def test_linha_recuada_nao_define_cabecalho_nem_campo(self):
        casos = {
            "secao": trocar("## Resumo", "    ## Resumo"),
            "data": trocar("Versão: 1 |", "    Versão: 1 |"),
            "fora": trocar("- Fora de escopo", "    - Fora de escopo"),
            "prioridade": trocar("- Prioridade: alta", "    Prioridade: alta"),
            "meta": trocar("Meta: p95", "\tMeta: p95"),
            "nao_se_aplica": trocar(SECAO_RNF, "## Requisitos não funcionais\n    não se aplica: x\n"),
            "criterio": trocar("- [ ] Projeto", "    - [ ] Projeto"),
            "requisito": trocar("### RF-002 Listar", "    ### RF-002 Listar"),
        }
        for nome, conteudo in casos.items():
            with self.subTest(nome):
                self.reprova(conteudo)

    def test_subitens_legitimos_continuam_aceitos(self):
        conteudo = trocar("O usuário cadastra um projeto.",
                          "1. Fluxo principal:\n    - abrir o formulário\n        - salvar")
        conteudo = trocar("lista\n", "lista\n    - detalhe do critério\n", conteudo)
        self.aceita(trocar("- Prioridade: média" if "- Prioridade: média" in conteudo
                           else "Prioridade: média", "  - Prioridade: média", conteudo))

    def test_comentario_curto_nao_oculta_o_resto(self):
        for curto in ("<!-->", "<!--->"):
            with self.subTest(curto=curto):
                self.reprova(trocar("## Requisitos não funcionais",
                                    f"{curto}\n{self.RUIM}<!-- -->\n## Requisitos não funcionais"))

    def test_comentario_multilinha_so_no_inicio_da_linha(self):
        for abre in ("texto `codigo\n<b> <!--` x", "texto <!--", "    <!--", "- <!--"):
            with self.subTest(abre=abre):
                self.reprova(trocar("## Requisitos não funcionais",
                                    f"{abre}\n{self.RUIM}-->\n## Requisitos não funcionais"))

    def test_linha_horizontal_nao_e_criterio(self):
        for risca in ("* * *", "- - -", "***"):
            with self.subTest(risca=risca):
                self.reprova(trocar("- [ ] Projeto cadastrado aparece na lista", risca))


class RequisitoDisfarcadoTest(Base):
    def antes_dos_rnf(self, trecho):
        return trocar("## Requisitos não funcionais", f"{trecho}\n\n## Requisitos não funcionais")

    def test_cabecalho_que_parece_requisito(self):
        for titulo in ("### **RF-003** x", "### [RF-003] x", "### `RF-003` x", "### Requisito RF-003",
                       "### __RNF-002__ x", "#### Novo RF 3", "### R​F-003 x",
                       "## 1. RF-003 x"):
            with self.subTest(titulo=titulo):
                conteudo = self.antes_dos_rnf(titulo)
                self.reprova(conteudo, linha(conteudo, titulo))

    def test_item_ou_paragrafo_que_define_requisito(self):
        for trecho in ("- RF-003 Exportar", "- **RF-003**: Exportar", "**RF-003** Exportar",
                       "RF-003 Exportar", "1. [RF-003] Exportar", "| RF-003 | Exportar |",
                       "> RF-003: Exportar", "###RF-003 Exportar", "    - RF-003 Exportar",
                       "Texto.\nRF-003: Exportar", "- Requisito RF-003 exportar",
                       "<b>RF-003</b> Exportar", "- **RF-001** Outra coisa"):
            with self.subTest(trecho=trecho):
                self.reprova(self.antes_dos_rnf(trecho))

    def test_definicao_fora_das_secoes_de_requisito(self):
        self.reprova(trocar("- Incluso: cadastro", "- RF-003 Exportar"))

    def test_titulo_que_so_menciona_id_definido_passa(self):
        for titulo in ("### Detalhes do RF-001", "#### Notas sobre RF-001 e RNF-001",
                       "### 1. Notas do RF-002", "###### Origem do RNF-001"):
            with self.subTest(titulo=titulo):
                self.aceita(self.antes_dos_rnf(titulo))
        # em qualquer nível, e antes de o ID ser definido
        self.aceita(trocar("## Escopo", "## Contexto do RF-001\nTexto.\n\n## Escopo"))

    def test_titulo_com_mencao_invalida_reprova(self):
        for titulo in ("### Notas sobre RF-009", "### Notas sobre RF-001 e RF-009",
                       "## 1. RF-001 x", "### **RF-002** notas", "### Requisito RF-001",
                       "### x RF-001", "### Notas do rf-001", "### Notas do RF 001",
                       "### Notas do RF-1", "### Notas do RF-001 e RF 2",
                       "### RNF sobre RF-001", "#### Novo RF 3 como RF-001",
                       "### 1. RF novo, ver RF-001"):
            with self.subTest(titulo=titulo):
                conteudo = self.antes_dos_rnf(titulo)
                self.reprova(conteudo, linha(conteudo, titulo))

    def test_mencoes_continuam_permitidas(self):
        conteudo = self.antes_dos_rnf("Depende de RF-001 e do RNF-001.\nVer também\n"
                                      "RF-001 e RF-002 juntos.")
        conteudo = trocar("- [ ] Projeto cadastrado aparece na lista",
                          "- [ ] RF-001: projeto cadastrado aparece na lista", conteudo)
        self.aceita(trocar("- Incluso: cadastro", "- RF-001 e RF-002 inclusos", conteudo))


class MoldeTest(Base):
    def bloco(self):
        achado = re.search(r"^```markdown\n(.*?)^```$", MOLDE.read_text(encoding="utf-8"), re.M | re.S)
        self.assertIsNotNone(achado, "molde sem bloco markdown")
        return achado.group(1)

    def preencher(self, molde):
        """Preenche só os campos conferidos; cabeçalhos, RF e RNF vêm do próprio molde."""
        texto = molde.replace("<AAAA-MM-DD>", "2026-11-28")
        for campo, valor in (("Fora de escopo", "importação em lote"), ("Prioridade", "alta"),
                             ("Meta", "p95 abaixo de 300 ms")):
            texto, vezes = re.subn(rf"^((?:- )?{campo}:).*$", rf"\g<1> {valor}", texto, flags=re.M)
            self.assertTrue(vezes, f"molde sem a linha '{campo}:'")
        texto = re.sub(r"<(?!!--)[^<>\n]+>", "texto", texto)
        for secao, corpo in (("Resumo", "Texto."), ("Critérios de aceitação", "- [ ] verificável")):
            texto, vezes = re.subn(rf"^(## {secao}\b.*)$", rf"\g<1>\n{corpo}", texto, flags=re.M)
            self.assertEqual(vezes, 1, f"molde sem a seção {secao}")
        return texto

    def test_molde_cru_reprova(self):
        self.reprova(self.bloco())

    def test_molde_preenchido_passa(self):
        self.aceita(self.preencher(self.bloco()))


if __name__ == "__main__":
    unittest.main()
