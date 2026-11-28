import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "verificar-rastreabilidade.py"
PRD_ALVO = "docs/prd/cadastro.md"
CARDS = "docs/cards"
LIMITE = 256 * 1024

PRD = """# PRD: Puck cadastro
Data de emissão: 2026-11-28

## Resumo
Cadastro de projetos.

## Escopo
Fora de escopo: importação em lote

## Requisitos funcionais
### RF-001 Cadastrar
Prioridade: alta
### RF-002 Listar
Prioridade: baixa

## Requisitos não funcionais
### RNF-001 Latência
Meta: p95 abaixo de 300 ms

## Critérios de aceitação
- [ ] Projeto cadastrado aparece na lista
"""


def card(numero, casos, prd=PRD_ALVO):
    """casos: lista de (número do TC, requisito)."""
    requisitos = "\n".join(f"- {r} requisito" for r in dict.fromkeys(r for _, r in casos))
    linhas = "\n".join(f"| TC-{n:03d} | {r} | unitario | base | agir | ok | pendente |" for n, r in casos)
    return f"""# T-{numero:03d} [Cadastro] Fatia {numero}
PRD: {prd}

## Resumo
Fatia.
## Fora do escopo
Nada além.
## Requisitos
{requisitos}
## Fluxo
1. Agir.
## Layout esperado
não se aplica: sem interface
## Casos de teste
| ID | Requisito | Categoria | Partida | Roteiro | Esperado | Evidência |
|---|---|---|---|---|---|---|
{linhas}
## Critérios de aceite
- [ ] Verde (TC-{casos[0][0]:03d})
## Como vamos provar
`make test`
## Dependências, riscos e decisões
Nenhuma.
## Responsáveis
Implementa: Severino
Revisa: Neo
"""


CARD1 = card(1, [(1, "RF-001"), (2, "RF-002")])
CARD2 = card(2, [(3, "RNF-001")])


def linha(texto, trecho, ocorrencia=1):
    achadas = [n for n, atual in enumerate(texto.split("\n"), 1) if trecho in atual]
    return achadas[ocorrencia - 1]


class Base(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.temp = Path(pasta.name)
        self.raiz = self.temp / "projeto"
        self.raiz.mkdir()
        self.gravar(PRD_ALVO, PRD)
        self.gravar(f"{CARDS}/T-001.md", CARD1)
        self.gravar(f"{CARDS}/T-002.md", CARD2)

    def gravar(self, relativo, conteudo):
        destino = self.raiz / relativo
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(conteudo if isinstance(conteudo, bytes) else conteudo.encode("utf-8"))
        return destino

    def apagar(self, relativo):
        (self.raiz / relativo).unlink()

    def rodar(self, *args, cwd=None):
        # Sem esta checagem o "python não abriu o arquivo" (saída 2) passaria por erro de entrada.
        self.assertTrue(SCRIPT.is_file(), f"script ausente: {SCRIPT}")
        saida = subprocess.run([sys.executable, "-B", str(SCRIPT), *args], capture_output=True,
                               text=True, cwd=cwd or self.temp, timeout=60)
        self.assertNotIn("Traceback", saida.stderr)
        return saida

    def cli(self, *extra, prd=PRD_ALVO, cards=CARDS):
        return self.rodar("--raiz", str(self.raiz), *extra, "--prd", prd, "--cards", cards)

    def aceita(self):
        saida = self.cli()
        self.assertEqual(saida.returncode, 0, saida.stdout + saida.stderr)

    def reprova(self, arquivo=None, na_linha=None):
        texto = self.cli()
        self.assertEqual(texto.returncode, 1, texto.stdout + texto.stderr)
        self.assertRegex(texto.stdout, re.compile(r"^[^\n:]+:\d+: \S.*$", re.M))
        saida = self.cli("--json")
        self.assertEqual(saida.returncode, 1, saida.stdout + saida.stderr)
        dados = json.loads(saida.stdout)
        self.assertEqual(set(dados), {"valido", "erros"})
        self.assertIs(dados["valido"], False)
        self.assertTrue(dados["erros"])
        for erro in dados["erros"]:
            self.assertEqual(set(erro), {"arquivo", "linha", "regra", "mensagem"})
            self.assertGreaterEqual(erro["linha"], 1)
            self.assertTrue(erro["regra"])
            self.assertTrue(erro["mensagem"])
        if arquivo is not None:
            do_arquivo = [e["linha"] for e in dados["erros"] if e["arquivo"] == arquivo]
            self.assertTrue(do_arquivo, dados)
            self.assertRegex(texto.stdout, re.compile(rf"^{re.escape(arquivo)}:\d+: ", re.M))
            if na_linha is not None:
                self.assertIn(na_linha, do_arquivo, dados)
                self.assertRegex(texto.stdout,
                                 re.compile(rf"^{re.escape(arquivo)}:{na_linha}: ", re.M))
        return dados["erros"]

    def erro_de_entrada(self, **caminhos):
        texto = self.cli(**caminhos)
        self.assertEqual(texto.returncode, 2, texto.stdout + texto.stderr)
        saida = self.cli("--json", **caminhos)
        self.assertEqual(saida.returncode, 2, saida.stdout + saida.stderr)
        dados = json.loads(saida.stdout)
        self.assertIs(dados["valido"], False)
        self.assertEqual([(e["linha"], e["regra"]) for e in dados["erros"]], [(0, "entrada")])


class ContratoCliTest(Base):
    def test_valido_em_texto_e_json_sem_gravar_nada(self):
        antes = sorted((str(p), p.stat().st_mtime_ns) for p in self.temp.rglob("*"))
        self.aceita()
        saida = self.cli("--json")
        self.assertEqual(saida.returncode, 0, saida.stderr)
        self.assertEqual(json.loads(saida.stdout), {"valido": True, "erros": []})
        self.assertEqual(sorted((str(p), p.stat().st_mtime_ns) for p in self.temp.rglob("*")), antes)

    def test_raiz_padrao_e_o_diretorio_atual(self):
        saida = self.rodar("--prd", PRD_ALVO, "--cards", CARDS, cwd=self.raiz)
        self.assertEqual(saida.returncode, 0, saida.stdout + saida.stderr)

    def test_argumentos_obrigatorios_e_desconhecidos(self):
        for args in ((), ("--prd", PRD_ALVO), ("--cards", CARDS),
                     ("--prd", PRD_ALVO, "--cards", CARDS, "--extra"),
                     (PRD_ALVO, CARDS)):
            with self.subTest(args=args):
                saida = self.rodar(*args, cwd=self.raiz)
                self.assertEqual(saida.returncode, 2)
                self.assertEqual(saida.stdout, "")

    def test_prd_com_erro_de_entrada(self):
        (self.temp / "x").write_text(PRD, encoding="utf-8")
        (self.raiz / "link.md").symlink_to(self.raiz / PRD_ALVO)
        self.gravar("utf.md", PRD.encode("utf-8") + b"\xff\n")
        self.gravar("grande.md", PRD.encode("utf-8") + b"\n" * LIMITE)
        for prd in ("ausente.md", "docs/prd", "../x", str(self.raiz / PRD_ALVO), "link.md",
                    "utf.md", "grande.md"):
            with self.subTest(prd=prd):
                self.erro_de_entrada(prd=prd)

    def test_diretorio_de_cards_com_erro_de_entrada(self):
        (self.raiz / "atalho").symlink_to(self.raiz / CARDS, target_is_directory=True)
        (self.temp / "fora").mkdir()
        for cards in ("ausente", PRD_ALVO, "../fora", str(self.raiz / CARDS), "atalho"):
            with self.subTest(cards=cards):
                self.erro_de_entrada(cards=cards)

    def test_card_symlink(self):
        alvo = self.gravar("outro/T-003.md", card(3, [(4, "RF-001")]))
        (self.raiz / CARDS / "T-003.md").symlink_to(alvo)
        self.erro_de_entrada()

    def test_limite_de_500_entradas(self):
        for numero in range(498):
            self.gravar(f"{CARDS}/nota-{numero}.txt", "x")
        self.aceita()
        self.gravar(f"{CARDS}/mais-uma.txt", "x")
        self.erro_de_entrada()


class SelecaoDeCardsTest(Base):
    def test_outros_arquivos_sao_ignorados(self):
        self.gravar(f"{CARDS}/README.md", "# índice\n")
        self.gravar(f"{CARDS}/rascunho.md", "qualquer coisa\n")
        self.gravar(f"{CARDS}/sub/T-009.md", "inválido\n")
        self.aceita()

    def test_nome_t_fora_do_padrao_reprova(self):
        for nome in ("T-3.md", "T-0003.md", "T-abc.md", "T-003-copia.md"):
            with self.subTest(nome=nome):
                destino = self.gravar(f"{CARDS}/{nome}", card(3, [(4, "RF-001")]))
                self.reprova(f"{CARDS}/{nome}")
                destino.unlink()

    def test_card_de_outro_prd_nao_e_validado(self):
        self.gravar("docs/prd/outro.md", "# outro\n")
        self.gravar(f"{CARDS}/T-003.md", "# T-003 [x] incompleto\nPRD: docs/prd/outro.md\n")
        self.gravar(f"{CARDS}/T-004.md", card(4, [(1, "RF-999")], prd="docs/prd/outro.md"))
        self.aceita()

    def test_card_sem_prd_legivel_reprova(self):
        for prd in ("", "docs/prd/ausente.md", "../fora.md"):
            with self.subTest(prd=prd):
                self.gravar(f"{CARDS}/T-003.md", card(3, [(4, "RF-001")], prd=prd))
                self.reprova(f"{CARDS}/T-003.md")
        self.gravar(f"{CARDS}/T-003.md", "# T-003 [x] sem a linha\n")
        self.reprova(f"{CARDS}/T-003.md")

    def test_caminho_do_prd_normalizado(self):
        self.gravar(f"{CARDS}/T-002.md", card(2, [(3, "RNF-001")], prd="./docs//prd/cadastro.md"))
        self.aceita()

    def test_zero_cards_do_prd(self):
        self.apagar(f"{CARDS}/T-001.md")
        self.apagar(f"{CARDS}/T-002.md")
        self.reprova()
        self.gravar("docs/prd/outro.md", "# outro\n")
        self.gravar(f"{CARDS}/T-003.md", card(3, [(4, "RF-001")], prd="docs/prd/outro.md"))
        self.reprova()

    def test_no_maximo_10_cards(self):
        for numero in range(3, 11):
            self.gravar(f"{CARDS}/T-{numero:03d}.md", card(numero, [(numero + 1, "RF-001")]))
        self.aceita()
        self.gravar(f"{CARDS}/T-011.md", card(11, [(12, "RF-001")]))
        self.reprova()


class CoberturaTest(Base):
    def test_prd_invalido(self):
        invalido = PRD.replace("Prioridade: alta", "Prioridade: urgente")
        self.gravar(PRD_ALVO, invalido)
        self.reprova(PRD_ALVO, linha(invalido, "urgente"))

    def test_card_invalido_do_prd(self):
        invalido = CARD2.replace("Revisa: Neo", "Revisa: Severino")
        self.gravar(f"{CARDS}/T-002.md", invalido)
        self.reprova(f"{CARDS}/T-002.md")

    def test_rf_sem_caso_aponta_o_requisito_no_prd(self):
        self.gravar(f"{CARDS}/T-001.md", card(1, [(1, "RF-001")]))
        self.reprova(PRD_ALVO, linha(PRD, "### RF-002"))

    def test_rnf_sem_caso(self):
        self.apagar(f"{CARDS}/T-002.md")
        self.reprova(PRD_ALVO, linha(PRD, "### RNF-001"))

    def test_requisito_listado_sem_caso_nao_cobre(self):
        sem_tc = card(1, [(1, "RF-001")]).replace("- RF-001 requisito",
                                                  "- RF-001 requisito\n- RF-002 requisito")
        self.gravar(f"{CARDS}/T-001.md", sem_tc)
        self.reprova(PRD_ALVO, linha(PRD, "### RF-002"))

    def test_um_caso_cobre_varios_requisitos(self):
        unico = card(1, [(1, "RF-001"), (2, "RF-002")]).replace(
            "- RF-002 requisito", "- RF-002 requisito\n- RNF-001 requisito")
        unico = unico.replace("| TC-002 | RF-002 |", "| TC-002 | RF-002, RNF-001 |")
        self.gravar(f"{CARDS}/T-001.md", unico)
        self.apagar(f"{CARDS}/T-002.md")
        self.aceita()

    def test_requisito_disfarcado_nao_escapa_da_cobertura(self):
        invalido = PRD.replace("## Requisitos não funcionais",
                               "### **RF-003** Exportar\n\n## Requisitos não funcionais")
        self.gravar(PRD_ALVO, invalido)
        self.reprova(PRD_ALVO, linha(invalido, "RF-003"))

    def test_caso_orfao(self):
        orfao = card(2, [(3, "RNF-001"), (4, "RF-999")])
        self.gravar(f"{CARDS}/T-002.md", orfao)
        self.reprova(f"{CARDS}/T-002.md", linha(orfao, "| TC-004 |"))

    def test_caso_repetido_entre_cards(self):
        repetido = card(2, [(1, "RNF-001")])
        self.gravar(f"{CARDS}/T-002.md", repetido)
        self.reprova(f"{CARDS}/T-002.md", linha(repetido, "| TC-001 |"))

    def test_card_sem_caso(self):
        sem = re.sub(r"^\| TC-\d+ .*\n", "", CARD2, flags=re.M)
        self.gravar(f"{CARDS}/T-001.md", card(1, [(1, "RF-001"), (2, "RF-002"), (5, "RNF-001")]))
        self.gravar(f"{CARDS}/T-002.md", sem)
        self.reprova(f"{CARDS}/T-002.md")


class PrdDeclaradoTest(unittest.TestCase):
    """especificacao.prd_declarado: leitura da linha `PRD:` sem tocar no disco."""

    def declarado(self, preambulo, resto="## Resumo\nx\n"):
        spec = importlib.util.spec_from_file_location("especificacao_t", SCRIPT.parent / "especificacao.py")
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        return modulo.prd_declarado("docs/cards/T-001.md", f"# T-001 [x] y\n{preambulo}\n\n{resto}")

    def test_linha_unica_normalizada(self):
        for linha_prd, esperado in (("PRD: docs/prd/a.md", "docs/prd/a.md"),
                                    ("- PRD: docs/prd/a.md", "docs/prd/a.md"),
                                    ("PRD: ./docs//prd/./a.md", "docs/prd/a.md"),
                                    ("PRD: docs/outro.md", "docs/outro.md")):
            with self.subTest(linha_prd):
                self.assertEqual(self.declarado(linha_prd), esperado)

    def test_recusas_devolvem_none(self):
        for preambulo in ("", "PRD:", "PRD: /docs/prd/a.md", "PRD: ../a.md", "PRD: docs/prd/../a.md",
                          "PRD: docs\\prd\\a.md", "PRD: docs/prd/a.md\nPRD: docs/prd/b.md",
                          "    PRD: docs/prd/a.md", "```\nPRD: docs/prd/a.md\n```",
                          "<!-- PRD: docs/prd/a.md -->"):
            with self.subTest(preambulo):
                self.assertIsNone(self.declarado(preambulo))
        self.assertIsNone(self.declarado("", "## Resumo\nPRD: docs/prd/a.md\n"))


if __name__ == "__main__":
    unittest.main()
