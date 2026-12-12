#!/usr/bin/env python3
"""Quadro temporário de contexto da tarefa (.contexto/<id>.md, não versionado).

Subcomandos: novo <id> [--task-id T --fase F [--categoria C] --orcamento-respostas N --orcamento-contexto N] | ler <id> | anotar <id> <secao> <texto> | encerrar <id> --resultado R [--registrar]
`novo` grava `--task-id` e `--fase` no quadro (opcionais por compatibilidade com chamadas antigas, mas o Oráculo deve informá-los; sem eles há aviso e a medição usa o id do quadro e a fase "entrega"). `encerrar` exige `--resultado`.
`encerrar --registrar` grava no coletor de tokens a entrega (início = criação do quadro, fim = agora) com o id da tarefa, para medir tokens por tarefa.
`--fase overhead` (infra, gates, avaliação ou coordenação, via `--categoria`) separa o custo que não entrega a mudança da implementação. O orçamento por tarefa (`--orcamento-respostas`, `--orcamento-contexto`) fica gravado no quadro como teto da ficha de delegação.
`novo` grava o início e `encerrar` o fim (UTC); `--registrar` envia ao coletor id da tarefa, fase, início, fim e duração.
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

from docflow import (acervo_lock_valid, atomic_json, git_seguro, key_path, lock_path, parse_config,
                     useful_projection, read_record, sha, json_sem_duplicatas,
                     delete_record, open_project_file)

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
SESSAO_VALIDA = re.compile(r"(?:[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}|thread_[A-Za-z0-9_-]{1,121})\Z")
FASES = ("refinamento", "planejamento", "implementacao", "validacao", "revisao", "entrega", "overhead")
CATEGORIAS_OVERHEAD = ("infra", "gates", "avaliacao", "coordenacao")
RESULTADOS = ("aceito", "retrabalho", "bloqueado")
REVISAO_VALIDA = re.compile(r"[0-9a-f]{64}\Z")


def raiz_repo(raiz):
    if raiz:
        return Path(raiz).resolve()
    try:
        saida = git_seguro(["rev-parse", "--show-toplevel"], Path.cwd()).stdout.strip()
        return Path(saida)
    except (subprocess.SubprocessError, OSError):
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


def sessao_documentacao_valida(cliente, sessao):
    if cliente not in {"claude", "codex"} or not isinstance(sessao, str) or not SESSAO_VALIDA.fullmatch(sessao):
        return False
    variavel = "CLAUDE_CODE_SESSION_ID" if cliente == "claude" else "CODEX_THREAD_ID"
    ambiente = os.environ.get(variavel)
    return ambiente is None or ambiente == sessao


def identidade_documentacao_valida(tarefa, cliente, sessao, revisao):
    return (isinstance(tarefa, str) and ID_VALIDO.fullmatch(tarefa) is not None
            and sessao_documentacao_valida(cliente, sessao)
            and isinstance(revisao, str) and REVISAO_VALIDA.fullmatch(revisao) is not None)


def registro_solicitado_confere(registro, tarefa, cliente, sessao, revisao):
    return (registro is not None and registro.get("status") == "solicitado"
            and registro.get("version") == 1 and type(registro.get("version")) is int
            and registro.get("task") == tarefa and registro.get("client") == cliente
            and registro.get("session_hash") == sha(sessao)
            and registro.get("context_hash") == revisao
            and isinstance(registro.get("projection"), str) and bool(registro["projection"])
            and sha(registro["projection"]) == revisao)


def caminho_solicitacao(raiz, tarefa, cliente, sessao, revisao):
    if not identidade_documentacao_valida(tarefa, cliente, sessao, revisao):
        sys.exit("identidade da solicitação inválida ou divergente da sessão atual")
    path = key_path(raiz, cliente, sessao, tarefa, revisao)
    esperado = (f"{sha(str(raiz.resolve()))[:32]}-{cliente}-{sha(sessao)[:32]}-"
                f"{sha(tarefa)[:24]}-{revisao[:32]}.json")
    if path.name != esperado:
        sys.exit("nome do vínculo privado inválido")
    return path


def ler_quadro(raiz, tarefa):
    try:
        fd = open_project_file(raiz, f".contexto/{tarefa}.md", os.O_RDONLY)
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


def segundos_entre(inicio, fim):
    try:
        t0 = datetime.datetime.strptime(inicio, "%Y-%m-%dT%H:%M:%SZ")
        t1 = datetime.datetime.strptime(fim, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return None
    return max(0, int((t1 - t0).total_seconds()))


def registrar(args, texto, fim=None):
    """Melhor esforço: nunca impede o encerramento. Só metadados (ids, tempos e contagens), sem conteúdo do quadro."""
    atual = sessao_atual(args)
    if not atual:
        print("aviso: sessão não identificada (use --sessao); entrega não registrada", file=sys.stderr)
        return
    cliente, sessao = atual
    achou = re.search(r"<!-- inicio: (\S+) -->", texto)
    id_tarefa = args.id
    id_gravado = re.search(r"<!-- task-id: (\S+) -->", texto)
    if id_gravado and ID_VALIDO.fullmatch(id_gravado.group(1)):
        id_tarefa = id_gravado.group(1)
    fase_gravada = re.search(r"<!-- fase: (\S+) -->", texto)
    fase = fase_gravada.group(1) if fase_gravada and fase_gravada.group(1) in FASES else "entrega"
    categoria = re.search(r"<!-- categoria: (\S+) -->", texto)
    categoria = categoria.group(1) if categoria and categoria.group(1) in CATEGORIAS_OVERHEAD else None
    if fase == "overhead" and not categoria:
        print("aviso: fase overhead sem categoria válida no quadro; fluxo não registrado", file=sys.stderr)
        achou = None
    fim = fim or agora()
    monitor = Path(args.monitor) if args.monitor else Path(__file__).with_name("monitor-tokens.py")
    base = [sys.executable, str(monitor), *(["--db", args.db] if args.db else []), "--cliente", cliente,
            "--sessao", sessao, "--tarefa", id_tarefa]
    chamadas = []
    if achou:
        fluxo = base + ["--registrar-fluxo", "--fase", fase, "--inicio", achou.group(1), "--fim", fim]
        duracao = segundos_entre(achou.group(1), fim)
        if duracao is not None:
            fluxo += ["--duracao-segundos", str(duracao)]
        if fase == "overhead":
            fluxo += ["--categoria", categoria]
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
    if args.principal and not sessao_documentacao_valida(args.cliente, args.sessao):
        sys.exit("sessão principal inválida ou divergente do cliente atual")
    arq = caminho(raiz, args.id)
    if arq.exists():
        sys.exit(f"já existe: {arq}")
    arq.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if arq.parent.is_symlink():
        sys.exit("recusado: .contexto não pode ser link simbólico")
    garantir_gitignore(raiz)
    marcas = f"<!-- inicio: {agora()} -->\n"
    if args.fase == "overhead" and not args.categoria:
        sys.exit(f"--fase overhead exige --categoria ({'|'.join(CATEGORIAS_OVERHEAD)})")
    if args.categoria and args.fase != "overhead":
        sys.exit("--categoria só é aceita com --fase overhead")
    for nome, valor in (("orcamento-respostas", args.orcamento_respostas), ("orcamento-contexto", args.orcamento_contexto)):
        if valor is not None:
            if valor < 1:
                sys.exit(f"--{nome} deve ser positivo")
            marcas += f"<!-- {nome}: {valor} -->\n"
    if args.categoria:
        marcas += f"<!-- categoria: {args.categoria} -->\n"
    if args.task_id:
        marcas += f"<!-- task-id: {args.task_id} -->\n"
    if args.fase:
        marcas += f"<!-- fase: {args.fase} -->\n"
    if not args.task_id or not args.fase:
        faltam = " e ".join(n for n, v in (("--task-id", args.task_id), ("--fase", args.fase)) if not v)
        print(f"aviso: faltam {faltam}; a medição por tarefa/fase usará o id do quadro e a fase 'entrega'. "
              f"O Oráculo deve informar ambos: novo <id> --task-id <T-n> --fase <{'|'.join(FASES)}>", file=sys.stderr)
    corpo = f"# Tarefa {args.id}\n\n{marcas}\n" + "".join(f"## {s}\n\n" for s in SECOES)
    fd = open_project_file(raiz, f".contexto/{args.id}.md", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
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
    raiz = raiz_repo(args.raiz)
    caminho(raiz, args.id)
    print(ler_quadro(raiz, args.id), end="")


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
    linhas = ler_quadro(arq.parent.parent, args.id).splitlines()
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
    raiz = raiz_repo(args.raiz)
    arq = caminho(raiz, args.id)
    if args.cliente and args.sessao and parse_config(raiz) and not sessao_documentacao_valida(args.cliente, args.sessao):
        sys.exit("sessão principal inválida ou divergente do cliente atual")
    texto = ler_quadro(raiz, args.id)
    fim = agora()
    print(texto, end="")
    print(f"<!-- fim: {fim} -->")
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
                    delete_record(aberto)
            finally:
                os.close(fd)
    elif args.cliente and args.sessao:
            aberto = key_path(arq.parent.parent, args.cliente, args.sessao, args.id)
            delete_record(aberto)
    if getattr(args, "registrar", False):
        registrar(args, texto, fim)
    arq.unlink()
    print(
        "\n(quadro apagado; estado e próximo passo vão para o handoff, que é de uso único; decisão com motivo"
        " e armadilha vão para página durável — decisions/ ou gotchas/, skill ai-memory-durable-pages — ou ADR"
        " no repositório)",
        file=sys.stderr,
    )


def documentacao_ack(args):
    raiz = raiz_repo(args.raiz)
    path = caminho_solicitacao(raiz, args.id, args.cliente, args.sessao, args.revisao)
    fd = lock_path(path)
    try:
        record = read_record(path)
        if not registro_solicitado_confere(record, args.id, args.cliente, args.sessao, args.revisao):
            sys.exit("solicitação ausente, encerrada ou divergente da identidade explícita")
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
                fd_artifact = open_project_file(raiz, relativo, os.O_RDONLY)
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
                rastreado = git_seguro(["ls-files", "--error-unmatch", "--", relativo.as_posix()], raiz)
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


def documentacao_contexto(args):
    raiz = raiz_repo(args.raiz)
    path = caminho_solicitacao(raiz, args.id, args.cliente, args.sessao, args.revisao)
    fd = lock_path(path)
    try:
        record = read_record(path)
        if not registro_solicitado_confere(record, args.id, args.cliente, args.sessao, args.revisao):
            sys.exit("contexto fechado ausente, encerrado ou divergente da identidade explícita")
        projection = record["projection"]
    finally:
        os.close(fd)
    print(projection)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--raiz", help="raiz do repositório (padrão: git toplevel)")
    sub = p.add_subparsers(dest="cmd", required=True)
    for nome, fn in (("novo", novo), ("ler", ler), ("encerrar", encerrar)):
        s = sub.add_parser(nome)
        s.add_argument("id")
        if nome == "novo":
            s.add_argument("--task-id", help="id da tarefa para o coletor de tokens (ex.: T-12); recomendado")
            s.add_argument("--fase", choices=FASES, help="fase do fluxo registrada ao encerrar; recomendada")
            s.add_argument("--categoria", choices=CATEGORIAS_OVERHEAD, help="categoria do overhead; obrigatória com --fase overhead")
            s.add_argument("--orcamento-respostas", type=int, help="teto de respostas da tarefa (ficha de delegação)")
            s.add_argument("--orcamento-contexto", type=int, help="teto de contexto em tokens da tarefa (ficha de delegação)")
            s.add_argument("--principal", action="store_true", help="vincula a tarefa à sessão principal identificada explicitamente")
            s.add_argument("--cliente", choices=("claude", "codex"))
            s.add_argument("--sessao", help="ID explícito da sessão principal; não inferido do ambiente")
        if nome == "encerrar":
            s.add_argument("--registrar", action="store_true", help="registrar a entrega no coletor de tokens")
            s.add_argument("--cliente", choices=("claude", "codex"))
            s.add_argument("--sessao", help="padrão: CLAUDE_CODE_SESSION_ID ou CODEX_THREAD_ID")
            s.add_argument("--resultado", choices=RESULTADOS, help="obrigatório: como a tarefa terminou")
            s.add_argument("--rodadas-revisao", type=int)
            s.add_argument("--retrabalhos", type=int)
            s.add_argument("--monitor", help=argparse.SUPPRESS)
            s.add_argument("--db", help=argparse.SUPPRESS)
        s.set_defaults(fn=fn)
    s = sub.add_parser("documentacao-ack", help="concluir ou dispensar solicitação de documentação")
    s.add_argument("id")
    s.add_argument("--cliente", choices=("claude", "codex"), required=True)
    s.add_argument("--sessao", required=True, help="ID explícito da sessão principal")
    s.add_argument("--revisao", required=True, help="SHA-256 da projeção útil recebida no Stop")
    s.add_argument("--artefato", help="arquivo de documentação versionado no projeto")
    s.add_argument("--fonte-acervo-verificada", action="store_true",
                   help="atesta que a fonte foi lida pelo leitor fixado antes de confirmar .acervo.json")
    s.add_argument("--justificativa", choices=("sem-atualizacao-util", "sem-documentacao-versionada", "sem-evidencia-suficiente"))
    s.set_defaults(fn=documentacao_ack)
    s = sub.add_parser("documentacao-contexto", help="mostrar somente a projeção útil fechada da tarefa")
    s.add_argument("id")
    s.add_argument("--cliente", choices=("claude", "codex"), required=True)
    s.add_argument("--sessao", required=True, help="ID explícito da sessão principal")
    s.add_argument("--revisao", required=True, help="SHA-256 da projeção útil recebida no Stop")
    s.set_defaults(fn=documentacao_contexto)
    s = sub.add_parser("anotar")
    s.add_argument("id")
    s.add_argument("secao")
    s.add_argument("texto")
    s.add_argument("--autor")
    s.set_defaults(fn=anotar)
    args = p.parse_args(argv)
    if getattr(args, "task_id", None) and not ID_VALIDO.fullmatch(args.task_id):
        p.error("--task-id inválido (use letras, números, . _ -)")
    if args.cmd == "encerrar" and not args.resultado:
        p.error("encerrar exige --resultado. Ex.: encerrar <id> --registrar --resultado aceito "
                f"({'|'.join(RESULTADOS)}); o quadro não foi apagado")
    if getattr(args, "principal", False) and (not args.cliente or not args.sessao):
        p.error("--principal requer --cliente e --sessao explícitos")
    if getattr(args, "principal", False) and len(args.sessao) > 256:
        p.error("--sessao excede o limite")
    if getattr(args, "cmd", None) in {"documentacao-contexto", "documentacao-ack"} and not identidade_documentacao_valida(
            args.id, args.cliente, args.sessao, args.revisao):
        p.error("identidade de documentação inválida ou divergente da sessão atual")
    args.fn(args)


if __name__ == "__main__":
    main()
