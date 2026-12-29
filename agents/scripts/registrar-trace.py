#!/usr/bin/env python3
"""Trace estruturado do fluxo (INC-01): um evento JSON por linha em <raiz principal>/.puck/traces/<task>.jsonl.

Esquema 1, de campos fechados: só identificadores, enums, inteiros e caminhos relativos. Não há campo de
texto livre, então prompt, resposta, decisão e motivo não cabem no trace. Campo que o ponto de gravação não
observa fica nulo, nunca inferido. A classificação causal (CTX_MISSING etc.) não entra aqui.

Gravado por fluxo.py e registrar-gate.py, sob a trava do estado. Uso direto, só para cópias fora de .puck:
    registrar-trace.py validar --arquivo <caminho> [--task <id>]
Saída: 0 válido, 1 inválido, 2 erro de uso ou leitura.
"""

import argparse
import datetime
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import sys

VERSAO = 1
CAMPOS = ("versao_esquema", "seq", "ts", "task_id", "card_id", "fluxo", "etapa", "evento", "papel", "cliente",
          "modelo", "esforco", "skills", "arquivos", "tokens_in", "tokens_out", "gate", "gate_resultado", "head")
EVENTOS = ("iniciar", "avancar", "gate", "concluir", "decidir")
RESULTADOS = ("ok", "reprovado", "pendente")
ESFORCOS = ("minimal", "low", "medium", "high", "xhigh", "max")
ID_TAREFA = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,80}\Z")  # igual a validar-plano.ID_TAREFA
IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")
SHA_GIT = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
TS = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+00:00\Z")
PARTE = re.compile(r"[A-Za-z0-9._@+-]{1,100}\Z")
# N4 do Neo: campos que os hooks de cliente vão preencher passam por lista de permissão própria.
CLIENTES = ("claude", "codex", "gemini")  # mesmos nomes do monitor-tokens e das evidências (decisão de 12/12/2026)
MODELO = re.compile(r"(?:claude|gpt|gemini)-[a-z0-9][a-z0-9.-]{0,60}\Z|o[0-9]{1,2}(?:-[a-z0-9]{1,20})?\Z")
CARD = re.compile(r"T-[0-9]{3,6}\Z|[A-Z][A-Z0-9]{1,11}-[0-9]{1,6}\Z")
# Cópia de fluxo.SEGREDOS; a paridade é coberta por teste.
SEGREDOS = [
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----|-----BEGIN"),
]
NOMES_SEGREDO = re.compile(r"(?:\.env(?:\..*)?|id_(?:rsa|dsa|ecdsa|ed25519)|.*\.(?:pem|key|p12|pfx)"
                           r"|credentials(?:\.json)?|\.netrc|\.npmrc|\.pypirc)\Z", re.IGNORECASE)
PREFIXOS_FORA = (".git", ".puck")
LIMITE_LISTA = 200
LIMITE_CAMINHO = 300
LIMITE_LINHA = 16 * 1024
LIMITE_ARQUIVO = 4 * 1024 * 1024
LIMITE_TOKENS = 10 ** 12


def _carregar_segura():
    spec = importlib.util.spec_from_file_location("pasta_segura", Path(__file__).with_name("pasta_segura.py"))
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


SEGURA = _carregar_segura()


class TraceInvalido(Exception):
    """Evento ou arquivo de trace fora do esquema."""


def exigir(condicao, mensagem):
    if not condicao:
        raise TraceInvalido(mensagem)


def agora():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def sem_segredo(valor, campo):
    exigir(not any(p.search(valor) for p in SEGREDOS), f"{campo}: valor com forma de segredo")


def ident_ou_nulo(valor, campo, padrao=IDENT):
    if valor is None:
        return
    exigir(isinstance(valor, str) and padrao.match(valor), f"{campo}: identificador inválido")
    sem_segredo(valor, campo)


def caminho_valido(caminho):
    exigir(isinstance(caminho, str) and 0 < len(caminho) <= LIMITE_CAMINHO, "arquivos: caminho inválido")
    partes = caminho.split("/")
    exigir(all(PARTE.match(p) for p in partes) and not any(p in (".", "..") for p in partes),
           "arquivos: caminho fora do escopo")
    exigir(not any(p.casefold() in PREFIXOS_FORA for p in partes), "arquivos: caminho fora do escopo")
    exigir(not NOMES_SEGREDO.match(partes[-1]), "arquivos: caminho de segredo")
    sem_segredo(caminho, "arquivos")


def skill_valida(nome):
    exigir(nome is not None, "skills: item nulo")
    ident_ou_nulo(nome, "skills")


def inteiro_ou_nulo(valor, campo, minimo=0):
    if valor is None:
        return
    exigir(type(valor) is int and minimo <= valor <= LIMITE_TOKENS, f"{campo}: inteiro inválido")


def lista_ou_nula(valor, campo, conferir):
    if valor is None:
        return
    exigir(isinstance(valor, list) and len(valor) <= LIMITE_LISTA, f"{campo}: lista inválida")
    for item in valor:
        conferir(item)


def validar_evento(ev):
    exigir(isinstance(ev, dict) and set(ev) == set(CAMPOS), "campos fora do esquema")
    exigir(type(ev["versao_esquema"]) is int and ev["versao_esquema"] == VERSAO, "versao_esquema")
    exigir(type(ev["seq"]) is int and ev["seq"] >= 1, "seq inválido")
    exigir(isinstance(ev["ts"], str) and TS.match(ev["ts"]), "ts inválido")
    ident_ou_nulo(ev["task_id"], "task_id", ID_TAREFA)
    exigir(ev["task_id"] is not None, "task_id ausente")
    for campo in ("fluxo", "etapa"):
        exigir(ev[campo] is not None, f"{campo} ausente")
    for campo in ("card_id", "fluxo", "etapa", "papel", "cliente", "modelo", "gate"):
        ident_ou_nulo(ev[campo], campo)
    exigir(ev["cliente"] is None or ev["cliente"] in CLIENTES, "cliente fora da lista de permissão")
    exigir(ev["modelo"] is None or MODELO.match(ev["modelo"]), "modelo fora da lista de permissão")
    exigir(ev["card_id"] is None or CARD.match(ev["card_id"]), "card_id fora do formato permitido")
    exigir(ev["evento"] in EVENTOS, "evento inválido")
    exigir(ev["esforco"] is None or ev["esforco"] in ESFORCOS, "esforco inválido")
    lista_ou_nula(ev["skills"], "skills", skill_valida)
    lista_ou_nula(ev["arquivos"], "arquivos", caminho_valido)
    inteiro_ou_nulo(ev["tokens_in"], "tokens_in")
    inteiro_ou_nulo(ev["tokens_out"], "tokens_out")
    if ev["evento"] == "gate":
        exigir(ev["gate"] is not None and ev["gate_resultado"] in RESULTADOS, "gate sem nome ou resultado")
    else:
        exigir(ev["gate"] is None and ev["gate_resultado"] is None, "gate fora de evento gate")
    exigir(ev["head"] is None or (isinstance(ev["head"], str) and SHA_GIT.match(ev["head"])), "head inválido")
    return ev


def montar(task_id, fluxo, etapa, evento, **campos):
    """Evento com seq a definir na gravação; campos não informados ficam nulos."""
    desconhecidos = set(campos) - set(CAMPOS)
    exigir(not desconhecidos, f"campos fora do esquema: {sorted(desconhecidos)}")
    ev = dict.fromkeys(CAMPOS)
    ev.update(campos)
    ev.update(versao_esquema=VERSAO, seq=None, ts=agora(), task_id=task_id, fluxo=fluxo, etapa=etapa,
              evento=evento)
    return ev


def pasta_traces(principal, criar=False):
    """<principal>/.puck/traces aberta por descritor, sem symlink em nenhum componente; 0700 quando criado.

    Devolve uma PastaSegura (N5): leitura e gravação pelo trace usam o descritor, não o caminho."""
    try:
        return SEGURA.abrir(principal, ((".puck", 0o755), ("traces", 0o700)), criar=criar)
    except SEGURA.PastaInsegura as erro:
        raise TraceInvalido(str(erro).replace(f"{principal}/", "")) from None


def _abrir(caminho, flags, pasta=None):
    """Abre pelo caminho (cópias fora de .puck) ou pelo nome relativo ao descritor da pasta segura."""
    extra = os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    fd = pasta.abrir(caminho, flags | extra) if pasta is not None else os.open(caminho, flags | extra, 0o600)
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        os.close(fd)
        raise TraceInvalido("trace não é arquivo regular com um único vínculo")
    return fd


def interpretar(bruto, task):
    exigir(len(bruto) <= LIMITE_ARQUIVO, "trace grande demais")
    exigir(not bruto or bruto.endswith(b"\n"), "última linha incompleta")
    eventos = []
    for numero, linha in enumerate(bruto.splitlines(), 1):
        exigir(len(linha) <= LIMITE_LINHA, f"linha {numero}: grande demais")
        try:
            ev = json.loads(linha.decode("utf-8"), object_pairs_hook=_sem_duplicatas)
        except (ValueError, RecursionError) as erro:
            raise TraceInvalido(f"linha {numero}: JSON inválido") from erro
        try:
            validar_evento(ev)
        except TraceInvalido as erro:
            raise TraceInvalido(f"linha {numero}: {erro}") from None
        exigir(task is None or ev["task_id"] == task, f"linha {numero}: outra tarefa")
        exigir(ev["seq"] == numero, f"linha {numero}: seq fora de ordem")
        exigir(not eventos or (ev["task_id"] == eventos[0]["task_id"] and ev["ts"] >= eventos[-1]["ts"]),
               f"linha {numero}: tarefa ou horário inconsistente")
        eventos.append(ev)
    return eventos


def _sem_duplicatas(pares):
    chaves = [k for k, _ in pares]
    if len(chaves) != len(set(chaves)):
        raise ValueError("chave duplicada")
    return dict(pares)


def ler(caminho, task=None, pasta=None):
    """Lê o trace. Com `pasta` (PastaSegura), `caminho` é o nome do arquivo dentro dela."""
    try:
        fd = _abrir(caminho, os.O_RDONLY, pasta)
    except FileNotFoundError:
        raise
    except OSError as erro:  # symlink (ELOOP) ou sem permissão
        raise TraceInvalido(f"trace ilegível: {erro.strerror}") from erro
    with os.fdopen(fd, "rb") as arquivo:
        bruto = arquivo.read(LIMITE_ARQUIVO + 1)
    return interpretar(bruto, task)


def gravar(pasta, ev):
    """Acrescenta o evento com o próximo seq; o chamador segura a trava do estado. Devolve o seq."""
    task = ev["task_id"]
    exigir(isinstance(task, str) and ID_TAREFA.match(task), "task_id inválido")
    segura = hasattr(pasta, "abrir") and hasattr(pasta, "fd")  # PastaSegura (duck typing entre cargas)
    alvo = f"{task}.jsonl" if segura else Path(pasta) / f"{task}.jsonl"
    try:
        fd = _abrir(alvo, os.O_RDWR | os.O_CREAT | os.O_APPEND, pasta if segura else None)
    except OSError as erro:
        raise TraceInvalido(f"trace não abriu: {erro.strerror}") from erro
    with os.fdopen(fd, "r+b") as arquivo:
        arquivo.seek(0)
        anteriores = interpretar(arquivo.read(LIMITE_ARQUIVO + 1), task)
        os.fchmod(arquivo.fileno(), 0o600)  # só depois de confirmar que o conteúdo é um trace
        novo = dict(ev, seq=len(anteriores) + 1)
        if anteriores and novo["ts"] < anteriores[-1]["ts"]:
            novo["ts"] = anteriores[-1]["ts"]
        validar_evento(novo)
        linha = json.dumps(novo, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
        exigir(len(linha) <= LIMITE_LINHA, "evento grande demais")
        arquivo.write(linha)
        arquivo.flush()
        os.fsync(arquivo.fileno())
    return novo["seq"]


RETENCAO_DIAS = 90  # decisão do dono de 12/12/2026: 3 meses


def _coletar_vencidos(pasta, dias, hoje=None):
    """([(nome, (st_dev, st_ino))], ignorados) operando pelo descritor de PastaSegura."""
    limite = (hoje or datetime.datetime.now(datetime.timezone.utc)) - datetime.timedelta(days=dias)
    saida, ignorados = [], []
    nomes = sorted(n for n in pasta.nomes() if n.endswith(".jsonl"))
    for nome in nomes:
        try:
            st = os.stat(nome, dir_fd=pasta.fd, follow_symlinks=False)
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
                raise TraceInvalido("arquivo não regular ou com hardlink")
            eventos = ler(nome, Path(nome).stem, pasta=pasta)
        except (TraceInvalido, OSError):
            ignorados.append(nome)
            continue
        if not eventos or eventos[-1]["evento"] != "concluir":
            continue
        if datetime.datetime.fromisoformat(eventos[-1]["ts"]) < limite:
            saida.append((nome, (st.st_dev, st.st_ino)))
    return saida, ignorados


def vencidos(pasta, dias, hoje=None):
    """(vencidos, ignorados): nomes de traces cujo último evento é `concluir` há mais de `dias` dias; inválidos ficam."""
    itens, ignorados = _coletar_vencidos(pasta, dias, hoje)
    return [nome for nome, _ in itens], ignorados


def limpar(args):
    """Lista (padrão) ou apaga (--aplicar) traces de tarefas concluídas fora da janela de retenção."""
    pasta = pasta_traces(Path(args.raiz))
    if pasta is None:
        print("sem traces")
        return 0
    with pasta:
        itens, ignorados = _coletar_vencidos(pasta, args.dias)
        for nome, identidade in itens:
            if args.aplicar:
                try:
                    st = os.stat(nome, dir_fd=pasta.fd, follow_symlinks=False)
                    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or (st.st_dev, st.st_ino) != identidade:
                        ignorados.append(nome)
                        continue
                    os.unlink(nome, dir_fd=pasta.fd)
                except OSError:
                    ignorados.append(nome)
                    continue
            print(("apagado: " if args.aplicar else "vencido: ") + nome)
        for nome in ignorados:
            print(f"ignorado (inválido, conferir à mão): {nome}", file=sys.stderr)
        if itens and not args.aplicar:
            print(f"{len(itens)} trace(s) acima de {args.dias} dias; repita com --aplicar para apagar")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    comandos = parser.add_subparsers(dest="comando", required=True)
    p = comandos.add_parser("validar", allow_abbrev=False)
    p.add_argument("--arquivo", required=True)
    p.add_argument("--task")
    p = comandos.add_parser("limpar", allow_abbrev=False)
    p.add_argument("--raiz", default=".")
    p.add_argument("--dias", type=int, default=RETENCAO_DIAS)
    p.add_argument("--aplicar", action="store_true", help="apaga; sem esta opção só lista")
    args = parser.parse_args(argv)
    if args.comando == "limpar":
        if not 1 <= args.dias <= 3650:
            print("erro: --dias entre 1 e 3650", file=sys.stderr)
            return 2
        try:
            return limpar(args)
        except TraceInvalido as erro:
            print(f"erro: {erro}", file=sys.stderr)
            return 2
    if args.task is not None and not ID_TAREFA.match(args.task):
        print("erro: id de tarefa inválido", file=sys.stderr)
        return 2
    try:
        eventos = ler(args.arquivo, args.task)
    except FileNotFoundError:
        print("erro: arquivo inexistente", file=sys.stderr)
        return 2
    except TraceInvalido as erro:
        print(f"trace inválido: {erro}", file=sys.stderr)
        return 1
    print(f"trace válido: {len(eventos)} evento(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
