#!/usr/bin/env python3
"""Quadro temporário de contexto da tarefa (.contexto/<id>.md, não versionado).

Subcomandos: novo <id> | ler <id> | anotar <id> <secao> <texto> | encerrar <id> [--registrar]
`encerrar --registrar` grava no coletor de tokens a entrega (início = criação do quadro, fim = agora) com o id da tarefa, para medir tokens por tarefa.
A raiz é o repositório git do diretório atual (ou --raiz).
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import stat
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from docflow import (acervo_lock_valid, atomic_json, key_path, lock_path, parse_config,
                     useful_projection, read_record, sha, state_dir, json_sem_duplicatas)

SECOES = [
    "Objetivo e aceite",
    "Decisões",
    "Arquivos",
    "Estado",
    "Donos",
    "Perguntas abertas",
    "Testes e CI",
    "Links",
]
LIMITE_LINHAS = 150
SEGREDOS = [
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----|-----BEGIN"),
]
ID_VALIDO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")


def raiz_repo(raiz):
    if raiz:
        return Path(raiz).resolve()
    try:
        saida = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        return Path(saida)
    except (subprocess.CalledProcessError, FileNotFoundError):
        return Path.cwd()


def caminho(raiz, tarefa):
    if not ID_VALIDO.match(tarefa):
        sys.exit(f"id inválido: {tarefa!r} (use letras, números, . _ -)")
    contexto = raiz / ".contexto"
    if contexto.is_symlink():
        sys.exit("recusado: .contexto não pode ser link simbólico")
    destino = contexto / f"{tarefa}.md"
    if destino.is_symlink():
        sys.exit("recusado: quadro não pode ser link simbólico")
    return destino


def ler_quadro(arq):
    try:
        fd = os.open(arq, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > 32 * 1024:
                sys.exit("recusado: quadro inválido ou grande demais")
            text = stream.read(32 * 1024 + 1)
            if len(text.encode("utf-8")) > 32 * 1024:
                sys.exit("recusado: quadro inválido ou grande demais")
            return text
    except OSError:
        sys.exit("recusado: não foi possível ler o quadro com segurança")


def checar_segredo(texto):
    for padrao in SEGREDOS:
        if padrao.search(texto):
            sys.exit("recusado: o texto parece conter segredo; remova antes de anotar")


def garantir_gitignore(raiz):
    arq = raiz / ".gitignore"
    atual = arq.read_text(encoding="utf-8") if arq.exists() else ""
    if any(l.strip() in (".contexto/", ".contexto") for l in atual.splitlines()):
        return
    sep = "" if not atual or atual.endswith("\n") else "\n"
    arq.write_text(atual + sep + ".contexto/\n", encoding="utf-8")


def agora():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sessao_atual(args):
    """(cliente, sessão) explícitos ou das variáveis do cliente; None se indisponível."""
    if args.sessao:
        return args.cliente or "claude", args.sessao
    for cliente, var in (("claude", "CLAUDE_CODE_SESSION_ID"), ("codex", "CODEX_THREAD_ID")):
        if os.environ.get(var):
            return cliente, os.environ[var]
    return None


def registrar(args, texto):
    """Melhor esforço: nunca impede o encerramento. Só metadados (ids, tempos e contagens), sem conteúdo do quadro."""
    atual = sessao_atual(args)
    if not atual:
        print("aviso: sessão não identificada (use --sessao); entrega não registrada", file=sys.stderr)
        return
    cliente, sessao = atual
    achou = re.search(r"<!-- inicio: (\S+) -->", texto)
    monitor = Path(args.monitor) if args.monitor else Path(__file__).with_name("monitor-tokens.py")
    base = [sys.executable, str(monitor), *(["--db", args.db] if args.db else []), "--cliente", cliente,
            "--sessao", sessao, "--tarefa", args.id]
    chamadas = []
    if achou:
        fluxo = base + ["--registrar-fluxo", "--fase", "entrega", "--inicio", achou.group(1), "--fim", agora()]
        if args.rodadas_revisao is not None:
            fluxo += ["--rodadas-revisao", str(args.rodadas_revisao)]
        if args.retrabalhos is not None:
            fluxo += ["--retrabalhos", str(args.retrabalhos)]
        chamadas.append(fluxo)
    else:
        print("aviso: quadro sem marca de início; fluxo não registrado", file=sys.stderr)
    if args.resultado:
        chamadas.append(base + ["--registrar-resultado", "--resultado", args.resultado])
    for chamada in chamadas:
        r = subprocess.run(chamada, capture_output=True, text=True)
        print(("registrado: " if r.returncode == 0 else "aviso: falhou: ") + (r.stdout or r.stderr).strip()[:200], file=sys.stderr)


def novo(args):
    raiz = raiz_repo(args.raiz)
    if args.principal and not parse_config(raiz):
        sys.exit("vínculo principal exige opt-in válido .puck-documentacao.json na raiz")
    arq = caminho(raiz, args.id)
    if arq.exists():
        sys.exit(f"já existe: {arq}")
    arq.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if arq.parent.is_symlink():
        sys.exit("recusado: .contexto não pode ser link simbólico")
    garantir_gitignore(raiz)
    corpo = f"# Tarefa {args.id}\n\n<!-- inicio: {agora()} -->\n\n" + "".join(f"## {s}\n\n" for s in SECOES)
    fd = os.open(arq, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(corpo)
    if args.principal:
        path = key_path(raiz, args.cliente, args.sessao, args.id)
        fd = lock_path(path)
        try:
            if path.exists() and read_record(path):
                sys.exit("já há vínculo privado para esta sessão e tarefa")
            atomic_json(path, {"version": 1, "task": args.id, "client": args.cliente,
                               "session_hash": sha(args.sessao),
                               "status": "aberto", "projection": ""})
        finally:
            os.close(fd)
    print(arq)


def ler(args):
    arq = caminho(raiz_repo(args.raiz), args.id)
    print(ler_quadro(arq), end="")


def achar_secao(nome):
    baixo = nome.strip().lower()
    for s in SECOES:
        if s.lower() == baixo or s.lower().startswith(baixo):
            return s
    sys.exit(f"seção desconhecida: {nome!r}. Use: {', '.join(SECOES)}")


def anotar(args):
    arq = caminho(raiz_repo(args.raiz), args.id)
    if not arq.exists():
        sys.exit(f"não existe: {arq}; rode 'novo' antes")
    checar_segredo(args.texto)
    secao = achar_secao(args.secao)
    autor = args.autor or os.environ.get("USER", "desconhecido")
    data = datetime.date.today().isoformat()
    linhas = ler_quadro(arq).splitlines()
    texto = " ".join(args.texto.split())
    nova = f"- [{data} {autor}] {texto}"
    idx = linhas.index(f"## {secao}")
    fim = idx + 1
    while fim < len(linhas) and not linhas[fim].startswith("## "):
        fim += 1
    # insere após a última linha não vazia da seção
    pos = fim
    while pos > idx + 1 and not linhas[pos - 1].strip():
        pos -= 1
    linhas.insert(pos, nova)
    saida = "\n".join(linhas).rstrip("\n") + "\n"
    # garante linha em branco antes do próximo cabeçalho
    saida = re.sub(r"([^\n])\n(## )", r"\1\n\n\2", saida)
    fd, temporario = tempfile.mkstemp(prefix=".contexto-", dir=arq.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(saida)
        os.replace(temporario, arq)
    finally:
        if os.path.exists(temporario):
            os.unlink(temporario)
    total = saida.count("\n")
    if total > LIMITE_LINHAS:
        print(f"aviso: quadro com {total} linhas (> {LIMITE_LINHAS}); comprima", file=sys.stderr)


def encerrar(args):
    arq = caminho(raiz_repo(args.raiz), args.id)
    texto = ler_quadro(arq)
    print(texto, end="")
    if args.cliente and args.sessao and parse_config(arq.parent.parent):
        projection = useful_projection(texto)
        if projection:
            aberto = key_path(arq.parent.parent, args.cliente, args.sessao, args.id)
            fd = lock_path(aberto)
            try:
                record = read_record(aberto)
                if record and record.get("status") == "aberto":
                    fechado = key_path(arq.parent.parent, args.cliente, args.sessao, args.id, sha(projection))
                    if not fechado.exists():
                        record.update(status="fechado", projection=projection, context_hash=sha(projection))
                        atomic_json(fechado, record)
                    aberto.unlink(missing_ok=True)
            finally:
                os.close(fd)
    elif args.cliente and args.sessao:
            aberto = key_path(arq.parent.parent, args.cliente, args.sessao, args.id)
            aberto.unlink(missing_ok=True)
    if getattr(args, "registrar", False):
        registrar(args, texto)
    arq.unlink()
    print(
        "\n(quadro apagado; registre UM handoff/nota no ai-memory só com decisões duráveis)",
        file=sys.stderr,
    )


def documentacao_ack(args):
    raiz = raiz_repo(args.raiz)
    path = localizar_vinculo(raiz, args.id)
    if not path:
        sys.exit("vínculo de documentação ausente ou ambíguo")
    fd = lock_path(path)
    try:
        record = read_record(path)
        if not record or record.get("status") != "solicitado":
            sys.exit("não há solicitação de documentação pendente para esta sessão e tarefa")
        if args.artefato and args.justificativa:
            sys.exit("use --artefato ou --justificativa, não ambos")
        if args.artefato:
            relativo = Path(args.artefato)
            if (relativo.is_absolute() or ".." in relativo.parts or not relativo.parts or len(args.artefato) > 512
                    or any(ord(ch) < 32 for ch in args.artefato)):
                sys.exit("artefato inválido ou fora do projeto")
            candidato = raiz / relativo
            try:
                resolvido = candidato.resolve(strict=True)
                resolvido.relative_to(raiz.resolve(strict=True))
            except (OSError, ValueError):
                sys.exit("artefato inválido ou fora do projeto")
            relativos = relativo.parts
            if (candidato.is_symlink() or any((raiz / Path(*relativos[:i])).is_symlink() for i in range(1, len(relativos)))
                    or ".git" in relativos or ".contexto" in relativos):
                sys.exit("artefato inválido")
            extensao = relativo.suffix.lower()
            eh_acervo = relativo.as_posix() == ".acervo.json"
            if extensao != ".md" and not eh_acervo:
                sys.exit("ack aceita somente Markdown ou .acervo.json")
            try:
                fd_artifact = os.open(candidato, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                with os.fdopen(fd_artifact, "rb") as stream:
                    info = os.fstat(stream.fileno())
                    limite = 256 * 1024 if eh_acervo else 1024 * 1024
                    if not stat.S_ISREG(info.st_mode) or info.st_size > limite:
                        sys.exit("artefato inválido ou grande demais")
                    conteudo = stream.read(limite + 1)
                    if len(conteudo) > limite:
                        sys.exit("artefato inválido ou grande demais")
            except OSError:
                sys.exit("artefato inválido")
            try:
                rastreado = subprocess.run(["git", "ls-files", "--error-unmatch", "--", relativo.as_posix()],
                                           cwd=raiz, capture_output=True, text=True, timeout=2, check=True)
            except (OSError, subprocess.SubprocessError):
                sys.exit("artefato precisa estar rastreado no índice Git; não houve git add automático")
            if rastreado.stdout.splitlines() != [relativo.as_posix()]:
                sys.exit("artefato precisa estar rastreado no índice Git")
            tipo = "markdown"
            if eh_acervo:
                if not args.fonte_acervo_verificada:
                    sys.exit("para .acervo.json, confirme antes a leitura da fonte fixada com --fonte-acervo-verificada")
                try:
                    valido = acervo_lock_valid(json_sem_duplicatas(conteudo.decode("utf-8")))
                except (UnicodeError, json.JSONDecodeError, ValueError):
                    valido = False
                if not valido:
                    sys.exit(".acervo.json não corresponde ao contrato de ponteiro do projeto")
                tipo = "acervo-lock"
            record.update(status="concluido", artifact=relativo.as_posix(),
                          artifact_type=tipo, artifact_sha256=hashlib.sha256(conteudo).hexdigest())
        elif args.justificativa in {"sem-atualizacao-util", "sem-documentacao-versionada", "sem-evidencia-suficiente"}:
            record.update(status="dispensado", justification=args.justificativa)
        else:
            sys.exit("informe --artefato válido ou uma --justificativa permitida")
        record.pop("projection", None)
        atomic_json(path, record)
    finally:
        os.close(fd)
    print("ack registrado")


def localizar_vinculo(raiz, tarefa):
    prefixo = sha(str(raiz.resolve()))[:32] + "-"
    achados = []
    for path in state_dir(raiz).glob(prefixo + "*-" + sha(tarefa)[:24] + "-*.json"):
        record = read_record(path)
        partes = path.stem.split("-")
        if (record and record.get("task") == tarefa and record.get("status") == "solicitado"
                and len(partes) == 5 and partes[1] == record["client"]
                and partes[3] == sha(tarefa)[:24]):
            achados.append(path)
    return achados[0] if len(achados) == 1 else None


def documentacao_contexto(args):
    path = localizar_vinculo(raiz_repo(args.raiz), args.id)
    record = read_record(path) if path else None
    if not record or record.get("status") != "solicitado" or not record.get("projection"):
        sys.exit("contexto fechado indisponível ou ambíguo")
    print(record["projection"])


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--raiz", help="raiz do repositório (padrão: git toplevel)")
    sub = p.add_subparsers(dest="cmd", required=True)
    for nome, fn in (("novo", novo), ("ler", ler), ("encerrar", encerrar)):
        s = sub.add_parser(nome)
        s.add_argument("id")
        if nome == "novo":
            s.add_argument("--principal", action="store_true", help="vincula a tarefa à sessão principal identificada explicitamente")
            s.add_argument("--cliente", choices=("claude", "codex"))
            s.add_argument("--sessao", help="ID explícito da sessão principal; não inferido do ambiente")
        if nome == "encerrar":
            s.add_argument("--registrar", action="store_true", help="registrar a entrega no coletor de tokens")
            s.add_argument("--cliente", choices=("claude", "codex"))
            s.add_argument("--sessao", help="padrão: CLAUDE_CODE_SESSION_ID ou CODEX_THREAD_ID")
            s.add_argument("--resultado", choices=("aceito", "retrabalho", "bloqueado"))
            s.add_argument("--rodadas-revisao", type=int)
            s.add_argument("--retrabalhos", type=int)
            s.add_argument("--monitor", help=argparse.SUPPRESS)
            s.add_argument("--db", help=argparse.SUPPRESS)
        s.set_defaults(fn=fn)
    s = sub.add_parser("documentacao-ack", help="concluir ou dispensar solicitação de documentação")
    s.add_argument("id")
    s.add_argument("--artefato", help="arquivo de documentação versionado no projeto")
    s.add_argument("--fonte-acervo-verificada", action="store_true",
                   help="atesta que a fonte foi lida pelo leitor fixado antes de confirmar .acervo.json")
    s.add_argument("--justificativa", choices=("sem-atualizacao-util", "sem-documentacao-versionada", "sem-evidencia-suficiente"))
    s.set_defaults(fn=documentacao_ack)
    s = sub.add_parser("documentacao-contexto", help="mostrar somente a projeção útil fechada da tarefa")
    s.add_argument("id")
    s.set_defaults(fn=documentacao_contexto)
    s = sub.add_parser("anotar")
    s.add_argument("id")
    s.add_argument("secao")
    s.add_argument("texto")
    s.add_argument("--autor")
    s.set_defaults(fn=anotar)
    args = p.parse_args(argv)
    if getattr(args, "principal", False) and (not args.cliente or not args.sessao):
        p.error("--principal requer --cliente e --sessao explícitos")
    if getattr(args, "principal", False) and len(args.sessao) > 256:
        p.error("--sessao excede o limite")
    args.fn(args)


if __name__ == "__main__":
    main()
