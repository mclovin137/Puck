#!/usr/bin/env python3
"""Máquina de estados do fluxo, sem modelo. Estado em <raiz principal>/.puck/estado/ (fora do Git).

Subcomandos: iniciar, etapa-atual, autoria-contexto, avancar, resumo, concluir, decidir, trace, validar-fluxos.
Cada mudança de estado acrescenta um evento a <raiz principal>/.puck/traces/<task>.jsonl (registrar-trace.py).
Sem --task, usa a tarefa ativa da branch atual. Saída: 0 ok, 1 recusado, 2 erro.
"""

import argparse
from contextlib import contextmanager
import datetime
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unicodedata

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

from docflow import git_executavel, git_seguro, json_sem_duplicatas  # noqa: E402


def _carregar(nome, arquivo):
    spec = importlib.util.spec_from_file_location(nome, AQUI / arquivo)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


plano_mod = _carregar("validar_plano", "validar-plano.py")
classificador = _carregar("classificar_mudanca", "classificar-mudanca.py")
trace_mod = _carregar("registrar_trace", "registrar-trace.py")
especificacao_mod = _carregar("especificacao_fluxo", "especificacao.py")

# Instalado: ~/.agents/fluxos/<nome>.json (a pasta ao lado de scripts/).
PASTA_FLUXOS = AQUI.parent / "fluxos"
ID_TAREFA = plano_mod.ID_TAREFA
ID_ETAPA = re.compile(r"[a-z0-9][a-z0-9-]{0,40}\Z")
SHA_GIT = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
# Cópia de contexto-tarefa.py; a paridade é coberta por teste.
SEGREDOS = [
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----|-----BEGIN"),
]
# gate -> vínculo exigido
CATALOGO = {"plano-valido": None, "testes-falham-antes": "head", "testes-passam": "arvore",
            "escopo-do-plano": "arvore", "ci-rapida": "head", "parecer-sem-bloqueante": "head",
            "prd-valido": "arvore", "cards-validos": "arvore", "rastreabilidade": "arvore",
            "fronteiras": "arvore", "adr-aceito": "arvore"}
BASES = ("dev", "main", "master")
ATIVOS = ("em_andamento", "needs_decision")
STATUS = ATIVOS + ("concluida", "abandonada")
PERMISSOES = {"push", "pr-create", "pr-merge"}
NIVEIS = classificador.NIVEIS
CAMPOS_ESTADO = ("versao_esquema", "task_id", "fluxo", "fluxo_def", "fluxo_sha256", "base", "base_sha",
                 "gates_origem", "branch", "criado_em", "atualizado_em", "nivel", "status", "etapa_atual",
                 "tentativas", "gates", "decisoes", "plano_sha256", "pr")
CAMPOS_GATE = ("gate", "etapa", "argv", "espera", "codigo_saida", "ok", "pendente", "saida_sha256", "log",
               "inicio", "fim", "head", "arvore", "relatorio_sha256", "revisor", "pr_base")
CAMPOS_DECISAO = ("etapa", "decisao", "alternativas", "motivo", "custo_aceito", "papel", "aprovado_por",
                  "fontes", "trace", "em", "concedidas")
TENTATIVAS_PADRAO = 3
LIMITE_CAMPO = 500
LIMITE_REGISTRO = 4096
LIMITE_ESTADO = 2 * 1024 * 1024
LIMITE_RESUMO = 40
GIT_PRAZO = 20


class ErroFluxo(Exception):
    """Erro (exit 2): nada é registrado."""


class Recusa(ErroFluxo):
    """Pedido recusado pelas regras do fluxo (exit 1)."""


def agora():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def sha_bytes(dados):
    return hashlib.sha256(dados).hexdigest()


def sha_definicao(definicao):
    return sha_bytes(json.dumps(definicao, sort_keys=True, ensure_ascii=False).encode("utf-8"))


def ler_json(bruto, rotulo):
    try:
        return json_sem_duplicatas(bruto.decode("utf-8"))
    except (ValueError, RecursionError) as erro:
        raise ErroFluxo(f"{rotulo}: JSON inválido") from erro


def exigir(condicao, mensagem):
    if not condicao:
        raise ErroFluxo(mensagem)


# --- Git ---------------------------------------------------------------------------------------------

def git(raiz, *args):
    try:
        return git_seguro(list(args), raiz, timeout=GIT_PRAZO).stdout
    except (OSError, subprocess.SubprocessError, UnicodeError) as erro:
        detalhe = (getattr(erro, "stderr", None) or str(erro)).strip()[:300]
        raise ErroFluxo(f"git {args[0]} falhou: {detalhe}") from erro


def raizes(cwd=None):
    """(raiz da worktree, raiz principal). A principal é o pai do git common dir."""
    cwd = Path(cwd or os.getcwd())
    raiz = Path(git(cwd, "rev-parse", "--show-toplevel").rstrip("\n"))
    comum = Path(git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir").rstrip("\n"))
    exigir(comum.name == ".git", "git common dir não se chama .git; layout não suportado")
    return raiz, comum.parent


def branch_atual(raiz):
    """Nome da branch ou None com HEAD destacado."""
    return git(raiz, "rev-parse", "--symbolic-full-name", "HEAD").strip().partition("refs/heads/")[2] or None


def cabeca(raiz):
    return (git(raiz, "rev-parse", "--verify", "HEAD^{commit}").strip(),
            git(raiz, "rev-parse", "--verify", "HEAD^{tree}").strip())


def ambiente_usuario():
    """Ambiente do usuário sem as variáveis que redirecionam o repositório, o índice ou o alvo do gh."""
    fora = {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_COMMON_DIR",
            "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GH_REPO", "GH_HOST"}
    return {k: v for k, v in os.environ.items() if k not in fora}


def exigir_arvore_limpa(raiz, quando):
    """Git normal do usuário (respeita autocrlf e filtros), sem índice temporário."""
    try:
        saida = subprocess.run(
            [git_executavel(), "-c", "core.fsmonitor=false", "status", "--porcelain=v1", "-z",
             "--untracked-files=all", "--ignore-submodules=none"],
            cwd=raiz, env=ambiente_usuario(), stdin=subprocess.DEVNULL, capture_output=True, check=True,
            timeout=120).stdout
    except (OSError, subprocess.SubprocessError) as erro:
        raise ErroFluxo("git status falhou") from erro
    if not saida:
        return
    partes = iter(saida.decode("utf-8", errors="replace").split("\0"))
    sujos = []
    for parte in partes:
        if parte:
            sujos.append(repr(parte[3:])[1:-1])
            if parte[0] in "RC":
                next(partes, None)
    raise Recusa(f"árvore suja {quando} ({len(sujos)}):\n  " + "\n  ".join(sujos[:20]))


def arquivos_do_diff(raiz, base_sha):
    """Caminhos alterados desde o merge-base com a base congelada, sem detecção de rename."""
    origem = git(raiz, "merge-base", base_sha, "HEAD").strip()
    saida = git(raiz, "diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--ignore-submodules=none",
                "--name-only", "-z", f"{origem}..HEAD", "--")
    return sorted(p for p in saida.split("\0") if p)


# --- Configuração versionada ------------------------------------------------------------------------

def existe_no_commit(raiz, sha, caminho):
    saida = git(raiz, "ls-tree", "-z", sha, "--", caminho)
    if not saida:
        return False
    exigir(saida.split(" ", 1)[0] in ("100644", "100755"), f"{caminho} na base não é arquivo regular")
    return True


def ler_versionado(raiz, base_sha, caminho, bootstrap):
    """Lê da base congelada; a árvore só vale em bootstrap e quando o caminho falta na base."""
    if existe_no_commit(raiz, base_sha, caminho):
        return git(raiz, "show", f"{base_sha}:{caminho}").encode("utf-8")
    exigir(bootstrap, f"{caminho} ausente na base congelada")
    try:
        return plano_mod.ler_bytes_projeto(raiz, caminho)
    except (OSError, ValueError) as erro:
        raise ErroFluxo(f"{caminho} ausente ou ilegível na base e na árvore") from erro


def validar_comando(item, rotulo, campos):
    exigir(isinstance(item, dict) and set(item) == campos, f"{rotulo}: chaves inválidas")
    argv, prazo = item["argv"], item["timeout_s"]
    exigir(isinstance(argv, list) and argv and all(isinstance(a, str) and "\0" not in a for a in argv)
           and argv[0], f"{rotulo}: argv deve ser lista de textos")
    exigir(type(prazo) is int and 1 <= prazo <= 3600, f"{rotulo}: timeout_s de 1 a 3600")


def config_gates(raiz, base_sha, bootstrap, conhecidos):
    dados = ler_json(ler_versionado(raiz, base_sha, ".puck/gates.json", bootstrap), ".puck/gates.json")
    chaves = {"versao_esquema", "testes", "extras", "revisores_criticos", "politica_classificacao", "checks"}
    opcionais = {"autoria_parecer", "exigir_especificacao", "dispensa_arquitetura"}
    exigir(isinstance(dados, dict) and chaves <= set(dados) <= chaves | opcionais,
           "gates.json: chaves inválidas")
    exigir(type(dados.get("exigir_especificacao", False)) is bool,
           "gates.json: exigir_especificacao deve ser booleano")
    if "dispensa_arquitetura" in dados:
        motivo = dados["dispensa_arquitetura"]
        exigir(isinstance(motivo, str) and 10 <= len(motivo.strip()) <= 300
               and not any(unicodedata.category(c) in ("Cc", "Cf") for c in motivo),
               "gates.json: dispensa_arquitetura precisa de motivo com 10 a 300 caracteres")
    exigir(type(dados.get("autoria_parecer", False)) is bool,
           "gates.json: autoria_parecer deve ser booleano")
    exigir(type(dados["versao_esquema"]) is int and dados["versao_esquema"] == 1, "gates.json: versão")
    testes = dados["testes"]
    opcionais = {"codigos_falha", "base_verde"} & set(testes) if isinstance(testes, dict) else set()
    validar_comando(testes, "testes", {"argv", "timeout_s"} | opcionais)
    # v1.11.0 (T4): vermelho só por asserção (códigos declarados) e suíte verde na base, ambos opcionais.
    if "codigos_falha" in testes:
        codigos = testes["codigos_falha"]
        exigir(isinstance(codigos, list) and codigos
               and all(type(c) is int and 1 <= c <= 255 and c not in (126, 127) for c in codigos)
               and len(codigos) == len(set(codigos)),
               "gates.json: codigos_falha deve listar códigos de 1 a 255, sem 126 e 127")
    exigir(type(testes.get("base_verde", False)) is bool,
           "gates.json: base_verde deve ser booleano")
    revisores = dados["revisores_criticos"]
    exigir(isinstance(revisores, list) and revisores
           and all(isinstance(r, str) and r in conhecidos for r in revisores),
           "gates.json: revisores_criticos inválido")
    checks = dados["checks"]
    exigir(isinstance(checks, list) and checks and all(isinstance(c, str) and c.strip() for c in checks),
           "gates.json: checks deve listar os nomes dos checks exigidos")
    politica = dados["politica_classificacao"]
    exigir(isinstance(politica, str) and politica and not politica.startswith(("/", "-"))
           and ".." not in politica.split("/"), "gates.json: politica_classificacao inválida")
    exigir(isinstance(dados["extras"], dict), "gates.json: extras deve ser objeto")
    # Chave de extras é uma etapa conhecida por algum fluxo instalado (nunca integrar).
    etapas = {e["id"] for d in definicoes().values() for e in d["etapas"]} - {"integrar"}
    vistos = set(CATALOGO)
    for etapa, itens in dados["extras"].items():
        exigir(etapa in etapas and isinstance(itens, list), f"gates.json: extras de etapa inválida: {etapa}")
        for item in itens:
            validar_comando(item, "extra", {"id", "argv", "timeout_s"})
            ident = item["id"]
            exigir(isinstance(ident, str) and ID_ETAPA.match(ident) and ident not in vistos,
                   "gates.json: id de extra inválido ou repetido")
            vistos.add(ident)
    return dados


CARD_DA_TAREFA = re.compile(r"T-[0-9]{3}\Z")
ADR_ACEITO = re.compile(r"^status:\s*aceit[oa]\s*$", re.M | re.I)
PASTAS_ESPECIFICACAO = ("docs/hld", "docs/adr", "docs/prd", "docs/cards")


def conferir_especificacao(raiz, base_sha, task, config):
    """v1.15.0 (D1/D2): arquitetura → PRD → card da tarefa, conferidos na base congelada (não na árvore local)."""
    if not CARD_DA_TAREFA.match(task):
        raise Recusa("exigir_especificacao: a tarefa precisa usar o id do card (T-NNN) para achar docs/cards/<id>.md")
    nomes = [n for n in git(raiz, "ls-tree", "-r", "--name-only", base_sha, "--", *PASTAS_ESPECIFICACAO).splitlines()
             if n.endswith(".md") and n.count("/") == 2]
    exigir(len(nomes) <= especificacao_mod.LIMITE_ENTRADAS, "especificação: arquivos demais na base")
    falta = []
    with tempfile.TemporaryDirectory(prefix="puck-especificacao-") as tmp:
        raiz_tmp = Path(tmp)
        conteudos = {}
        for nome in nomes:
            texto = git(raiz, "show", f"{base_sha}:{nome}")
            exigir(len(texto.encode("utf-8")) <= especificacao_mod.LIMITE_BYTES, f"especificação: {nome} grande demais")
            destino = raiz_tmp / nome
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(texto, encoding="utf-8")
            conteudos[nome] = texto
        hlds = [n for n in conteudos if n.startswith("docs/hld/")]
        adrs = [n for n in conteudos if n.startswith("docs/adr/") and ADR_ACEITO.search(conteudos[n][:2000])]
        if not hlds and not adrs and not config.get("dispensa_arquitetura"):
            falta.append("arquitetura: nenhum HLD em docs/hld/ nem ADR com status aceito em docs/adr/ "
                         "(ou dispensa_arquitetura com motivo no gates.json)")
        prds = [n for n in conteudos if n.startswith("docs/prd/")]
        if not prds:
            falta.append("PRD: nenhum em docs/prd/")
        for nome in prds:
            erros, _ = especificacao_mod.validar_prd(nome, conteudos[nome])
            if erros:
                falta.append(f"PRD {nome}: {erros[0]['mensagem']} (linha {erros[0]['linha']})")
        card = f"docs/cards/{task}.md"
        if card not in conteudos:
            falta.append(f"card: {card} ausente na base")
        else:
            erros = especificacao_mod.validar_card(raiz_tmp, card, conteudos[card])
            if erros:
                falta.append(f"card {card}: {erros[0]['mensagem']} (linha {erros[0]['linha']})")
    if falta:
        raise Recusa("especificação incompleta na base (exigir_especificacao):\n- " + "\n- ".join(falta))


def politica_da_base(raiz, estado, config):
    bruto = ler_versionado(raiz, estado["base_sha"], config["politica_classificacao"],
                           estado["gates_origem"] == "bootstrap")
    with tempfile.NamedTemporaryFile(suffix=".json") as copia:
        copia.write(bruto)
        copia.flush()
        try:
            return classificador.ler_politica(copia.name)
        except ValueError as erro:
            raise ErroFluxo(f"política de classificação inválida: {erro}") from erro


def configuracao(raiz, estado):
    """(gates.json, política) da base congelada."""
    config = config_gates(raiz, estado["base_sha"], estado["gates_origem"] == "bootstrap",
                          plano_mod.papeis().CONHECIDOS)
    return config, politica_da_base(raiz, estado, config)


def nivel_de(caminhos, piso, politica):
    """Maior nível entre o piso, a classificação dos caminhos e a regra de caminho sensível."""
    if not caminhos:
        return piso
    try:
        nivel = classificador.classificar(caminhos, piso, politica)["nivel_efetivo"]
    except ValueError as erro:
        raise ErroFluxo(f"classificação falhou: {erro}") from erro
    return "critica" if any(plano_mod.sensivel(c) for c in caminhos) else nivel


# --- Definição de fluxo ------------------------------------------------------------------------------

def validar_fluxo(dados, nome):
    conhecidos = plano_mod.papeis().CONHECIDOS
    exigir(isinstance(dados, dict) and set(dados) == {"versao_esquema", "nome", "etapas"},
           f"{nome}: chaves inválidas")
    exigir(type(dados["versao_esquema"]) is int and dados["versao_esquema"] == 1 and dados["nome"] == nome,
           f"{nome}: versão ou nome inválido")
    etapas = dados["etapas"]
    exigir(isinstance(etapas, list) and etapas and all(isinstance(e, dict) for e in etapas),
           f"{nome}: etapas inválidas")
    ids, gates, autores = [], [], []
    for etapa in etapas:
        exigir({"id", "gates"} <= set(etapa) <= {"id", "papel", "papeis", "skill", "gates", "tentativas",
               "autor", "permite"} and ("papel" in etapa) != ("papeis" in etapa),
               f"{nome}: etapa com chaves inválidas")
        ident = etapa["id"]
        exigir(isinstance(ident, str) and ID_ETAPA.match(ident) and ident not in ids,
               f"{nome}: id de etapa inválido ou repetido")
        ids.append(ident)
        papeis = etapa.get("papeis", [etapa.get("papel")])
        exigir(isinstance(papeis, list) and papeis
               and all(isinstance(p, str) and p in conhecidos for p in papeis), f"{nome}/{ident}: papel")
        exigir("skill" not in etapa or isinstance(etapa["skill"], str) and etapa["skill"],
               f"{nome}/{ident}: skill")
        exigir(isinstance(etapa["gates"], list)
               and all(isinstance(g, str) and g in CATALOGO for g in etapa["gates"]),
               f"{nome}/{ident}: gate fora do catálogo")
        gates.extend(etapa["gates"])
        tentativas = etapa.get("tentativas", TENTATIVAS_PADRAO)
        exigir(type(tentativas) is int and 1 <= tentativas <= 5, f"{nome}/{ident}: tentativas de 1 a 5")
        if "autor" in etapa:
            exigir(etapa["autor"] is True and "papel" in etapa, f"{nome}/{ident}: autor inválido")
            autores.append(etapa["papel"])
        permite = etapa.get("permite", [])
        exigir(isinstance(permite, list) and all(isinstance(p, str) and p in PERMISSOES for p in permite),
               f"{nome}/{ident}: permite inválido")
    exigir(len(autores) == 1, f"{nome}: exatamente uma etapa autor")
    exigir(len(gates) == len(set(gates)), f"{nome}: cada gate pertence a uma única etapa")
    exigir(ids[-1] == "integrar", f"{nome}: a última etapa é integrar")
    exigir({"ci-rapida", "parecer-sem-bloqueante"} <= set(gates), f"{nome}: ci-rapida e parecer obrigatórios")
    for etapa in etapas:
        if "plano-valido" in etapa["gates"]:
            exigir(etapa["id"] == "refinar", f"{nome}: plano-valido só em refinar")
        if "parecer-sem-bloqueante" in etapa["gates"]:
            exigir(autores[0] not in etapa.get("papeis", [etapa.get("papel")]),
                   f"{nome}: autor não pode revisar")
    exigir("escopo-do-plano" not in gates or "plano-valido" in gates, f"{nome}: escopo exige plano")
    return dados


def definicao_instalada(nome):
    exigir(isinstance(nome, str) and ID_ETAPA.match(nome), "nome de fluxo inválido")
    try:
        bruto = plano_mod.ler_bytes(PASTA_FLUXOS / f"{nome}.json")
    except OSError as erro:
        raise ErroFluxo(f"fluxo não instalado: {nome}") from erro
    return validar_fluxo(ler_json(bruto, nome), nome)


def definicoes():
    nomes = sorted(p.stem for p in PASTA_FLUXOS.glob("*.json"))
    exigir(nomes, "nenhum fluxo instalado")
    return {nome: definicao_instalada(nome) for nome in nomes}


def etapa_de(estado, ident):
    return next(e for e in estado["fluxo_def"]["etapas"] if e["id"] == ident)


def posicao(estado, ident):
    return [e["id"] for e in estado["fluxo_def"]["etapas"]].index(ident)


def papeis_da_etapa(etapa):
    return etapa.get("papeis", [etapa.get("papel")])


def limite(estado, ident):
    concedidas = sum(d["concedidas"] for d in estado["decisoes"] if d["etapa"] == ident)
    return etapa_de(estado, ident).get("tentativas", TENTATIVAS_PADRAO) + concedidas


# --- Estado em disco ---------------------------------------------------------------------------------

def pasta_estado(principal, criar=False):
    """<principal>/.puck/estado, sem symlink em nenhum componente; 0700 quando criado."""
    pasta = principal
    for nome, modo in ((".puck", 0o755), ("estado", 0o700)):
        pasta = pasta / nome
        if criar and not os.path.lexists(pasta):
            pasta.mkdir(mode=modo, exist_ok=True)
        if not os.path.lexists(pasta):
            return None
        exigir(stat.S_ISDIR(pasta.lstat().st_mode), f"recusado: {pasta} não é diretório real")
    if criar:
        os.chmod(pasta, 0o700)
    return pasta


def ignorar_estado(principal):
    exclude = principal / ".git" / "info" / "exclude"
    exigir(not exclude.is_symlink() and not exclude.parent.is_symlink(), "info/exclude é symlink")
    exclude.parent.mkdir(exist_ok=True)
    for linha in (b".puck/estado/", b".puck/traces/"):
        atual = exclude.read_bytes() if exclude.exists() else b""
        if linha not in atual.splitlines():
            with exclude.open("ab") as destino:
                destino.write((b"" if not atual or atual.endswith(b"\n") else b"\n") + linha + b"\n")
    git(principal, "check-ignore", "-q", "--", ".puck/estado/sonda.json")
    git(principal, "check-ignore", "-q", "--", ".puck/traces/sonda.jsonl")


def emitir(principal, estado, evento, etapa=None, **campos):
    """Acrescenta um evento ao trace depois de gravar o estado. Falha avisa e não desfaz o estado;
    `fluxo.py trace` aponta a divergência. Só fatos observados aqui; o resto do esquema fica nulo."""
    try:
        ident = etapa or estado["etapa_atual"]
        skill = etapa_de(estado, ident).get("skill")
        ev = trace_mod.montar(estado["task_id"], estado["fluxo"], ident, evento,
                              skills=[skill] if isinstance(skill, str) else None, **campos)
        pasta = trace_mod.pasta_traces(principal, criar=True)
        ignorar_estado(principal)  # tarefa iniciada antes desta versão também fica fora do Git
        trace_mod.gravar(pasta, ev)
    except (trace_mod.TraceInvalido, OSError, ErroFluxo, StopIteration) as erro:
        print(f"aviso: trace não gravado ({erro}); confira com fluxo.py trace", file=sys.stderr)


@contextmanager
def trava(principal, criar=False):
    pasta = pasta_estado(principal, criar)
    if pasta is None:
        raise Recusa("não há tarefa neste repositório (use fluxo.py iniciar)")
    fd = os.open(pasta / ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield pasta
    finally:
        os.close(fd)


def validar_estado(estado, task):
    def texto_ou_nulo(valor):
        return valor is None or isinstance(valor, str)
    exigir(isinstance(estado, dict) and set(estado) == set(CAMPOS_ESTADO), "estado: campos inválidos")
    exigir(estado["versao_esquema"] == 1 and estado["task_id"] == task, "estado: versão ou task_id")
    exigir(all(isinstance(estado[c], str) for c in ("fluxo", "branch", "criado_em", "atualizado_em")),
           "estado: texto inválido")
    exigir(estado["base"] in BASES and isinstance(estado["base_sha"], str)
           and SHA_GIT.match(estado["base_sha"]), "estado: base inválida")
    exigir(estado["gates_origem"] in ("base", "bootstrap") and estado["status"] in STATUS
           and estado["nivel"] in tuple(NIVEIS), "estado: origem, status ou nível inválido")
    validar_fluxo(estado["fluxo_def"], estado["fluxo"])
    exigir(estado["fluxo_sha256"] == sha_definicao(estado["fluxo_def"]), "estado: fluxo_def adulterado")
    ids = [e["id"] for e in estado["fluxo_def"]["etapas"]]
    exigir(estado["etapa_atual"] in ids, "estado: etapa_atual inválida")
    exigir(isinstance(estado["tentativas"], dict)
           and all(k in ids and type(v) is int and v >= 0 for k, v in estado["tentativas"].items()),
           "estado: tentativas inválidas")
    exigir(isinstance(estado["gates"], list), "estado: gates inválidos")
    for g in estado["gates"]:
        exigir(isinstance(g, dict) and set(g) == set(CAMPOS_GATE) and g["etapa"] in ids
               and isinstance(g["gate"], str) and type(g["ok"]) is bool and type(g["pendente"]) is bool
               and isinstance(g["head"], str) and isinstance(g["arvore"], str)
               and texto_ou_nulo(g["revisor"]) and texto_ou_nulo(g["pr_base"]),
               "estado: registro de gate inválido")
    exigir(isinstance(estado["decisoes"], list), "estado: decisões inválidas")
    for d in estado["decisoes"]:
        exigir(isinstance(d, dict) and set(d) == set(CAMPOS_DECISAO) and d["etapa"] in ids
               and type(d["concedidas"]) is int and 0 <= d["concedidas"] <= 3
               and all(isinstance(d[c], str) for c in ("decisao", "motivo", "papel"))
               and isinstance(d["alternativas"], list), "estado: registro de decisão inválido")
    exigir(texto_ou_nulo(estado["plano_sha256"]) and (estado["pr"] is None or type(estado["pr"]) is int),
           "estado: plano ou pr inválido")
    return estado


def carregar(pasta, task):
    exigir(isinstance(task, str) and ID_TAREFA.match(task), f"id de tarefa inválido: {task!r}")
    try:
        fd = os.open(pasta / f"{task}.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError as erro:
        raise Recusa(f"tarefa inexistente: {task}") from erro
    with os.fdopen(fd, "rb") as arquivo:
        exigir(stat.S_ISREG(os.fstat(arquivo.fileno()).st_mode), "estado não é arquivo regular")
        bruto = arquivo.read(LIMITE_ESTADO + 1)
    exigir(len(bruto) <= LIMITE_ESTADO, "estado grande demais")
    return validar_estado(ler_json(bruto, f"estado de {task}"), task)


def gravar(pasta, estado):
    """Escrita atômica 0600; o chamador segura a trava."""
    estado["atualizado_em"] = agora()
    validar_estado(estado, estado["task_id"])
    destino = pasta / f"{estado['task_id']}.json"
    exigir(not destino.is_symlink(), "recusado: estado é symlink")
    fd, temporario = tempfile.mkstemp(dir=pasta, prefix=".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as arquivo:
            json.dump(estado, arquivo, ensure_ascii=False, indent=1)
            arquivo.flush()
            os.fsync(arquivo.fileno())
        os.replace(temporario, destino)
    finally:
        if os.path.exists(temporario):
            os.unlink(temporario)


def tarefa_da_branch(pasta, branch):
    """Tarefa ativa da branch (ou None). Qualquer estado inválido é erro."""
    achadas = []
    for arquivo in sorted(pasta.glob("*.json")):
        if arquivo.name.startswith("."):
            continue
        estado = carregar(pasta, arquivo.stem)
        if estado["branch"] == branch and estado["status"] in ATIVOS:
            achadas.append(estado)
    exigir(len(achadas) <= 1, f"mais de uma tarefa ativa na branch {branch}")
    return achadas[0] if achadas else None


def tarefa_pedida(pasta, task, raiz):
    if task:
        return carregar(pasta, task)
    branch = branch_atual(raiz)
    estado = tarefa_da_branch(pasta, branch) if branch else None
    if estado is None:
        raise Recusa("nenhuma tarefa ativa nesta branch; informe --task")
    return estado


# --- Gates registrados -------------------------------------------------------------------------------

def gates_da_etapa(estado, config, ident):
    """[(gate, vínculo)] do fluxo mais os extras, que são sempre vinculados à árvore."""
    proprios = [(g, CATALOGO[g]) for g in etapa_de(estado, ident)["gates"]]
    return proprios + [(x["id"], "arvore") for x in config["extras"].get(ident, [])]


def pareceres(estado, head):
    """Último parecer de cada revisor para o commit."""
    return {g["revisor"]: g for g in estado["gates"]
            if g["gate"] == "parecer-sem-bloqueante" and g["head"] == head}


def pendencia_parecer(estado, config, head):
    ultimos = pareceres(estado, head)
    if not ultimos:
        return "nenhum parecer para o commit atual"
    reprovados = sorted(r for r, g in ultimos.items() if not g["ok"])
    if reprovados:
        return "parecer com bloqueante: " + ", ".join(reprovados)
    if estado["nivel"] == "critica":
        ausentes = sorted(set(config["revisores_criticos"]) - set(ultimos))
        if ausentes:
            return "revisor obrigatório ausente: " + ", ".join(ausentes)
    return None


def pendencia_gate(estado, config, gate, vinculo, head, arvore):
    """None quando o gate vale agora; senão o motivo."""
    if gate == "parecer-sem-bloqueante":
        return pendencia_parecer(estado, config, head)
    registros = [g for g in estado["gates"] if g["gate"] == gate]
    if not registros:
        return "sem registro"
    ultimo = registros[-1]
    if not ultimo["ok"]:
        return "pendente" if ultimo["pendente"] else "reprovado"
    if vinculo == "head" and ultimo["head"] != head:
        return "registrado em outro commit"
    if vinculo == "arvore" and ultimo["arvore"] != arvore:
        return "registrado em outra árvore"
    return None


def pendencias_para_sair(estado, config, raiz):
    """Gates da etapa atual e, das etapas anteriores, os de árvore e a ci-rapida."""
    head, arvore = cabeca(raiz)
    atual = estado["etapa_atual"]
    faltas = []
    for etapa in estado["fluxo_def"]["etapas"][:posicao(estado, atual) + 1]:
        for gate, vinculo in gates_da_etapa(estado, config, etapa["id"]):
            if etapa["id"] != atual and vinculo != "arvore" and gate != "ci-rapida":
                continue
            motivo = pendencia_gate(estado, config, gate, vinculo, head, arvore)
            if motivo is None and gate == "plano-valido":
                if sha_bytes(ler_plano(raiz, estado["task_id"])) != estado["plano_sha256"]:
                    motivo = "plano mudou depois do gate"
            if motivo:
                faltas.append(f"{gate}: {motivo}")
    return faltas


def ler_plano(raiz, task):
    try:
        return plano_mod.ler_bytes_projeto(raiz, f".contexto/{task}-plano.json")
    except (OSError, ValueError) as erro:
        raise ErroFluxo(f"plano ausente ou ilegível: .contexto/{task}-plano.json") from erro


def consultar_gh(raiz, *args, prazo=60):
    """(código, stdout, stderr) do gh encontrado em PATH absoluto."""
    caminho = os.pathsep.join(p for p in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(p))
    gh = shutil.which("gh", path=caminho)
    exigir(gh, "gh não encontrado")
    try:
        r = subprocess.run([gh, *args], cwd=raiz, env=ambiente_usuario(), stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=prazo)
    except (OSError, subprocess.SubprocessError) as erro:
        raise ErroFluxo(f"gh falhou: {erro}") from erro
    return r.returncode, r.stdout, r.stderr.decode("utf-8", errors="replace")


# --- Registro de decisão -----------------------------------------------------------------------------

def campo(nome, valor):
    if len(valor) > LIMITE_CAMPO:
        raise Recusa(f"{nome}: máximo de {LIMITE_CAMPO} caracteres")
    if any(unicodedata.category(c) in ("Cc", "Cf", "Cs", "Zl", "Zp") for c in valor):
        raise Recusa(f"{nome}: caractere de controle não permitido")
    if any(p.search(valor) for p in SEGREDOS):
        raise Recusa(f"{nome}: o texto parece conter segredo; remova antes de registrar")
    return valor.strip()


def decisao(etapa, texto, papel, motivo=None, alternativas=None, custo=None, aprovado_por=None, fontes=None,
            trace=None, concedidas=0):
    if not texto or not texto.strip():
        raise Recusa("--decisao é obrigatória")
    if not papel or papel not in plano_mod.papeis().CONHECIDOS | {"dono"}:
        raise Recusa("--papel é obrigatório: um papel conhecido ou dono")

    def um(nome, valor, rotulo):
        return campo(nome, valor or "") or f"{rotulo} não registrado"

    def varios(nome, valores, rotulo):
        limpos = [v for v in (campo(nome, x) for x in valores or []) if v]
        return limpos or [f"{rotulo} não registradas"]

    registro = {
        "etapa": etapa, "decisao": campo("--decisao", texto), "papel": papel,
        "alternativas": varios("--alternativa", alternativas, "alternativas"),
        "motivo": um("--motivo", motivo, "motivo"),
        "custo_aceito": um("--custo", custo, "custo aceito"),
        "aprovado_por": um("--aprovado-por", aprovado_por, "aprovador"),
        "fontes": varios("--fonte", fontes, "fontes"), "trace": um("--trace", trace, "trace"),
        "em": agora(), "concedidas": concedidas,
    }
    if len(json.dumps(registro, ensure_ascii=False).encode("utf-8")) > LIMITE_REGISTRO:
        raise Recusa("registro de decisão acima de 4 KB")
    return registro


# --- Subcomandos -------------------------------------------------------------------------------------

def iniciar(args):
    raiz, principal = raizes()
    exigir(ID_TAREFA.match(args.task), f"id de tarefa inválido: {args.task!r}")
    exigir(args.base in BASES, "base deve ser dev, main ou master")
    definicao = definicao_instalada(args.fluxo)
    branch = branch_atual(raiz)
    if branch is None:
        raise Recusa("HEAD destacado")
    if branch in BASES:
        raise Recusa(f"não inicie tarefa na branch {branch}")
    base_sha = git(raiz, "rev-parse", "--verify", f"refs/remotes/origin/{args.base}^{{commit}}").strip()
    presente = existe_no_commit(raiz, base_sha, ".puck/gates.json")
    conhecidos = plano_mod.papeis().CONHECIDOS
    config = config_gates(raiz, base_sha, not presente, conhecidos)
    if args.fluxo == "desenvolvimento" and config.get("exigir_especificacao"):
        conferir_especificacao(raiz, base_sha, args.task, config)
    politica_presente = existe_no_commit(raiz, base_sha, config["politica_classificacao"])
    estado = dict.fromkeys(CAMPOS_ESTADO)
    estado.update({
        "versao_esquema": 1, "task_id": args.task, "fluxo": args.fluxo, "fluxo_def": definicao,
        "fluxo_sha256": sha_definicao(definicao), "base": args.base, "base_sha": base_sha,
        "gates_origem": "base" if presente and politica_presente else "bootstrap", "branch": branch,
        "criado_em": agora(), "nivel": "leve", "status": "em_andamento",
        "etapa_atual": definicao["etapas"][0]["id"], "tentativas": {}, "gates": [], "decisoes": []})
    politica_da_base(raiz, estado, config)
    revisores = next(papeis_da_etapa(e) for e in definicao["etapas"] if "parecer-sem-bloqueante" in e["gates"])
    exigir(set(config["revisores_criticos"]) <= set(revisores),
           "gates.json: revisor crítico fora dos papéis da revisão")
    pasta_estado(principal, criar=True)
    ignorar_estado(principal)
    with trava(principal) as pasta:
        if tarefa_da_branch(pasta, branch):
            raise Recusa(f"a branch {branch} já tem tarefa ativa")
        if os.path.lexists(pasta / f"{args.task}.json"):
            raise Recusa(f"já existe estado para {args.task}; nada foi sobrescrito")
        gravar(pasta, estado)
        emitir(principal, estado, "iniciar")
    print(f"tarefa {args.task} iniciada em {estado['etapa_atual']} (base {args.base} @ {base_sha[:12]})")


def etapa_atual(args):
    raiz, principal = raizes()
    with trava(principal) as pasta:
        estado = tarefa_pedida(pasta, args.task, raiz)
    config, _ = configuracao(raiz, estado)
    etapa = etapa_de(estado, estado["etapa_atual"])
    print(json.dumps({
        "task_id": estado["task_id"], "status": estado["status"], "etapa": etapa["id"],
        "papeis": papeis_da_etapa(etapa), "skill": etapa.get("skill"),
        "gates": [g for g, _ in gates_da_etapa(estado, config, etapa["id"])],
        "tentativas": estado["tentativas"].get(etapa["id"], 0), "limite": limite(estado, etapa["id"]),
        "permite": etapa.get("permite", [])}, ensure_ascii=False))


def autoria_contexto(args):
    """Contexto mínimo para o hook instalado validar um recibo sem ler o candidato."""
    raiz, principal = raizes()
    with trava(principal) as pasta:
        estado = tarefa_pedida(pasta, args.task, raiz)
    exigir(estado["status"] in ATIVOS, "tarefa não está ativa")
    config, _ = configuracao(raiz, estado)
    etapa_revisao = next(e for e in estado["fluxo_def"]["etapas"]
                         if "parecer-sem-bloqueante" in e["gates"])
    etapa_atual_estado = etapa_de(estado, estado["etapa_atual"])
    revisores = papeis_da_etapa(etapa_revisao)
    autor = next(e["papel"] for e in estado["fluxo_def"]["etapas"] if e.get("autor"))
    head, _ = cabeca(raiz)
    print(json.dumps({"task_id": estado["task_id"], "status": estado["status"],
                      "etapa": etapa_atual_estado["id"], "etapa_parecer": etapa_revisao["id"],
                      "revisores": revisores, "autor": autor,
                      "head": head, "base_sha": estado["base_sha"],
                      "autoria_parecer": config.get("autoria_parecer", False),
                      "principal": str(principal)}, ensure_ascii=False))


def exigir_em_andamento(estado):
    if estado["status"] != "em_andamento":
        dica = " (só o dono: fluxo.py decidir)" if estado["status"] == "needs_decision" else ""
        raise Recusa(f"tarefa em {estado['status']}{dica}")


def avancar(args):
    raiz, principal = raizes()
    with trava(principal) as pasta:
        estado = tarefa_pedida(pasta, args.task, raiz)
        exigir_em_andamento(estado)
        etapa = estado["etapa_atual"]
        if etapa == "integrar":
            raise Recusa("a etapa integrar termina com fluxo.py concluir")
        registro = decisao(etapa, args.decisao, args.papel, args.motivo, args.alternativa, args.custo,
                           args.aprovado_por, args.fonte, args.trace)
        if branch_atual(raiz) != estado["branch"]:
            raise Recusa(f"a tarefa é da branch {estado['branch']}")
        config, politica = configuracao(raiz, estado)
        exigir_arvore_limpa(raiz, "no avanço")
        faltas = pendencias_para_sair(estado, config, raiz)
        if faltas:
            raise Recusa("gates pendentes:\n  " + "\n  ".join(faltas))
        if etapa == "refinar":
            bruto = ler_plano(raiz, estado["task_id"])
            exigir(sha_bytes(bruto) == estado["plano_sha256"], "plano mudou durante o avanço")
            try:
                arquivos = plano_mod.interpretar(bruto, estado["task_id"])["arquivos"]
            except plano_mod.PlanoInvalido as erro:
                raise Recusa(f"plano inválido: {erro}") from erro
            estado["nivel"] = nivel_de(arquivos, estado["nivel"], politica)
        estado["decisoes"].append(registro)
        estado["etapa_atual"] = estado["fluxo_def"]["etapas"][posicao(estado, etapa) + 1]["id"]
        gravar(pasta, estado)
        emitir(principal, estado, "avancar", etapa=etapa, papel=args.papel)
    print(f"{etapa} -> {estado['etapa_atual']}")


def linha(texto, largura=200):
    limpo = " ".join(str(texto).split())
    return limpo if len(limpo) <= largura else limpo[:largura - 3] + "..."


def montar_resumo(estado):
    origem = "base congelada" if estado["gates_origem"] == "base" else "bootstrap (lidos da árvore, não da base)"
    saida = [f"## Fluxo {estado['fluxo']} — {estado['task_id']}",
             f"- Status: {estado['status']} · etapa: {estado['etapa_atual']} · nível: {estado['nivel']}",
             f"- Base: {estado['base']} @ {estado['base_sha'][:12]} · gates: {origem} · "
             f"branch: {linha(estado['branch'], 80)}", "", "### Decisões"]
    for etapa in estado["fluxo_def"]["etapas"]:
        registros = [d for d in estado["decisoes"] if d["etapa"] == etapa["id"]]
        if not registros:
            continue
        ultima = registros[-1]
        mais = f" (+{len(registros) - 1} anteriores)" if len(registros) > 1 else ""
        saida.append(linha(f"- {etapa['id']}: {ultima['decisao']} [{ultima['papel']}]{mais}"))
        saida.append("  " + linha(f"Motivo: {ultima['motivo']}"))
    saida += ["", "### Gates (último registro)"]
    ultimos = {}
    for g in estado["gates"]:
        ultimos[(g["gate"], g["revisor"])] = g
    for (gate, revisor), g in ultimos.items():
        resultado = "ok" if g["ok"] else "pendente" if g["pendente"] else "reprovado"
        quem = f" ({revisor})" if revisor else ""
        saida.append(f"- {gate}{quem}: {resultado} em {g['head'][:12]}")
    if estado["tentativas"]:
        saida.append("- Reprovações: " + ", ".join(f"{k}={v}" for k, v in estado["tentativas"].items()))
    if len(saida) > LIMITE_RESUMO:
        omitidas = len(saida) - LIMITE_RESUMO + 1
        saida = saida[:LIMITE_RESUMO - 1] + [f"... ({omitidas} linhas omitidas)"]
    return "\n".join(saida)


def resumo(args):
    raiz, principal = raizes()
    with trava(principal) as pasta:
        print(montar_resumo(tarefa_pedida(pasta, args.task, raiz)))


def concluir(args):
    raiz, principal = raizes()
    with trava(principal) as pasta:
        estado = tarefa_pedida(pasta, args.task, raiz)
        exigir_em_andamento(estado)
        if estado["etapa_atual"] != "integrar":
            raise Recusa("concluir só na etapa integrar")
        ci = [g for g in estado["gates"] if g["gate"] == "ci-rapida"]
        if estado["pr"] is None or not ci or not ci[-1]["ok"]:
            raise Recusa("sem PR ou ci-rapida registrada")
        head = ci[-1]["head"]
        config, _ = configuracao(raiz, estado)
        falta = pendencia_parecer(estado, config, head)
        if falta:
            raise Recusa(falta)
        codigo, saida, erro = consultar_gh(raiz, "pr", "view", str(estado["pr"]), "--json",
                                           "state,headRefOid,baseRefName")
        exigir(codigo == 0, f"gh pr view falhou: {erro[:300]}")
        pr = ler_json(saida, "gh pr view")
        if (not isinstance(pr, dict) or pr.get("state") != "MERGED" or pr.get("headRefOid") != head
                or pr.get("baseRefName") != estado["base"]):
            raise Recusa(f"o PR {estado['pr']} não está MERGED em {estado['base']} no commit {head[:12]}")
        estado["status"] = "concluida"
        gravar(pasta, estado)
        emitir(principal, estado, "concluir", head=head)
    print(f"tarefa {estado['task_id']} concluída")


def confirmar_no_terminal(task):
    """Confirmação digitada no terminal de controle; sem TTY, recusa."""
    if not sys.stdin.isatty():
        raise Recusa("decidir exige terminal interativo (somente o dono)")
    try:
        fd = os.open("/dev/tty", os.O_RDWR | os.O_NOCTTY)
    except OSError as erro:
        raise Recusa("sem /dev/tty") from erro
    try:
        os.write(fd, f"Digite {task} para confirmar: ".encode())
        resposta = os.read(fd, 200).decode("utf-8", errors="replace").strip()
    finally:
        os.close(fd)
    if resposta != task:
        raise Recusa("não confirmado")


def decidir(args):
    raiz, principal = raizes()
    with trava(principal) as pasta:
        estado = tarefa_pedida(pasta, args.task, raiz)
    if estado["status"] != "needs_decision":
        raise Recusa("decidir só vale para tarefa em needs_decision")
    etapa = next((e for e, n in estado["tentativas"].items() if n >= limite(estado, e)), estado["etapa_atual"])
    texto = "abandonar a tarefa" if args.abandonar else f"conceder {args.conceder} tentativa(s)"
    registro = decisao(etapa, texto, "dono", args.motivo, aprovado_por="dono",
                       concedidas=args.conceder or 0)
    confirmar_no_terminal(estado["task_id"])
    with trava(principal) as pasta:
        atual = carregar(pasta, estado["task_id"])
        if atual != estado:
            raise Recusa("o estado mudou durante a confirmação")
        atual["decisoes"].append(registro)
        if args.abandonar:
            atual["status"] = "abandonada"
        elif all(n < limite(atual, e) for e, n in atual["tentativas"].items()):
            atual["status"] = "em_andamento"
        gravar(pasta, atual)
        emitir(principal, atual, "decidir", etapa=etapa, papel="dono")
    print(f"{texto}: status {atual['status']}")


def resultado_do_gate(registro):
    return "pendente" if registro["pendente"] else "ok" if registro["ok"] else "reprovado"


def divergencias_do_trace(estado, eventos):
    """Confere o trace contra o estado: um iniciar, gates na mesma ordem e resultado, uma entrada por
    decisão (avancar ou decidir) e concluir só em tarefa concluída."""
    faltas = []

    def conferir(rotulo, no_estado, no_trace):
        if no_estado != no_trace:
            faltas.append(f"{rotulo}: estado {no_estado}, trace {no_trace}")

    tipos = [e["evento"] for e in eventos]
    conferir("iniciar", 1, tipos.count("iniciar"))
    if tipos[:1] != ["iniciar"]:
        faltas.append("ordem: o primeiro evento não é iniciar")
    conferir("gate", [(g["gate"], resultado_do_gate(g)) for g in estado["gates"]],
             [(e["gate"], e["gate_resultado"]) for e in eventos if e["evento"] == "gate"])
    conferir("decisões", [(d["etapa"], d["papel"]) for d in estado["decisoes"]],
             [(e["etapa"], e["papel"]) for e in eventos if e["evento"] in ("avancar", "decidir")])
    conferir("concluir", int(estado["status"] == "concluida"), tipos.count("concluir"))
    if any(e["fluxo"] != estado["fluxo"] for e in eventos):
        faltas.append("fluxo: evento de outro fluxo")
    return faltas


def trace(args):
    raiz, principal = raizes()
    with trava(principal) as pasta:
        estado = tarefa_pedida(pasta, args.task, raiz)
        try:
            traces = trace_mod.pasta_traces(principal)
            arquivo = traces / f"{estado['task_id']}.jsonl" if traces else None
            if arquivo is None or not os.path.lexists(arquivo):
                raise Recusa(f"sem trace para {estado['task_id']}")
            eventos = trace_mod.ler(arquivo, estado["task_id"])
        except trace_mod.TraceInvalido as erro:
            raise Recusa(f"trace inválido: {erro}") from erro
    faltas = divergencias_do_trace(estado, eventos)
    if faltas:
        raise Recusa("trace diverge do estado:\n  " + "\n  ".join(faltas))
    print(f"trace conferido: {len(eventos)} eventos de {estado['task_id']}")


def validar_fluxos(args):
    print("fluxos válidos: " + ", ".join(definicoes()))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    comandos = parser.add_subparsers(dest="comando", required=True)

    def novo(nome, funcao, task=True):
        p = comandos.add_parser(nome, allow_abbrev=False)
        p.set_defaults(funcao=funcao)
        if task:
            p.add_argument("--task")
        return p

    p = novo("iniciar", iniciar, task=False)
    p.add_argument("--task", required=True)
    p.add_argument("--fluxo", required=True)
    p.add_argument("--base", default="dev")
    novo("etapa-atual", etapa_atual)
    p = novo("autoria-contexto", autoria_contexto)
    p = novo("avancar", avancar)
    for opcao in ("--decisao", "--papel", "--motivo", "--custo", "--aprovado-por", "--trace"):
        p.add_argument(opcao)
    p.add_argument("--alternativa", action="append")
    p.add_argument("--fonte", action="append")
    novo("resumo", resumo).add_argument("--formato", choices=("md",), default="md")
    novo("concluir", concluir)
    p = novo("decidir", decidir)
    grupo = p.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--conceder", type=int, choices=(1, 2, 3))
    grupo.add_argument("--abandonar", action="store_true")
    p.add_argument("--motivo", required=True)
    novo("trace", trace)
    novo("validar-fluxos", validar_fluxos, task=False)
    args = parser.parse_args(argv)
    return executar(args.funcao, args)


def executar(funcao, args):
    try:
        return funcao(args) or 0
    except Recusa as erro:
        print(f"recusado: {erro}", file=sys.stderr)
        return 1
    except ErroFluxo as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    except Exception as erro:  # falha inesperada nunca vira sucesso nem recusa
        print(f"erro inesperado: {type(erro).__name__}: {erro}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
