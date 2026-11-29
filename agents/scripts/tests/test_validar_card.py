import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import especificacao  # noqa: E402


AGENTS = Path(__file__).resolve().parents[2]
SCRIPT = AGENTS / "scripts" / "validar-card.py"
MOLDE = AGENTS / "templates" / "docs" / "card.md"
ALVO = "docs/cards/T-001.md"
PRD_ALVO = "docs/prd/cadastro.md"
LIMITE = 256 * 1024

COLUNAS = "| ID | Requisito | Categoria | Partida | Roteiro | Esperado | Evidência |"
SEPARADORA = "|---|---|---|---|---|---|---|"
TC1 = "| TC-001 | RF-001 | unitario | base vazia | cadastrar | projeto salvo | pendente |"
TC2 = "| TC-002 | RNF-001 | desempenho | base cheia | listar | p95 abaixo de 300 ms | pendente |"

SECOES = {
    "Resumo": "Cadastrar projetos.",
    "Fora do escopo": "Importação em lote.",
    "Requisitos": "- RF-001 Cadastrar projeto\n- RNF-001 Latência",
    "Fluxo": "1. Usuário envia o formulário.",
    "Layout esperado": "não se aplica: sem interface",
    "Casos de teste": "\n".join((COLUNAS, SEPARADORA, TC1, TC2)),
    "Critérios de aceite": "- [ ] Projeto salvo (TC-001)\n- [x] Suíte verde com `make test`",
    "Como vamos provar": "Rodar `make test` e anexar a execução da CI.",
    "Dependências, riscos e decisões": "Nenhuma pendência.",
    "Responsáveis": "- Implementa: Severino\n- Revisa: Patrick Jane, Neo",
}


def montar(secoes, titulo="# T-001 [Cadastro] Cadastrar projeto", prd=f"PRD: {PRD_ALVO}"):
    corpo = "".join(f"## {nome}\n{texto}\n\n" for nome, texto in secoes.items())
    return f"{titulo}\n{prd}\n\n{corpo}"


CARD = montar(SECOES)


def linha(texto, trecho, ocorrencia=1):
    achadas = [n for n, atual in enumerate(texto.split("\n"), 1) if trecho in atual]
    return achadas[ocorrencia - 1]


def trocar(antigo, novo, base=CARD):
    if antigo not in base:
        raise AssertionError(f"fixture sem o trecho: {antigo!r}")
    return base.replace(antigo, novo, 1)


def secao(nome, texto):
    return montar({**SECOES, nome: texto})


class Base(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.temp = Path(pasta.name)
        self.raiz = self.temp / "projeto"
        self.raiz.mkdir()
        # O card só exige que o PRD abra; o conteúdo é conferido por validar-prd.
        self.gravar("# PRD qualquer\n", PRD_ALVO)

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

    def reprova(self, conteudo, na_linha=None, alvo=ALVO):
        self.gravar(conteudo, alvo)
        texto = self.cli(alvo=alvo)
        self.assertEqual(texto.returncode, 1, texto.stdout + texto.stderr)
        achados = re.findall(rf"^{re.escape(alvo)}:(\d+): \S.*$", texto.stdout, re.M)
        self.assertTrue(achados, texto.stdout)
        saida = self.cli("--json", alvo=alvo)
        self.assertEqual(saida.returncode, 1, saida.stdout + saida.stderr)
        dados = json.loads(saida.stdout)
        self.assertEqual(set(dados), {"valido", "erros"})
        self.assertIs(dados["valido"], False)
        self.assertTrue(dados["erros"])
        for erro in dados["erros"]:
            self.assertEqual(set(erro), {"arquivo", "linha", "regra", "mensagem"})
            self.assertEqual(erro["arquivo"], alvo)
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
        self.assertIs(dados["valido"], False)
        self.assertEqual([(e["linha"], e["regra"]) for e in dados["erros"]], [(0, "entrada")])


class ContratoCliTest(Base):
    def test_card_valido_em_texto_e_json_sem_gravar_nada(self):
        self.gravar(CARD)
        antes = sorted((str(p), p.stat().st_mtime_ns) for p in self.temp.rglob("*"))
        texto = self.cli()
        self.assertEqual(texto.returncode, 0, texto.stdout + texto.stderr)
        saida = self.cli("--json")
        self.assertEqual(saida.returncode, 0, saida.stderr)
        self.assertEqual(json.loads(saida.stdout), {"valido": True, "erros": []})
        self.assertEqual(sorted((str(p), p.stat().st_mtime_ns) for p in self.temp.rglob("*")), antes)

    def test_raiz_padrao_e_o_diretorio_atual(self):
        self.gravar(CARD)
        self.assertEqual(self.rodar(ALVO, cwd=self.raiz).returncode, 0)

    def test_argumentos_invalidos(self):
        for args in ((), ("--json",), ("--desconhecido", ALVO)):
            with self.subTest(args=args):
                saida = self.rodar(*args, cwd=self.raiz)
                self.assertEqual(saida.returncode, 2)
                self.assertEqual(saida.stdout, "")

    def test_erros_de_entrada(self):
        self.gravar(CARD)
        (self.temp / "x").write_text(CARD, encoding="utf-8")
        (self.raiz / "T-001.md").symlink_to(self.raiz / ALVO)
        self.gravar(CARD.encode("utf-8") + b"\xff\n", "utf/T-001.md")
        self.gravar(CARD.encode("utf-8") + b"\n" * LIMITE, "grande/T-001.md")
        for alvo in ("docs/cards/T-999.md", "docs/cards", "../x", str(self.raiz / ALVO),
                     "T-001.md", "utf/T-001.md", "grande/T-001.md"):
            with self.subTest(alvo=alvo):
                self.erro_de_entrada(alvo)

    def test_bom_crlf_e_trechos_ignorados(self):
        conteudo = trocar("## Fluxo", "```\n## Resumo\nPRD: x\n```\n<!--\n# T-009 [x] y\n-->\n## Fluxo")
        self.aceita(b"\xef\xbb\xbf" + conteudo.replace("\n", "\r\n").encode("utf-8"))


class TituloEPrdTest(Base):
    TITULO = "# T-001 [Cadastro] Cadastrar projeto"

    def test_comentario_antes_do_titulo(self):
        self.aceita("<!-- nota -->\n\n" + CARD)

    def test_titulo_invalido(self):
        for novo in ("# T-002 [Cadastro] Cadastrar", "# T-1 [Cadastro] Cadastrar",
                     "# T-001 Cadastrar projeto", "# T-001 [Cadastro]", "# T-001 [] Cadastrar",
                     "## T-001 [Cadastro] Cadastrar", "Cadastrar projeto"):
            with self.subTest(novo=novo):
                self.reprova(trocar(self.TITULO, novo))

    def test_titulo_deve_ser_a_primeira_linha_util(self):
        self.reprova("Texto solto.\n\n" + CARD)

    def test_um_unico_h1(self):
        self.reprova(trocar("## Fluxo", "# Outro título\n\n## Fluxo"))

    def test_nome_do_arquivo_diferente_do_id(self):
        for alvo in ("docs/cards/T-002.md", "docs/cards/card.md"):
            with self.subTest(alvo=alvo):
                self.reprova(CARD, alvo=alvo)

    def test_prd_como_item(self):
        self.aceita(montar(SECOES, prd=f"- PRD: {PRD_ALVO}"))

    def test_prd_ausente_duplicado_ou_depois_da_primeira_secao(self):
        self.reprova(montar(SECOES, prd=""), 1)
        self.reprova(montar(SECOES, prd=f"PRD: {PRD_ALVO}\nPRD: {PRD_ALVO}"))
        self.reprova(trocar("Cadastrar projetos.", f"PRD: {PRD_ALVO}", montar(SECOES, prd="")))

    def test_prd_invalido_ou_inseguro_reprova_na_linha(self):
        (self.temp / "fora.md").write_text("# fora\n", encoding="utf-8")
        (self.raiz / "link.md").symlink_to(self.raiz / PRD_ALVO)
        (self.raiz / "atalho").symlink_to(self.raiz / "docs", target_is_directory=True)
        for valor in ("", "docs/prd/ausente.md", "docs/prd", "../fora.md", str(self.raiz / PRD_ALVO),
                      "link.md", "atalho/prd/cadastro.md"):
            with self.subTest(valor=valor):
                self.reprova(montar(SECOES, prd="PRD: " + valor), 2)


class SecoesTest(Base):
    def test_secao_ausente_aponta_linha_1(self):
        for nome in SECOES:
            with self.subTest(secao=nome):
                self.reprova(trocar(f"## {nome}\n", "## Outra coisa\n"), 1)

    def test_secao_duplicada(self):
        self.reprova(CARD + "## Resumo\nOutro.\n")

    def test_secao_vazia(self):
        for nome in SECOES:
            with self.subTest(secao=nome):
                self.reprova(secao(nome, "<!-- a preencher -->"))

    def test_cabecalhos_normalizados_extras_e_ordem_livres(self):
        invertido = dict(reversed(list(SECOES.items())))
        conteudo = montar({**invertido, "Anexos": "links"})
        conteudo = trocar("## Dependências, riscos e decisões", "## DEPENDENCIAS riscos e decisoes ##",
                          conteudo)
        self.aceita(conteudo)

    def test_requisitos_em_itens(self):
        for texto in ("Nenhum.", "RF-001 Cadastrar e RNF-001 Latência"):
            with self.subTest(texto=texto):
                self.reprova(secao("Requisitos", texto))

    def test_layout(self):
        self.aceita(secao("Layout esperado", "Formulário com nome e botão salvar."))
        for texto in ("não se aplica", "não se aplica:", "Não se aplica."):
            with self.subTest(texto=texto):
                self.reprova(secao("Layout esperado", texto))

    def test_como_provar_com_bloco_de_codigo(self):
        self.aceita(secao("Como vamos provar", "```bash\nmake test\n```"))
        self.aceita(secao("Como vamos provar", "~~~\nmake test\n~~~"))

    def test_como_provar_sem_comando(self):
        for texto in ("Rodar a suíte.", "```bash\n```", "```\n\n```", "Rodar ``."):
            with self.subTest(texto=texto):
                self.reprova(secao("Como vamos provar", texto))

    def test_comando_nao_e_executado(self):
        self.aceita(secao("Como vamos provar", "`touch marcador`\n```bash\ntouch marcador\n```"))
        self.assertEqual(list(self.temp.rglob("marcador")), [])

    def test_responsaveis_sem_item(self):
        self.aceita(secao("Responsáveis", "Implementa: Severino, Jarvis\nRevisa: Neo"))

    def test_responsaveis_invalidos(self):
        for texto in ("Implementa: Severino", "Revisa: Neo", "Implementa:\nRevisa: Neo",
                      "Implementa: Severino\nRevisa:",
                      "Implementa: Severino\nImplementa: Jarvis\nRevisa: Neo",
                      "Implementa: Severino\nRevisa: Neo\nRevisa: Yoda",
                      "Implementa: Severino\nRevisa: Severino",
                      "Implementa: Jarvis, Severino\nRevisa: Neo, SEVERINO"):
            with self.subTest(texto=texto):
                self.reprova(secao("Responsáveis", texto))


class CasosDeTesteTest(Base):
    def tabela(self, *linhas):
        return secao("Casos de teste", "\n".join((COLUNAS, SEPARADORA, *linhas)))

    def test_categorias_sem_caixa_nem_acento(self):
        for valor in ("unitario", "Unitário", "integracao", "Integração", "contrato", "API", "E2E",
                      "Segurança", "seguranca", "DESEMPENHO"):
            with self.subTest(valor=valor):
                self.aceita(trocar("| unitario |", f"| {valor} |"))

    def test_categoria_invalida_aponta_a_linha(self):
        conteudo = trocar("| unitario |", "| manual |")
        self.reprova(conteudo, linha(conteudo, "| TC-001 |"))

    def test_barra_escapada_e_varios_requisitos(self):
        conteudo = trocar("| cadastrar |", "| ler a \\| b |")
        conteudo = trocar("| RF-001 | unitario", "| RF-001, RNF-001 | unitario", conteudo)
        self.aceita(conteudo)

    def test_requisito_nao_listado_no_card(self):
        for valor in ("RF-002", "RF-001, RF-002", "texto"):
            with self.subTest(valor=valor):
                conteudo = trocar("| RF-001 | unitario", f"| {valor} | unitario")
                self.reprova(conteudo, linha(conteudo, "| TC-001 |"))

    def test_celula_vazia_em_qualquer_coluna(self):
        celulas = [c.strip() for c in TC1.strip("|").split("|")]
        for indice, nome in enumerate(("ID", "Requisito", "Categoria", "Partida", "Roteiro",
                                       "Esperado", "Evidência")):
            with self.subTest(coluna=nome):
                vazias = [("" if n == indice else c) for n, c in enumerate(celulas)]
                conteudo = trocar(TC1, "| " + " | ".join(vazias) + " |")
                self.reprova(conteudo, linha(conteudo, "base vazia" if nome != "Partida" else "| cadastrar |"))

    def test_id_de_caso_invalido_ou_repetido(self):
        for novo in ("TC-1", "CT-001", "TC-0001"):
            with self.subTest(novo=novo):
                self.reprova(self.tabela(TC1, TC2.replace("TC-002", novo)))
        conteudo = self.tabela(TC1, TC2.replace("TC-002", "TC-001"))
        self.reprova(conteudo, linha(conteudo, "| TC-001 |", 2))

    def test_formato_da_tabela(self):
        trocada = "| ID | Categoria | Requisito | Partida | Roteiro | Esperado | Evidência |"
        seis = "| ID | Requisito | Categoria | Partida | Roteiro | Esperado |"
        completa = "\n".join((COLUNAS, SEPARADORA, TC1, TC2))
        casos = {
            "sem_tabela": "Casos a definir.",
            "sem_casos": f"{COLUNAS}\n{SEPARADORA}",
            "sem_separadora": f"{COLUNAS}\n{TC1}\n{TC2}",
            "ordem_trocada": f"{trocada}\n{SEPARADORA}\n{TC1}",
            "coluna_faltando": f"{seis}\n{SEPARADORA}\n{TC1}",
            "celula_a_menos": f"{completa}\n| TC-003 | RF-001 | api | a | b | c |",
            "celula_a_mais": f"{completa}\n| TC-003 | RF-001 | api | a | b | c | d | e |",
            "sem_barra_inicial": f"{completa}\n{TC1.replace('TC-001', 'TC-003')[2:]}",
            "sem_barra_final": f"{completa}\n{TC1.replace('TC-001', 'TC-003')[:-2]}",
            "duas_tabelas": f"{completa}\n\n{completa.replace('TC-00', 'TC-10')}",
        }
        for nome, texto in casos.items():
            with self.subTest(nome):
                self.reprova(secao("Casos de teste", texto))

    def test_criterio_cita_tc_ou_comando(self):
        for texto in ("- [ ] Salvo (TC-002)", "- [X] Salvo (TC-001)", "- [ ] `make test` verde"):
            with self.subTest(texto=texto):
                self.aceita(secao("Critérios de aceite", texto))

    def test_criterio_invalido(self):
        for texto in ("Salvo (TC-001).", "- Salvo (TC-001)", "- [ ] Projeto salvo",
                      "- [ ] Salvo (TC-999)"):
            with self.subTest(texto=texto):
                self.reprova(secao("Critérios de aceite", texto))

    def test_cada_criterio_cita_na_propria_linha(self):
        conteudo = secao("Critérios de aceite", "- [ ] Salvo (TC-001)\n- [ ] Sem prova\n  `make test`")
        self.reprova(conteudo, linha(conteudo, "Sem prova"))


class EndurecimentoTest(Base):
    def responsaveis(self, implementa, revisa):
        return secao("Responsáveis", f"Implementa: {implementa}\nRevisa: {revisa}")

    def test_secoes_dentro_de_codigo(self):
        cabeca = f"# T-001 [Cadastro] Cadastrar projeto\nPRD: {PRD_ALVO}\n"
        self.reprova(cabeca + "```\n    ```\n" + CARD.split("\n", 2)[2] + "```\n    ```\n")

    def test_mesmo_nome_disfarcado(self):
        for revisa in ("Severino.", "**Severino**", "@Severino", "_severino_", "(Severino)",
                       "Seve​rino", "Neo, `Severino`", "Severíno"):
            with self.subTest(revisa=revisa):
                self.reprova(self.responsaveis("Severino", revisa))
        self.reprova(self.responsaveis("Patrick  Jane", "patrick-jane"))

    def test_separador_so_virgula_e_sem_placeholder(self):
        for revisa in ("Neo e Yoda", "Neo and Yoda", "Neo (Sonnet)", "Neo; Yoda", "Neo / Yoda",
                       "Neo & Yoda", "Neo + Yoda", "Neo. Yoda", "TBD", "<nome>", "a definir",
                       "pendente", "N/A", "-", "**", "Lacuna", "Nеo"):
            with self.subTest(revisa=revisa):
                self.reprova(self.responsaveis("Severino", revisa))

    def test_nomes_marcados_e_diferentes_sao_aceitos(self):
        self.aceita(self.responsaveis("**Severino**, @Jarvis", "Patrick Jane, João d'Ávila, Zima-Blue."))

    def test_ponto_de_abreviacao_e_aceito(self):
        for revisa in ("Mr. Robot", "Dr. Silva", "Dra. Ana", "Sr. Souza", "Sra. Lima", "J. Silva",
                       "Ana B. Costa", "Neo, **Mr. Robot**."):
            with self.subTest(revisa=revisa):
                self.aceita(self.responsaveis("Severino", revisa))

    def test_ponto_de_abreviacao_nao_disfarca_o_mesmo_nome(self):
        for implementa, revisa in (("Mr. Robot", "Mr Robot"), ("Mr. Robot", "mr-robot"),
                                   ("mr-robot", "Mr. Robot")):
            with self.subTest(implementa=implementa, revisa=revisa):
                erros = self.reprova(self.responsaveis(implementa, revisa))
                self.assertEqual(["quem implementa não pode revisar"], [e["mensagem"] for e in erros])

    def test_inicial_e_com_ponto_e_aceita(self):
        for nome in ("João E. Silva", "E. Silva", "J. E. Silva"):
            with self.subTest(nome=nome):
                self.aceita(self.responsaveis(nome, "Neo"))
                self.aceita(self.responsaveis("Severino", nome))

    def test_e_sem_ponto_continua_separador(self):
        for revisa in ("Ana e Bia", "Ana E Bia", "Ana e. Bia", "João E. Silva e Bia", "Silva E."):
            with self.subTest(revisa=revisa):
                self.reprova(self.responsaveis("Severino", revisa))

    def test_placeholder_soletrado_e_invalido(self):
        for nome in ("T. B. D.", "T. B. D", "T B D", "N. A.", "T. O. D. O.", "L. A. C. U. N. A.",
                     "X. X."):
            with self.subTest(nome=nome):
                self.reprova(self.responsaveis(nome, "Neo"))
                self.reprova(self.responsaveis("Severino", nome))

    def test_prd_declarado_recusa_caminho_inseguro(self):
        for valor in ("", "/docs/prd/a.md", "docs\\prd\\a.md", "docs/prd/../a.md", "docs/prd/a\0.md"):
            with self.subTest(valor=valor):
                self.assertIsNone(especificacao.prd_declarado("T-001.md", f"PRD: {valor}\n"))
        self.assertEqual("docs/prd/a.md",
                         especificacao.prd_declarado("T-001.md", "PRD: docs//prd/./a.md\n"))

    def test_ponto_fora_de_abreviacao_continua_invalido(self):
        for revisa in ("Ana. Bia", "ANA. BIA", "Mr.Robot", "j. Silva", "Ana B.Costa", "Robot Mr.. Bia",
                       "Senhor. Silva"):
            with self.subTest(revisa=revisa):
                self.reprova(self.responsaveis("Severino", revisa))

    def test_outra_linha_em_responsaveis(self):
        self.reprova(secao("Responsáveis", "Implementa: Severino\nRevisa: Neo\n- Severino"))

    def test_citacao_de_tc_com_limite(self):
        for citado in ("TC-001abc", "TC-001_x", "xTC-001"):
            with self.subTest(citado=citado):
                self.reprova(secao("Critérios de aceite", f"- [ ] Salvo ({citado})"))

    def test_linha_horizontal_nos_criterios(self):
        self.aceita(secao("Critérios de aceite", "- [ ] Salvo (TC-001)\n\n* * *"))

    def test_linha_recuada_nao_define_campo_requisito_nem_caso(self):
        casos = {
            "prd": montar(SECOES, prd=f"    PRD: {PRD_ALVO}"),
            "requisitos": secao("Requisitos", "    - RF-001 a\n    - RNF-001 b"),
            "responsaveis": secao("Responsáveis", "    Implementa: Severino\n    Revisa: Neo"),
            "tabela": trocar(TC1, "    " + TC1),
            "criterio": secao("Critérios de aceite", "    - [ ] Salvo (TC-001)"),
        }
        for nome, conteudo in casos.items():
            with self.subTest(nome):
                self.reprova(conteudo)

    def test_subitens_legitimos_continuam_aceitos(self):
        conteudo = secao("Requisitos", "- RF-001 a\n    - detalhe\n  - RNF-001 b")
        conteudo = trocar("1. Usuário envia o formulário.",
                          "1. Usuário envia.\n    - com nome\n        - obrigatório", conteudo)
        self.aceita(conteudo)


class MoldeTest(Base):
    def molde(self):
        self.assertTrue(MOLDE.is_file(), f"molde ausente: {MOLDE}")
        return MOLDE.read_text(encoding="utf-8")

    def preencher(self, molde):
        """Mantém os cabeçalhos do molde e preenche título, PRD e o corpo de cada seção."""
        for rotulo in ("PRD:", "Implementa:", "Revisa:", COLUNAS):
            self.assertIn(rotulo, molde)
        conteudos = {nome.replace(",", "").casefold(): texto for nome, texto in SECOES.items()}
        saida = ["# T-001 [Cadastro] Cadastrar projeto", f"PRD: {PRD_ALVO}", ""]
        vistas = []
        visivel = re.sub(r"<!--.*?-->", "", molde, flags=re.S)
        for nome in re.findall(r"^## (.+?)\s*$", visivel, re.M):
            chave = nome.replace(",", "").casefold()
            self.assertIn(chave, conteudos, f"seção inesperada no molde: {nome}")
            vistas.append(chave)
            saida += [f"## {nome}", conteudos[chave], ""]
        self.assertEqual(sorted(vistas), sorted(conteudos))
        return "\n".join(saida)

    def test_molde_cru_reprova(self):
        self.reprova(self.molde())

    def test_molde_preenchido_passa(self):
        self.aceita(self.preencher(self.molde()))


if __name__ == "__main__":
    unittest.main()
