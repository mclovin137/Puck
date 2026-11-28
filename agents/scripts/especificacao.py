"""Parser e regras de PRD, card e rastreabilidade (requisito -> caso de teste -> card).

Só lê: não grava em disco, não acessa rede e não executa nada do conteúdo lido.
Saída das CLIs: 0 válido, 1 inválido, 2 erro de entrada ou de argumento.
"""

import argparse
from bisect import bisect_right
from datetime import date
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parent))

from docflow import open_project_file  # noqa: E402

LIMITE_BYTES = 256 * 1024
LIMITE_ENTRADAS = 500
LIMITE_CARDS = 10
LIMITE_TRECHO = 60
# Rótulos e nomes de seção são curtos; o limite evita normalizar texto enorme.
LIMITE_NOME = 200

SECOES_PRD = ("Resumo", "Escopo", "Requisitos funcionais", "Requisitos não funcionais",
              "Critérios de aceitação")
SECOES_CARD = ("Resumo", "Fora do escopo", "Requisitos", "Fluxo", "Layout esperado",
               "Casos de teste", "Critérios de aceite", "Como vamos provar",
               "Dependências, riscos e decisões", "Responsáveis")
PRIORIDADES = ("alta", "média", "baixa")
COLUNAS = ["ID", "Requisito", "Categoria", "Partida", "Roteiro", "Esperado", "Evidência"]
CATEGORIAS = {"unitario", "integracao", "contrato", "api", "e2e", "seguranca", "desempenho"}

CERCA = re.compile(r"( {0,3})(`{3,}|~{3,})(.*)\Z")
FECHO = re.compile(r" {0,3}(`{3,}|~{3,})\s*\Z")
RECUO = re.compile(r" {4}| {0,3}\t")  # linha de código recuado: não define nada
RISCA = re.compile(r" {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*\Z")
PARECE_REQUISITO = re.compile(r"(?<![^\W\d_])rn?f[\W_]{0,3}[0-9]", re.I)
DECORACAO = re.compile(r"(?:<[^<>]{0,40}>|\[[ xX]\]|[0-9]{1,9}[.)]|[^\w<\[]|[<\[_])*")
DEFINICAO = re.compile(r"(?:requisito[\W_]{1,5}(?:(?:n[aã]o[\W_]{1,5})?funcional[\W_]{1,5})?)?"
                       r"(rn?f)[\W_]{0,3}([0-9]{1,9})", re.I)
APOS_ID = re.compile(r"[ \t]*(?:[*_`\]:–—-]|\Z)")
PLACEHOLDERS = {"tbd", "todo", "lacuna", "nome", "definir", "a definir", "pendente", "ninguem",
                "nenhum", "n a", "na", "x", "xx", "xxx"}
SEPARADORES = {"e", "and"}
SOLETRADOS = {p.replace(" ", "") for p in PLACEHOLDERS | {"tbd", "lacuna"}}  # "T. B. D.", "N. A."
INICIAL_E = re.compile(r"(?<![^\W\d_])E\.(?=\s)")  # "E." é inicial, não o separador "e"
MARCAS = re.compile(r"`+|<!--")
# Ponto de abreviação num nome: Mr., Dr., Dra., Sr., Sra. ou inicial maiúscula, antes de espaço.
ABREVIACAO = re.compile(r"(?<![^\W\d_])(Mr|Dr|Dra|Sr|Sra|[^\W\d_])\.(?=\s)")
MENCAO = re.compile(r"(?<![\w-])RN?F-[0-9]{3}(?![\w-])")
CABECALHO = re.compile(r" {0,3}(#{1,6})(?:\s+(.*))?\Z")
CANDIDATO = re.compile(r"rn?f(?![^\W\d_])", re.I)
REQUISITO = re.compile(r"(RN?F-[0-9]{3})\s+\S")
ID_REQUISITO = re.compile(r"RN?F-[0-9]{3}\Z")
TITULO_CARD = re.compile(r"# (T-[0-9]{3}) \[([^\]]*)\]\s+\S")
ITEM = re.compile(r"\s*(?:[-*+]|[0-9]{1,9}[.)])\s+(.*)\Z")
CAIXA = re.compile(r"\[[ xX]\](?:\s+|\Z)(.*)\Z")
ID_CASO = re.compile(r"TC-[0-9]{3}\Z")
CITACAO = re.compile(r"\bTC-[0-9]+(?!\w)")
BARRA = re.compile(r"(?<!\\)\|")
CELULA_SEPARADORA = re.compile(r":?-+:?\Z")
NOME_CARD = re.compile(r"T-[0-9]{3}\.md\Z")


class ErroEntrada(Exception):
    def __init__(self, arquivo, mensagem):
        super().__init__(mensagem)
        self.arquivo = arquivo


def limpo(valor):
    """Remove controle, formato e substitutos antes de imprimir."""
    return "".join(c for c in valor if not unicodedata.category(c).startswith("C"))


def trecho(valor):
    valor = limpo(valor[:LIMITE_TRECHO * 2])
    return repr(valor[:LIMITE_TRECHO] + ("..." if len(valor) > LIMITE_TRECHO else ""))


def erro(arquivo, linha, regra, mensagem):
    return {"arquivo": limpo(arquivo), "linha": linha, "regra": regra, "mensagem": limpo(mensagem)}


def normalizar(valor):
    """Sem caixa, acento e pontuação; vazio para texto longo demais para ser um nome."""
    if len(valor) > LIMITE_NOME:
        return ""
    decomposto = unicodedata.normalize("NFKD", valor).casefold()
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return " ".join("".join(c if c.isalnum() else " " for c in sem_acento).split())


def comparavel(valor):
    if len(valor) > LIMITE_NOME:
        return valor
    return unicodedata.normalize("NFC", valor).casefold()


def campo(linha, rotulo):
    """Valor de `Rótulo: valor` (com `- ` opcional) ou None."""
    texto = linha.strip()
    if texto.startswith("- "):
        texto = texto[2:].lstrip()
    nome, separador, valor = texto.partition(":")
    if not separador or comparavel(nome) != comparavel(rotulo):
        return None
    return valor.strip()


# Leitura

def _abrir(raiz, relativo, flags):
    if os.path.isabs(relativo):
        raise ValueError("caminho absoluto")
    return open_project_file(Path(raiz).resolve(), relativo, flags)


def conferir_arquivo(raiz, relativo):
    """Abre para leitura e devolve o descritor de um arquivo regular, sem symlink no caminho."""
    fd = _abrir(raiz, relativo, os.O_RDONLY)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ValueError("não é arquivo regular")
    return fd


def ler(raiz, relativo, arquivo=None):
    arquivo = relativo if arquivo is None else arquivo
    try:
        with os.fdopen(conferir_arquivo(raiz, relativo), "rb") as fluxo:
            dados = fluxo.read(LIMITE_BYTES + 1)
        if len(dados) > LIMITE_BYTES:
            raise ValueError("maior que 256 KiB")
        return dados.decode("utf-8-sig")
    except UnicodeDecodeError as falha:
        raise ErroEntrada(arquivo, "conteúdo não é UTF-8 válido") from falha
    except (OSError, ValueError, RuntimeError) as falha:
        motivo = falha.strerror if isinstance(falha, OSError) else str(falha)
        raise ErroEntrada(arquivo, f"não foi possível ler: {motivo}") from falha


def listar(raiz, relativo):
    try:
        fd = _abrir(raiz, relativo, os.O_RDONLY | os.O_DIRECTORY)
        try:
            nomes = []
            with os.scandir(fd) as entradas:
                for entrada in entradas:
                    nomes.append(entrada.name)
                    if len(nomes) > LIMITE_ENTRADAS:
                        raise ValueError(f"mais de {LIMITE_ENTRADAS} entradas")
        finally:
            os.close(fd)
    except (OSError, ValueError, RuntimeError) as falha:
        motivo = falha.strerror if isinstance(falha, OSError) else str(falha)
        raise ErroEntrada(relativo, f"não foi possível listar: {motivo}") from falha
    return sorted(nomes)


# Markdown

def _visivel(linha, em_comentario):
    """Remove comentários HTML; devolve (texto visível, códigos inline, comentário aberto)."""
    partes, codigos, inicio = [], [], 0
    if em_comentario:
        fim = linha.find("-->")
        if fim < 0:
            return "", codigos, True
        inicio = fim + 3
    marcas = list(MARCAS.finditer(linha, inicio))
    corridas = {}
    for marca in marcas:
        if marca[0][0] == "`":
            corridas.setdefault(len(marca[0]), []).append(marca.start())
    posicao = inicio
    for marca in marcas:
        if marca.start() < posicao:
            continue
        if marca[0] == "<!--":
            partes.append(linha[inicio:marca.start()])
            fim = linha.find("-->", marca.start() + 2)  # `<!-->` é um comentário completo
            if fim < 0:
                return "".join(partes), codigos, True
            inicio = posicao = fim + 3
            continue
        tamanho = len(marca[0])
        proximas = corridas.get(tamanho, [])
        indice = bisect_right(proximas, marca.start())
        if indice < len(proximas):  # código inline: `<!--` dentro dele não abre comentário
            codigos.append(linha[marca.end():proximas[indice]])
            posicao = proximas[indice] + tamanho
    partes.append(linha[inicio:])
    return "".join(partes), codigos, False


class Linha:
    def __init__(self, numero, texto="", codigos=(), cercado="", recuada=False):
        self.numero, self.texto, self.codigos, self.cercado = numero, texto, codigos, cercado
        self.recuada = recuada
        achado = None if recuada else CABECALHO.match(texto)
        self.nivel = len(achado[1]) if achado else 0
        self.titulo = (achado[2] or "").rstrip().rstrip("#").strip() if achado else ""

    def valor(self, rotulo):
        return None if self.recuada else campo(self.texto, rotulo)


def analisar(conteudo):
    """Devolve (linhas com a numeração original, [(linha, mensagem)] de blocos recusados)."""
    linhas, problemas = [], []
    cerca, recuo, comentario, aberto = "", 0, False, None
    for numero, bruta in enumerate(conteudo.split("\n"), 1):
        bruta = bruta.rstrip("\r")
        if cerca:
            fecho = FECHO.match(bruta)
            if fecho and fecho[1].startswith(cerca):
                cerca, aberto = "", None
                linhas.append(Linha(numero))
                continue
            if recuo and bruta.strip() and len(bruta) - len(bruta.lstrip(" ")) < recuo:
                # Em lista, o Markdown encerraria o bloco aqui e mostraria o resto.
                problemas.append((numero, "linha menos recuada que a abertura do bloco de código"))
                recuo = 0
            linhas.append(Linha(numero, cercado=bruta))
            continue
        if not comentario:
            achado = CERCA.match(bruta)
            if achado and not (achado[2][0] == "`" and "`" in achado[3]):
                recuo, cerca, aberto = len(achado[1]), achado[2], numero
                linhas.append(Linha(numero))
                continue
        visivel, codigos, segue = _visivel(bruta, comentario)
        if segue and (not comentario or "-->" in bruta):
            aberto = numero
            if visivel.strip() or not comentario and RECUO.match(bruta):
                problemas.append((numero, "comentário de várias linhas deve começar no início da linha"))
        elif not segue:
            aberto = None
        comentario = segue
        linhas.append(Linha(numero, visivel, codigos, recuada=bool(RECUO.match(bruta))))
    if aberto:
        problemas.append((aberto, "cerca ou comentário sem fechamento"))
    return linhas, problemas


def secoes(linhas):
    """[(cabeçalho de nível 2, corpo)] até o próximo cabeçalho de nível 1 ou 2."""
    resultado, corpo = [], None
    for linha in linhas:
        if linha.nivel in (1, 2):
            corpo = None
            if linha.nivel == 2:
                corpo = []
                resultado.append((linha, corpo))
        elif corpo is not None:
            corpo.append(linha)
    return resultado


def preambulo(linhas):
    for linha in linhas:
        if linha.nivel == 2:
            return
        yield linha


class Documento:
    def __init__(self, arquivo, conteudo):
        self.arquivo, self.erros = arquivo, []
        self.linhas, problemas = analisar(conteudo)
        for numero, mensagem in problemas:
            self.falha(numero, "bloco", mensagem)

    def falha(self, linha, regra, mensagem):
        self.erros.append(erro(self.arquivo, linha, regra, mensagem))

    def obrigatorias(self, nomes, com_codigo=()):
        """Confere presença, unicidade e conteúdo; devolve {nome: (cabeçalho, corpo)}."""
        achadas = {}
        for cabecalho, corpo in secoes(self.linhas):
            achadas.setdefault(normalizar(cabecalho.titulo), []).append((cabecalho, corpo))
        resultado = {}
        for nome in nomes:
            ocorrencias = achadas.get(normalizar(nome), [])
            if not ocorrencias:
                self.falha(1, "secao-ausente", f"seção obrigatória ausente: {nome}")
                continue
            for repetida, _ in ocorrencias[1:]:
                self.falha(repetida.numero, "secao-duplicada", f"seção repetida: {nome}")
            cabecalho, corpo = resultado[nome] = ocorrencias[0]
            if not any(l.texto.strip() or (nome in com_codigo and l.cercado.strip()) for l in corpo):
                self.falha(cabecalho.numero, "secao-vazia", f"seção vazia: {nome}")
        return resultado

    def unico(self, linhas, rotulo, regra, onde, linha_ausente):
        """Exige exatamente uma linha `rótulo: valor`; devolve (linha, valor) ou None."""
        achadas = [(l.numero, v) for l in linhas if (v := l.valor(rotulo)) is not None]
        if not achadas:
            self.falha(linha_ausente, regra, f"falta a linha '{rotulo}:' {onde}")
            return None
        for numero, _ in achadas[1:]:
            self.falha(numero, regra, f"linha '{rotulo}:' repetida {onde}")
        return achadas[0]


def _item(linha):
    """Item de lista; linha horizontal não é item."""
    return None if RISCA.match(linha.texto) else ITEM.match(linha.texto)


# PRD

def _parece_requisito(titulo):
    inicio = limpo(unicodedata.normalize("NFKC", titulo[:LIMITE_NOME]))
    return CANDIDATO.match(inicio) or PARECE_REQUISITO.search(inicio) or PARECE_REQUISITO.search(limpo(titulo))


def _mencoes(titulo):
    """IDs de um título que só menciona requisitos; None se não houver menção ou se parecer definição."""
    achados = list(MENCAO.finditer(titulo))
    if not achados:
        return None
    inicio = limpo(unicodedata.normalize("NFKC", titulo[:LIMITE_NOME]))
    posicao = DECORACAO.match(inicio).end()
    if (CANDIDATO.match(inicio, posicao) or DEFINICAO.match(inicio, posicao)
            or not re.search(r"[^\W\d_]{2}", titulo[:achados[0].start()])
            or _parece_requisito(MENCAO.sub(" ", titulo))):
        return None
    return {a[0] for a in achados}


def _definicoes_disfarcadas(doc, requisitos, donas):
    """Reprova item ou parágrafo que pareça definir RF/RNF sem o '### RF-001 nome'.

    Menção em texto corrido passa. Fora das seções de requisitos, citar um ID definido também passa.
    """
    inicio_de_bloco = True
    for linha in doc.linhas:
        comeca, inicio_de_bloco = inicio_de_bloco, bool(linha.nivel) or not linha.texto.strip()
        if linha.nivel or not linha.texto.strip():
            continue
        texto = limpo(unicodedata.normalize("NFKC", linha.texto[:LIMITE_NOME]))
        decoracao = DECORACAO.match(texto)
        achado = DEFINICAO.match(texto, decoracao.end())
        if not achado:
            continue
        # Linha que apenas continua um parágrafo só define se trouxer marcação ou separador.
        if not (comeca or decoracao[0].strip() or ITEM.match(texto)
                or APOS_ID.match(texto, achado.end())):
            continue
        ident = f"{achado[1].upper()}-{achado[2]}"
        if ident in requisitos and not donas.get(linha.numero, "").startswith("Requisitos"):
            continue
        doc.falha(linha.numero, "requisito-malformado",
                  f"requisito se define só com '### {ident} nome': {trecho(linha.texto.strip())}")


def _data(doc):
    achadas = []
    for linha in preambulo(doc.linhas):
        if linha.recuada:
            continue
        for parte in linha.texto.split("|"):
            valor = campo(parte, "Data de emissão")
            if valor is not None:
                achadas.append((linha.numero, valor))
    if len(achadas) != 1:
        numero = achadas[1][0] if achadas else 1
        doc.falha(numero, "data", "exige uma linha 'Data de emissão:' antes da primeira seção")
    for numero, valor in achadas:
        try:
            if not re.match(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z", valor):
                raise ValueError
            date.fromisoformat(valor)
        except ValueError:
            doc.falha(numero, "data", f"data inválida, use AAAA-MM-DD: {trecho(valor)}")


def _campo_do_requisito(doc, ident, cabecalho, bloco):
    if ident.startswith("RF-"):
        achado = doc.unico(bloco, "Prioridade", "prioridade", f"em {ident}", cabecalho)
        if achado and comparavel(achado[1]) not in PRIORIDADES:
            doc.falha(achado[0], "prioridade",
                      f"{ident}: prioridade deve ser alta, média ou baixa: {trecho(achado[1])}")
    else:
        achado = doc.unico(bloco, "Meta", "meta", f"em {ident}", cabecalho)
        if achado and (not re.search(r"[0-9]", achado[1]) or re.search(r"lacuna|tbd", achado[1], re.I)):
            doc.falha(achado[0], "meta",
                      f"{ident}: meta exige número, sem LACUNA ou TBD: {trecho(achado[1])}")


def _requisitos_do_prd(doc, obrigatorias):
    """Devolve {ID: linha do ###} dos requisitos bem formados e na seção certa."""
    donas = {l.numero: nome for nome, (_, corpo) in obrigatorias.items() for l in corpo}
    requisitos, vistos, atual, blocos, mencoes = {}, set(), None, [], []
    for linha in doc.linhas:
        if 0 < linha.nivel <= 3:
            atual = None
        citados = _mencoes(linha.titulo) if linha.nivel else None
        if citados:
            mencoes.append((linha, citados))
        if linha.nivel and not citados and _parece_requisito(linha.titulo):
            achado = REQUISITO.match(linha.titulo)
            if linha.nivel != 3 or not achado:
                doc.falha(linha.numero, "requisito-malformado",
                          f"use '### RF-001 nome' ou '### RNF-001 nome': {trecho(linha.titulo)}")
                continue
            ident = achado[1]
            secao = "Requisitos funcionais" if ident.startswith("RF-") else "Requisitos não funcionais"
            if ident in vistos:
                doc.falha(linha.numero, "requisito-repetido", f"ID repetido: {ident}")
            vistos.add(ident)
            if donas.get(linha.numero) != secao:
                doc.falha(linha.numero, "requisito-fora", f"{ident} fora da seção {secao}")
                continue
            requisitos.setdefault(ident, linha.numero)
            atual = []
            blocos.append((ident, linha.numero, atual))
        elif atual is not None:
            atual.append(linha)
    for ident, numero, bloco in blocos:
        _campo_do_requisito(doc, ident, numero, bloco)
    for linha, citados in mencoes:  # só aqui: o ID pode ser definido depois do título
        if not citados <= requisitos.keys():
            doc.falha(linha.numero, "requisito-malformado",
                      f"título cita requisito não definido: {trecho(linha.titulo)}")
    _definicoes_disfarcadas(doc, requisitos, donas)
    return requisitos


def validar_prd(arquivo, conteudo):
    """Devolve (erros, {ID do requisito: linha})."""
    doc = Documento(arquivo, conteudo)
    obrigatorias = doc.obrigatorias(SECOES_PRD)
    _data(doc)
    if "Escopo" in obrigatorias:
        cabecalho, corpo = obrigatorias["Escopo"]
        if not any(l.valor("Fora de escopo") for l in corpo):
            doc.falha(cabecalho.numero, "fora-de-escopo",
                      "Escopo exige 'Fora de escopo: <texto>' na mesma linha")
    requisitos = _requisitos_do_prd(doc, obrigatorias)
    if "Requisitos funcionais" in obrigatorias and not any(r.startswith("RF-") for r in requisitos):
        doc.falha(obrigatorias["Requisitos funcionais"][0].numero, "sem-rf", "exige ao menos um RF")
    if "Requisitos não funcionais" in obrigatorias and not any(r.startswith("RNF-") for r in requisitos):
        cabecalho, corpo = obrigatorias["Requisitos não funcionais"]
        if not any(l.valor("não se aplica") for l in corpo):
            doc.falha(cabecalho.numero, "sem-rnf", "exige um RNF ou 'não se aplica: <motivo>'")
    if "Critérios de aceitação" in obrigatorias:
        cabecalho, corpo = obrigatorias["Critérios de aceitação"]
        itens = (_item(l) for l in corpo if not l.recuada)
        if not any(i and (c[1] if (c := CAIXA.match(i[1])) else i[1]).strip() for i in itens):
            doc.falha(cabecalho.numero, "criterios", "exige ao menos um item de lista")
    return doc.erros, requisitos


# Card

def caminho_do_prd(raiz, doc):
    """Confere a linha `PRD:`; devolve o caminho POSIX normalizado ou None (erro registrado)."""
    antes = list(preambulo(doc.linhas))
    quantos = len(doc.erros)
    achado = doc.unico(antes, "PRD", "prd", "antes da primeira seção", 1)
    if not achado or len(doc.erros) != quantos:
        return None
    numero, valor = achado
    try:
        os.close(conferir_arquivo(raiz, valor))
    except (OSError, ValueError, RuntimeError):
        doc.falha(numero, "prd",
                  f"PRD deve ser arquivo legível, relativo à raiz e sem symlink: {trecho(valor)}")
        return None
    return str(PurePosixPath(valor))


def prd_declarado(arquivo, conteudo):
    """Caminho da única linha `PRD:` do preâmbulo, sem tocar no disco; None se ausente ou recusado."""
    doc = Documento(arquivo, conteudo)
    valores = [v for l in preambulo(doc.linhas) if (v := l.valor("PRD")) is not None]
    if len(valores) != 1:
        return None
    valor = valores[0]
    if not valor or valor.startswith("/") or "\\" in valor or "\0" in valor or ".." in valor.split("/"):
        return None
    return str(PurePosixPath(valor))


def _titulo(doc):
    util = next((l for l in doc.linhas if l.texto.strip()), None)
    achado = TITULO_CARD.match(util.texto) if util else None
    if not achado or not achado[2].strip():
        doc.falha(util.numero if util else 1, "titulo",
                  "a primeira linha útil deve ser '# T-001 [tema] texto'")
    elif PurePosixPath(doc.arquivo).name != achado[1] + ".md":
        doc.falha(util.numero, "titulo", f"o arquivo deve se chamar {achado[1]}.md")
    for linha in doc.linhas:
        if linha.nivel == 1 and linha is not util:
            doc.falha(linha.numero, "titulo", "o card tem um único título de nível 1")


def _requisitos_do_card(doc, cabecalho, corpo):
    listados = set()
    for linha in corpo:
        item = _item(linha)
        if not item or not CANDIDATO.match(item[1]):
            continue
        ident = item[1].split(maxsplit=1)[0].rstrip(":,.;")
        if ID_REQUISITO.match(ident):
            if not linha.recuada:
                listados.add(ident)
        else:
            doc.falha(linha.numero, "requisitos", f"ID de requisito inválido: {trecho(ident)}")
    if not listados:
        doc.falha(cabecalho.numero, "requisitos", "liste os requisitos em itens '- RF-001 ...'")
    return listados


def _casos(doc, cabecalho, corpo, listados):
    """Devolve [(linha, ID do caso, [IDs de requisito])] da tabela."""
    tabelas, dentro = [], False
    for linha in corpo:
        tem_barra = bool(BARRA.search(linha.texto))
        if tem_barra:
            if not dentro:
                tabelas.append([])
            partes = [] if linha.recuada else BARRA.split(linha.texto.strip())
            tabelas[-1].append((linha.numero, partes))
        dentro = tem_barra
    if len(tabelas) != 1:
        numero = tabelas[1][0][0] if tabelas else cabecalho.numero
        doc.falha(numero, "tabela", "Casos de teste exige exatamente uma tabela")
    if not tabelas:
        return []
    linhas = []
    for numero, partes in tabelas[0]:
        if len(partes) < 3 or partes[0] or partes[-1]:
            doc.falha(numero, "tabela", "linha da tabela sem '|' nas duas bordas ou recuada como código")
            linhas.append((numero, None))
        else:
            linhas.append((numero, [p.strip() for p in partes[1:-1]]))
    numero, celulas = linhas[0]
    if celulas is None or [unicodedata.normalize("NFC", c[:LIMITE_NOME]) for c in celulas] != COLUNAS:
        doc.falha(numero, "tabela", "cabeçalho esperado: | " + " | ".join(COLUNAS) + " |")
    separadora = linhas[1][1] if len(linhas) > 1 else None
    if (not separadora or len(separadora) != len(COLUNAS)
            or not all(CELULA_SEPARADORA.match(c) for c in separadora)):
        doc.falha(linhas[:2][-1][0], "tabela", "falta a linha separadora com 7 colunas")
    casos, vistos = [], set()
    for numero, celulas in linhas[2:]:
        if celulas is None:
            continue
        if len(celulas) != len(COLUNAS):
            doc.falha(numero, "tabela", f"o caso precisa de {len(COLUNAS)} colunas")
            continue
        vazias = [nome for nome, valor in zip(COLUNAS, celulas) if not valor]
        if vazias:
            doc.falha(numero, "celula-vazia", "célula vazia: " + ", ".join(vazias))
        ident, requisitos, categoria = celulas[:3]
        if not ID_CASO.match(ident):
            doc.falha(numero, "id-caso", f"ID de caso deve ser TC-001: {trecho(ident)}")
        elif ident in vistos:
            doc.falha(numero, "caso-repetido", f"caso repetido no card: {ident}")
        vistos.add(ident)
        pedidos = [r.strip() for r in requisitos.split(",")]
        for pedido in pedidos:
            if pedido not in listados:
                doc.falha(numero, "caso-requisito",
                          f"requisito não listado no card: {trecho(pedido)}")
                break
        if normalizar(categoria) not in CATEGORIAS:
            doc.falha(numero, "categoria", f"categoria inválida: {trecho(categoria)}")
        casos.append((numero, ident, [p for p in pedidos if ID_REQUISITO.match(p)]))
    if not casos:
        doc.falha(cabecalho.numero, "sem-caso", "a tabela precisa de ao menos um caso de teste")
    return casos


def _criterios(doc, cabecalho, corpo, identificadores):
    total = 0
    for linha in corpo:
        item = _item(linha)
        if not item:
            continue
        total += not linha.recuada
        caixa = CAIXA.match(item[1])
        if not caixa or not caixa[1].strip():
            doc.falha(linha.numero, "criterio", "critério deve ser '- [ ] texto' ou '- [x] texto'")
            continue
        citados = CITACAO.findall(caixa[1])
        inexistentes = [c for c in citados if c not in identificadores]
        if inexistentes:
            doc.falha(linha.numero, "criterio", f"caso inexistente: {trecho(inexistentes[0])}")
        elif not citados and not any(c.strip() for c in linha.codigos):
            doc.falha(linha.numero, "criterio", "o critério deve citar um TC ou um comando em crases")
    if not total:
        doc.falha(cabecalho.numero, "criterio", "exige ao menos um critério '- [ ]'")


def _nome(parte):
    """Nome comparável, sem marcação nem invisíveis; None se não parecer um único nome."""
    if len(parte) > LIMITE_NOME:
        return None
    nome = limpo(unicodedata.normalize("NFKC", parte))
    nome = "".join(c for c in nome if c not in "*_`~@").strip(" .:!?\"'()[]")
    separaveis = set(normalizar(INICIAL_E.sub(" ", nome)).split())
    nome = ABREVIACAO.sub(lambda a: a[1] if len(a[1]) > 1 or a[1].isupper() else a[0], nome)
    if not nome or not all(c in " -'’" or c.isalpha() and unicodedata.name(c, "").startswith("LATIN")
                           for c in nome):
        return None
    chave = normalizar(nome)
    palavras = set(chave.split())
    soletrado = all(len(p) == 1 for p in palavras) and "".join(chave.split()) in SOLETRADOS
    if (not palavras or chave in PLACEHOLDERS or soletrado or separaveis & SEPARADORES
            or palavras & {"tbd", "lacuna"}):
        return None
    return chave


def _responsaveis(doc, cabecalho, corpo):
    for linha in corpo:
        if linha.texto.strip() and all(linha.valor(r) is None for r in ("Implementa", "Revisa")):
            doc.falha(linha.numero, "responsaveis",
                      "a seção aceita só 'Implementa:' e 'Revisa:', com nomes por vírgula")
    nomes = []
    for rotulo in ("Implementa", "Revisa"):
        achado = doc.unico(corpo, rotulo, "responsaveis", "em Responsáveis", cabecalho.numero)
        grupo = set()
        if achado:
            partes = [p.strip() for p in achado[1].split(",") if p.strip()]
            if not partes:
                doc.falha(achado[0], "responsaveis", f"'{rotulo}:' sem nome")
            for parte in partes:
                nome = _nome(parte)
                if nome is None:
                    doc.falha(achado[0], "responsaveis",
                              f"nome inválido em '{rotulo}:' (separe por vírgula): {trecho(parte)}")
                else:
                    grupo.add(nome)
        nomes.append(grupo)
    if nomes[0] & nomes[1]:
        doc.falha(cabecalho.numero, "responsaveis", "quem implementa não pode revisar")


def regras_do_card(doc):
    """Regras do card, fora a linha `PRD:`; devolve os casos de teste."""
    _titulo(doc)
    obrigatorias = doc.obrigatorias(SECOES_CARD, com_codigo=("Como vamos provar",))
    listados, casos = set(), []
    if "Requisitos" in obrigatorias:
        listados = _requisitos_do_card(doc, *obrigatorias["Requisitos"])
    if "Layout esperado" in obrigatorias:
        cabecalho, corpo = obrigatorias["Layout esperado"]
        for linha in corpo:
            texto = linha.texto.strip().removeprefix("- ")
            if normalizar(texto.partition(":")[0]).startswith("nao se aplica") and not campo(
                    texto, "não se aplica"):
                doc.falha(linha.numero, "layout", "use 'não se aplica: <motivo>'")
    if "Casos de teste" in obrigatorias:
        casos = _casos(doc, *obrigatorias["Casos de teste"], listados)
    if "Critérios de aceite" in obrigatorias:
        _criterios(doc, *obrigatorias["Critérios de aceite"], {ident for _, ident, _ in casos})
    if "Como vamos provar" in obrigatorias:
        cabecalho, corpo = obrigatorias["Como vamos provar"]
        if not any(l.cercado.strip() or any(c.strip() for c in l.codigos) for l in corpo):
            doc.falha(cabecalho.numero, "comando", "exige comando em crases ou em bloco de código")
    if "Responsáveis" in obrigatorias:
        _responsaveis(doc, *obrigatorias["Responsáveis"])
    return casos


def validar_card(raiz, arquivo, conteudo):
    doc = Documento(arquivo, conteudo)
    caminho_do_prd(raiz, doc)
    regras_do_card(doc)
    return doc.erros


# Rastreabilidade

def rastrear(raiz, prd, cards):
    """Valida o PRD e os cards dele; todo requisito precisa de caso de teste em algum card."""
    erros, requisitos = validar_prd(prd, ler(raiz, prd))
    alvo = str(PurePosixPath(prd))
    do_prd, cobertos, vistos = 0, set(), set()
    for nome in listar(raiz, cards):
        if not (nome.startswith("T-") and nome.endswith(".md")):
            continue
        arquivo = f"{cards.rstrip('/')}/{nome}"
        if not NOME_CARD.match(nome):
            erros.append(erro(arquivo, 1, "nome-card", "card deve se chamar T-001.md (três dígitos)"))
            continue
        doc = Documento(arquivo, ler(raiz, str(PurePosixPath(cards) / nome), arquivo))
        caminho = caminho_do_prd(raiz, doc)
        if caminho is None:  # sem PRD legível não dá para saber de quem é o card
            erros.extend(doc.erros)
            continue
        if caminho != alvo:
            continue
        do_prd += 1
        casos = regras_do_card(doc)
        locais = set()
        for numero, ident, pedidos in casos:
            if ident in vistos:
                doc.falha(numero, "caso-repetido", f"caso já usado em outro card: {trecho(ident)}")
            locais.add(ident)
            for pedido in pedidos:
                if pedido in requisitos:
                    cobertos.add(pedido)
                else:
                    doc.falha(numero, "caso-orfao", f"requisito inexistente no PRD: {pedido}")
        vistos |= locais
        erros.extend(doc.erros)
    if not do_prd:
        erros.append(erro(cards, 1, "sem-card", "nenhum card aponta para este PRD"))
    elif do_prd > LIMITE_CARDS:
        erros.append(erro(cards, 1, "excesso-de-cards",
                          f"{do_prd} cards para o PRD; o máximo é {LIMITE_CARDS}"))
    for ident, numero in requisitos.items():
        if ident not in cobertos:
            erros.append(erro(prd, numero, "sem-cobertura", f"{ident} sem caso de teste nos cards"))
    return erros


# CLI

def executar(descricao, argumentos, validar, argv=None):
    """`argumentos` são (nome, opções) do argparse; `validar(args)` devolve a lista de erros."""
    parser = argparse.ArgumentParser(description=descricao, allow_abbrev=False)
    parser.add_argument("--raiz", default=".", help="Raiz do projeto (padrão: diretório atual).")
    parser.add_argument("--json", action="store_true", help="Saída em JSON.")
    for nome, opcoes in argumentos:
        parser.add_argument(nome, **opcoes)
    args = parser.parse_args(argv)
    try:
        erros, codigo = validar(args), None
    except ErroEntrada as falha:
        erros, codigo = [erro(falha.arquivo, 0, "entrada", str(falha))], 2
    except Exception as falha:  # falha inesperada é erro, nunca aprovação nem reprovação
        erros, codigo = [erro("", 0, "entrada", f"erro ao validar: {type(falha).__name__}")], 2
    if codigo is None:
        codigo = 1 if erros else 0
    if args.json:
        print(json.dumps({"valido": not erros, "erros": erros}))
        return codigo
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    for item in erros:
        print(f"{item['arquivo']}:{item['linha']}: {item['mensagem']}",
              file=sys.stderr if codigo == 2 else sys.stdout)
    if not erros:
        print("válido")
    return codigo
