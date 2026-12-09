"""Consultas de leitura dos evals. O cliente só recebe dados selecionados pelo executor."""

import fnmatch
import importlib.util
from pathlib import Path
import time


FERRAMENTAS = {
    "Read": {"caminho"},
    "Grep": {"termos"},
    "Glob": {"padrao"},
    "acervo.buscar": {"termos"},
    "acervo.ler": {"caminho", "secao"},
}
LIMITE_CONSULTA = 400
LIMITE_TEXTO = 4096
LIMITE_ITENS = 32


def carregar_leitor():
    caminho = Path(__file__).resolve().parents[1] / "templates/acervo/acervo.py"
    spec = importlib.util.spec_from_file_location("puck_acervo_confiavel", caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


LEITOR = carregar_leitor()


def copiar_textos(repo, commit, *, repositorio_acervo=None):
    """Cópia em memória dos blobs regulares UTF-8. Links e metadados ficam de fora."""
    prazo = time.monotonic() + LEITOR.RUN_TIMEOUT
    arvore = LEITOR._git(repo, ["ls-tree", "-r", "-z", "--long", commit], prazo)
    caminhos = []
    total = 0
    for entrada in arvore.split(b"\0"):
        if not entrada:
            continue
        meta, nome = entrada.split(b"\t", 1)
        modo, tipo, _, tamanho = meta.split()
        if modo not in (b"100644", b"100755") or tipo != b"blob":
            continue
        caminho = nome.decode("utf-8")
        LEITOR._relative_path(caminho, "candidato")
        if any(parte.casefold() == ".git" for parte in caminho.split("/")):
            continue
        tamanho = int(tamanho)
        limite = LEITOR.MAX_LOCK if caminho == ".acervo.json" else LEITOR.MAX_FILE
        if not 0 <= tamanho <= limite:
            continue
        caminhos.append(caminho)
        total += tamanho
        if len(caminhos) > LEITOR.MAX_BATCH_RECORDS or total + len(caminhos) * 80 > LEITOR.MAX_TOTAL:
            raise LEITOR.AcervoError("candidato excede a capacidade da cópia de leitura")
    bruto = LEITOR._git_batch_blobs(repo, commit, caminhos, prazo) if caminhos else {}
    lock = LEITOR.ler_lock(bruto.pop(".acervo.json", b""), repositorio_acervo=repositorio_acervo)
    textos = {}
    for caminho, conteudo in bruto.items():
        if b"\0" not in conteudo:
            try:
                textos[caminho] = conteudo.decode("utf-8")
            except UnicodeDecodeError:
                continue
    return textos, lock


def preparar(repo, commit, vault, *, repositorio_acervo=None):
    try:
        textos, lock = copiar_textos(repo, commit, repositorio_acervo=repositorio_acervo)
        conteudo = LEITOR.ler_snapshot(lock, vault)
    except LEITOR.AcervoError as erro:
        raise ValueError("snapshot indisponível ou inválido") from erro
    return textos, lock, conteudo


def solicitar(pedido, base):
    if not isinstance(pedido, dict) or not isinstance(pedido.get("ferramenta"), str):
        raise ValueError("solicitação de consulta inválida")
    ferramenta = pedido["ferramenta"]
    argumentos = FERRAMENTAS.get(ferramenta)
    if (argumentos is None or pedido.keys() != argumentos | {"ferramenta"}
            or any(not isinstance(pedido[k], str) or len(pedido[k]) > LIMITE_CONSULTA for k in argumentos)):
        raise ValueError("consulta fora do contrato de leitura")
    textos, lock, conteudo = base
    lido = None
    try:
        if ferramenta == "Read":
            lido = pedido["caminho"]
            texto = textos[lido]
        elif ferramenta == "Grep":
            termos = pedido["termos"].strip().casefold()
            if not termos:
                raise ValueError("busca vazia")
            trechos = []
            for caminho, documento in textos.items():
                for i, linha in enumerate(documento.splitlines(), 1):
                    if termos in linha.casefold():
                        trechos.append(f"{caminho}:{i}: {linha[:200]}")
                        if len(trechos) == LIMITE_ITENS:
                            break
                if len(trechos) == LIMITE_ITENS:
                    break
            texto = "\n".join(trechos)
        elif ferramenta == "Glob":
            padrao = pedido["padrao"]
            texto = "\n".join([caminho for caminho in textos if fnmatch.fnmatchcase(caminho, padrao)][:LIMITE_ITENS])
        elif ferramenta == "acervo.buscar":
            texto = LEITOR.buscar(lock, conteudo, pedido["termos"], limite=5)
        else:
            caminho = pedido["caminho"]
            secao = pedido["secao"]
            texto = LEITOR.ler(lock, conteudo, caminho, sumario=not secao, secao=secao or None)
            lido = f"acervo:{caminho}"
    except (KeyError, LEITOR.AcervoError):
        return {"erro": "consulta indisponível no recorte autorizado"}, None, False
    if lido and (not lido.isprintable() or len(lido) > 208):
        lido = None
    return {"texto": texto[:LIMITE_TEXTO]}, lido, ferramenta == "acervo.buscar"
