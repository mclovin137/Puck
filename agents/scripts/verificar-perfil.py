#!/usr/bin/env python3
"""Valida o perfil do projeto (`.puck/perfil.json`) e mostra a composição com hash.

Uso: verificar-perfil.py [--raiz DIR] [--perfil ARQ] [--catalogo DIR] [--composicao]

O perfil só desliga itens do catálogo ou adiciona ou sobrescreve skills locais do projeto (`.agents/skills/` ou `.claude/skills/`); o núcleo protegido
(`perfil/nucleo-protegido.json`) não pode ser desligado. Perfil ausente equivale a perfil vazio.
Somente leitura: não executa nada do projeto e não escreve arquivos.
Saída: 0 válido, 1 perfil recusado, 2 erro de uso ou catálogo/núcleo malformado.
"""
from __future__ import annotations

import argparse
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

CATEGORIAS = ("skills", "hooks", "gates", "papeis")
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
ID_SKILL_LOCAL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")
LIMITE_BYTES = 64 * 1024
PADRAO_CATALOGO = Path(__file__).resolve().parents[1]


class PerfilInvalido(Exception):
    pass


class CatalogoInvalido(Exception):
    pass


def _sem_duplicadas(pares: list) -> dict:
    chaves = [k for k, _ in pares]
    repetida = next((k for k in chaves if chaves.count(k) > 1), None)
    if repetida is not None:
        raise ValueError(f"chave duplicada {repetida!r}")
    return dict(pares)


def _decodificar(texto: str, erro: type[Exception], rotulo: str) -> object:
    try:
        return json.loads(texto, object_pairs_hook=_sem_duplicadas)
    except ValueError as causa:
        detalhe = "chave duplicada" if "duplicada" in str(causa) else "JSON ilegível"
        raise erro(f"{rotulo}: {detalhe}") from None


def _ler(caminho: Path, erro: type[Exception], rotulo: str) -> object:
    """Lê JSON sem seguir link simbólico, com limite de tamanho e uma só abertura."""
    try:
        if not stat.S_ISREG(os.lstat(caminho).st_mode):
            raise erro(f"{rotulo}: não é arquivo regular")
        fd = os.open(caminho, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError:
        raise erro(f"{rotulo}: ilegível ou link simbólico") from None
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise erro(f"{rotulo}: não é arquivo regular")
    with os.fdopen(fd, "rb") as arq:
        bruto = arq.read(LIMITE_BYTES + 1)
    if len(bruto) > LIMITE_BYTES:
        raise erro(f"{rotulo}: grande demais (limite 64 KB)")
    try:
        return _decodificar(bruto.decode("utf-8"), erro, rotulo)
    except UnicodeDecodeError:
        raise erro(f"{rotulo}: JSON ilegível") from None


def carregar_perfil(caminho: Path) -> dict:
    if caminho.parent.is_symlink() or caminho.is_symlink():
        raise PerfilInvalido("perfil ou sua pasta é link simbólico")
    if not caminho.exists():
        return {"versao_esquema": 1}
    dados = _ler(caminho, PerfilInvalido, "perfil")
    if not isinstance(dados, dict):
        raise PerfilInvalido("perfil deve ser um objeto JSON")
    return dados


def _validar_nucleo(nucleo: object, catalogo: dict) -> dict[str, set[str]]:
    if not isinstance(nucleo, dict):
        raise CatalogoInvalido("núcleo protegido deve ser objeto")
    if type(nucleo.get("versao_esquema")) is not int or nucleo["versao_esquema"] != 1:
        raise CatalogoInvalido("núcleo protegido: versao_esquema deve ser 1")
    if set(nucleo) != {"versao_esquema", *CATEGORIAS}:
        raise CatalogoInvalido("núcleo protegido: chaves devem ser versao_esquema, skills, hooks, gates e papeis")
    resultado: dict[str, set[str]] = {}
    for categoria in CATEGORIAS:
        itens = nucleo[categoria]
        if not isinstance(itens, list) or not itens:
            raise CatalogoInvalido(f"núcleo protegido: {categoria} deve ser lista não vazia")
        for item in itens:
            if not isinstance(item, str) or not ID.fullmatch(item):
                raise CatalogoInvalido(f"núcleo protegido: item inválido em {categoria}")
            if item not in catalogo[categoria]:
                raise CatalogoInvalido(f"núcleo protegido: {categoria} cita {item!r}, ausente do catálogo")
        resultado[categoria] = set(itens)
    return resultado


def carregar_catalogo(catalogo: Path) -> dict:
    try:
        skills = {p.parent.name for p in (catalogo / "skills").glob("*/SKILL.md")}
        papeis = {p.stem for p in (catalogo / "agentes").glob("*.md") if p.stem != "README"}
        pasta_hooks = catalogo / "hooks"
        hooks = {p.name for p in pasta_hooks.iterdir() if p.is_file() and p.name != "README.md"} \
            if pasta_hooks.is_dir() else set()
        gates: set[str] = set()
        for fluxo in sorted((catalogo / "fluxos").glob("*.json")):
            dados = _ler(fluxo, CatalogoInvalido, f"fluxo {fluxo.name}")
            etapas = dados.get("etapas", []) if isinstance(dados, dict) else []
            for etapa in etapas if isinstance(etapas, list) else []:
                lista = etapa.get("gates", []) if isinstance(etapa, dict) else []
                if isinstance(lista, list):
                    gates.update(g for g in lista if isinstance(g, str))
    except OSError as causa:
        raise CatalogoInvalido(f"catálogo ilegível ({type(causa).__name__})") from None
    parcial = {"skills": skills, "hooks": hooks, "gates": gates, "papeis": papeis}
    nucleo = _ler(catalogo / "perfil" / "nucleo-protegido.json", CatalogoInvalido, "núcleo protegido")
    return {**parcial, "nucleo": _validar_nucleo(nucleo, parcial)}


def _lista(valor: object, rotulo: str, padrao: re.Pattern = ID) -> list[str]:
    if not isinstance(valor, list):
        raise PerfilInvalido(f"{rotulo}: deve ser uma lista")
    itens: list[str] = []
    for item in valor:
        if not isinstance(item, str):
            raise PerfilInvalido(f"{rotulo}: itens devem ser texto")
        if not padrao.fullmatch(item):
            raise PerfilInvalido(f"{rotulo}: identificador inválido {item!r}")
        if item in itens:
            raise PerfilInvalido(f"{rotulo}: item duplicado {item!r}")
        itens.append(item)
    return itens


def _bloco(perfil: dict, nome: str, permitidas: tuple[str, ...], padrao: re.Pattern = ID) -> dict[str, list[str]]:
    if nome not in perfil:
        return {}
    bloco = perfil[nome]
    if not isinstance(bloco, dict):
        raise PerfilInvalido(f"{nome}: deve ser objeto")
    extras = set(bloco) - set(permitidas)
    if extras:
        raise PerfilInvalido(f"{nome}: chave não permitida {sorted(extras)[0]!r}")
    return {c: _lista(bloco[c], f"{nome}.{c}", padrao) for c in bloco}


PASTAS_SKILL = (".agents/skills", ".claude/skills")
LIMITE_SKILL = 1024 * 1024
# Lidas a cada chamada (nunca como valor padrão de argumento), para os testes poderem reduzi-las.
PROFUNDIDADE_MAXIMA = 64           # profundidade de pasta na varredura (raiz = 0); além dela, recusa
LIMITE_DIRETORIOS = 20000          # diretórios visitados na varredura do projeto (L12)
LIMITE_ARQUIVOS_SKILL = 256        # arquivos regulares na pasta de uma skill declarada
LIMITE_TOTAL_SKILL = 8 * 1024 * 1024
PODADAS = frozenset({"node_modules"})          # em qualquer nível (fronteira do gerenciador de pacotes)
PODADAS_RAIZ = frozenset({".git"})             # só na raiz do projeto (`.puck` é varrida: B2)


def _pasta_skills(raiz: Path, pasta: str, rotulo: str | None = None) -> Path | None:
    """Pasta de skills do projeto (None se ausente); recusa link simbólico em qualquer componente."""
    rotulo = rotulo or pasta
    atual = raiz
    try:
        for parte in pasta.split("/"):
            atual = atual / parte
            if atual.is_symlink():
                raise PerfilInvalido(f"skills: {rotulo} passa por link simbólico")
        if not atual.exists():
            return None
        if not atual.is_dir():
            raise PerfilInvalido(f"skills: {rotulo} não é diretório")
    except OSError:
        raise PerfilInvalido(f"skills: {rotulo} ilegível") from None
    return atual


def _ler_skill(arq: Path, item: str) -> bytes:
    """Bytes do SKILL.md sem seguir link e sem abrir FIFO; recusa não regular ou grande demais."""
    try:
        if not stat.S_ISREG(os.lstat(arq).st_mode):
            raise PerfilInvalido(f"skills: {item}: SKILL.md não é arquivo regular")
        fd = os.open(arq, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError:
        raise PerfilInvalido(f"skills: {item}: SKILL.md ilegível ou link simbólico") from None
    with os.fdopen(fd, "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise PerfilInvalido(f"skills: {item}: SKILL.md não é arquivo regular")
        bruto = f.read(LIMITE_SKILL + 1)
    if len(bruto) > LIMITE_SKILL:
        raise PerfilInvalido(f"skills: {item}: SKILL.md grande demais (limite 1 MB)")
    return bruto


NOME_PRIMEIRA = re.compile(r"^name:[ \t]+(\S.*?)[ \t]*$")
CHAVE_NAME = re.compile(r"^[ \t]*(?:[?\-][ \t]+)?[{\[]?[ \t]*[\"']?name[\"']?[ \t]*(?::|$)")
CHAVE_TOPO = re.compile(r"^([a-z][a-z0-9_-]*):(?:[ \t]|$)")
QUEBRAS_NAO_LF = ("\r", "\x85", "\u2028", "\u2029")


def _nome_cabecalho(bruto: bytes, item: str) -> str:
    """`name` do cabeçalho do SKILL.md (UTF-8 estrito, BOM aceito, sem biblioteca YAML).

    Forma estrita: o verificador e o parser YAML do runtime precisam ler o mesmo `name`, então
    qualquer forma que os faça divergir é recusada (quebra de linha não-LF, fechamento não canônico,
    `name` fora da primeira linha, chave `name` repetida em forma não canônica, valor aberto)."""
    try:
        texto = bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise PerfilInvalido(f"skills: {item}: SKILL.md não é UTF-8 válido") from None
    linhas = texto.replace("\r\n", "\n").split("\n")
    if linhas[0] != "---" or "---" not in linhas[1:]:
        raise PerfilInvalido(f"skills: {item}: SKILL.md sem cabeçalho `---` (adicione `name: {item}`)")
    cabecalho = linhas[1 : linhas.index("---", 1)]
    if any(q in linha for linha in cabecalho for q in QUEBRAS_NAO_LF):
        raise PerfilInvalido(f"skills: {item}: cabeçalho com quebra de linha não-LF (CR isolado, NEL, LS ou PS)")
    if any(linha.startswith(("---", "...")) for linha in cabecalho):
        raise PerfilInvalido(f"skills: {item}: cabeçalho com marcador de documento YAML (`---` não canônico ou `...`)")
    primeira = NOME_PRIMEIRA.match(cabecalho[0]) if cabecalho else None
    if not primeira:
        raise PerfilInvalido(f"skills: {item}: cabeçalho sem `name` como primeira linha, na forma `name: {item}`")
    if any(linha.startswith("\t") for linha in cabecalho):
        raise PerfilInvalido(f"skills: {item}: cabeçalho com linha iniciada por tab")
    chaves: list[str] = []
    for linha in cabecalho:
        if not linha or linha[0] in " #":
            continue
        topo = CHAVE_TOPO.match(linha)
        if not topo:
            raise PerfilInvalido(
                f"skills: {item}: cabeçalho com linha de topo fora da forma `chave: valor` (tag, âncora, aspas, `?`, alias)")
        chaves.append(topo.group(1))
    if len(chaves) != len(set(chaves)) or any(CHAVE_NAME.match(linha) for linha in cabecalho[1:]):
        raise PerfilInvalido(f"skills: {item}: cabeçalho com `name` repetido ou outra chave de topo duplicada")
    nome = primeira.group(1)
    if nome[0] in "|>" or (nome[0] in "\"'" and (len(nome) < 2 or nome[-1] != nome[0])):
        raise PerfilInvalido(f"skills: {item}: valor de `name` vazio, de bloco ou com aspas sem fechar")
    if nome[0] in "\"'":
        nome = nome[1:-1]
    return nome


def _checar_pasta_skills(dir_skills: Path, rotulo: str, catalogo: dict, sobre: set[str]) -> list[Path]:
    """Checa toda subpasta de uma pasta de skills (declarada ou não): link simbólico, núcleo, colisão
    com o catálogo (casefold; `sobre` só isenta na raiz), nome da pasta válido e `name` do cabeçalho do
    SKILL.md igual ao da pasta. Devolve as subpastas com SKILL.md válido."""
    nucleo = {s.casefold() for s in catalogo["nucleo"]["skills"]}
    existentes = {s.casefold() for s in catalogo["skills"]}
    validas: list[Path] = []
    try:
        entradas = sorted(dir_skills.iterdir(), key=lambda e: e.name)
    except OSError:
        raise PerfilInvalido(f"skills: {rotulo} ilegível") from None
    for entrada in entradas:
        try:
            if entrada.is_symlink():
                raise PerfilInvalido(f"skills: {rotulo}/{entrada.name} é link simbólico")
            if not entrada.is_dir():
                continue
        except OSError:
            raise PerfilInvalido(f"skills: {rotulo}/{entrada.name} ilegível") from None
        chave = entrada.name.casefold()
        if chave in nucleo:
            raise PerfilInvalido(f"skills: {rotulo}/{entrada.name} é skill do núcleo protegido e não pode ser trocada")
        if chave in existentes and entrada.name not in sobre:
            raise PerfilInvalido(f"skills: {rotulo}/{entrada.name} colide com o catálogo e não está em sobrescrever"
                                 + (" (sobrescrever só vale nas pastas da raiz)" if entrada.name in existentes else ""))
        if not ID_SKILL_LOCAL.fullmatch(entrada.name):
            raise PerfilInvalido(f"skills: {rotulo}/{entrada.name} tem nome fora de [a-z0-9-]")
        arq = entrada / "SKILL.md"
        try:
            os.lstat(arq)
        except FileNotFoundError:
            continue
        except OSError:
            raise PerfilInvalido(f"skills: {rotulo}/{entrada.name} ilegível") from None
        if arq.is_symlink():
            raise PerfilInvalido(f"skills: {rotulo}/{entrada.name} passa por link simbólico")
        nome = _nome_cabecalho(_ler_skill(arq, entrada.name), entrada.name)
        if nome != entrada.name:
            raise PerfilInvalido(
                f"skills: {rotulo}/{entrada.name}: `name: {nome}` difere do nome da pasta (use `name: {entrada.name}`)"
            )
        validas.append(entrada)
    return validas


def _ler_regular(caminho: Path, item: str, rel: str) -> bytes:
    """Bytes de um arquivo da pasta da skill: sem seguir link, sem abrir FIFO, até 1 MB."""
    try:
        if not stat.S_ISREG(os.lstat(caminho).st_mode):
            raise PerfilInvalido(f"skills: {item}: {rel} não é arquivo regular")
        fd = os.open(caminho, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError:
        raise PerfilInvalido(f"skills: {item}: {rel} ilegível ou link simbólico") from None
    with os.fdopen(fd, "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise PerfilInvalido(f"skills: {item}: {rel} não é arquivo regular")
        bruto = f.read(LIMITE_SKILL + 1)
    if len(bruto) > LIMITE_SKILL:
        raise PerfilInvalido(f"skills: {item}: {rel} grande demais (limite 1 MB por arquivo)")
    return bruto


def _hash_pasta_skill(pasta: Path, item: str) -> str:
    """SHA-256 da lista ordenada (caminho relativo POSIX, sha256) de todo arquivo regular da pasta (L8).
    Recusa link simbólico ou arquivo não regular em qualquer nível e excesso de arquivos ou bytes."""
    limite_arquivos, limite_total = LIMITE_ARQUIVOS_SKILL, LIMITE_TOTAL_SKILL
    itens: list[tuple[str, str]] = []
    total = 0
    diretorios = 0
    pendentes = [pasta]
    while pendentes:
        atual = pendentes.pop()
        diretorios += 1
        if diretorios > limite_arquivos:
            raise PerfilInvalido(f"skills: {item}: pasta excede o limite de {limite_arquivos} subpastas")
        try:
            entradas = list(os.scandir(atual))
        except OSError:
            raise PerfilInvalido(f"skills: {item}: pasta ilegível") from None
        for entrada in entradas:
            caminho = Path(entrada.path)
            rel = caminho.relative_to(pasta).as_posix()
            try:
                rel.encode("utf-8")
            except UnicodeEncodeError:
                raise PerfilInvalido(f"skills: {item}: pasta com nome de arquivo que não é UTF-8 válido") from None
            try:
                modo = os.lstat(caminho).st_mode
            except OSError:
                raise PerfilInvalido(f"skills: {item}: {rel} ilegível") from None
            if stat.S_ISLNK(modo):
                raise PerfilInvalido(f"skills: {item}: {rel} é link simbólico")
            if stat.S_ISDIR(modo):
                pendentes.append(caminho)
                continue
            if not stat.S_ISREG(modo):
                raise PerfilInvalido(f"skills: {item}: {rel} não é arquivo regular")
            if len(itens) >= limite_arquivos:
                raise PerfilInvalido(f"skills: {item}: pasta excede o limite de {limite_arquivos} arquivos")
            bruto = _ler_regular(caminho, item, rel)
            total += len(bruto)
            if total > limite_total:
                raise PerfilInvalido(f"skills: {item}: pasta excede o limite de {limite_total} bytes no total")
            itens.append((rel, hashlib.sha256(bruto).hexdigest()))
    canonico = json.dumps(sorted(itens), separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonico.encode("utf-8")).hexdigest()


def _varrer_skills(raiz: Path, catalogo: dict, sobre: set[str], locais: set[str]) -> dict[str, dict[str, str]]:
    """Percorre as pastas canônicas da raiz. Devolve {id declarado: {pasta: hash da pasta da skill}}."""
    conteudos: dict[str, dict[str, str]] = {}
    for pasta in PASTAS_SKILL:
        dir_skills = _pasta_skills(raiz, pasta)
        if dir_skills is None:
            continue
        for entrada in _checar_pasta_skills(dir_skills, pasta, catalogo, sobre):
            if entrada.name in sobre or entrada.name in locais:
                conteudos.setdefault(entrada.name, {})[pasta] = _hash_pasta_skill(entrada, entrada.name)
    return conteudos


def _checar_commands(dir_commands: Path, rotulo: str, catalogo: dict) -> None:
    """`.claude/commands/<nome>.md` no primeiro nível com nome de skill do catálogo (casefold) é recusado;
    subpastas (commands com namespace) são ignoradas."""
    existentes = {s.casefold() for s in catalogo["skills"]}
    try:
        entradas = list(os.scandir(dir_commands))
    except OSError:
        raise PerfilInvalido(f"commands: {rotulo} ilegível") from None
    for entrada in entradas:
        try:
            if entrada.is_dir(follow_symlinks=False):
                continue
        except OSError:
            raise PerfilInvalido(f"commands: {rotulo}/{entrada.name} ilegível") from None
        nome = entrada.name
        if nome.casefold().endswith(".md") and nome[:-3].casefold() in existentes:
            raise PerfilInvalido(f"commands: {rotulo}/{nome} tem nome de skill do catálogo e a sombrearia")


def _varrer_projeto(raiz: Path, catalogo: dict) -> None:
    """Varre sem seguir links; recusa escapes antes de consultar o destino.

    Só poda .git da raiz e node_modules. Destino interno podado é varrido no
    mesmo orçamento, recusando marcas de agentes e links internos (M1).
    A árvore deve permanecer estável durante esta conferência somente leitura.
    """
    profundidade_maxima, limite = PROFUNDIDADE_MAXIMA, LIMITE_DIRETORIOS
    visitados = 0
    if not raiz.is_dir():
        return
    raiz_real = raiz.resolve()
    raiz = raiz_real

    def contar(profundidade: int) -> None:
        nonlocal visitados
        visitados += 1
        if visitados > limite:
            raise PerfilInvalido(f"varredura: projeto excede o limite de {limite} diretórios (L12)")
        if profundidade > profundidade_maxima:
            raise PerfilInvalido(
                f"varredura: projeto excede o limite de profundidade {profundidade_maxima} (L12)")

    def resolver(link: Path, rotulo: str) -> Path:
        # readlink não toca o destino. Cada componente é conferido antes do
        # próximo acesso: nem resolve(), stat() ou os.walk() no elo externo.
        atual = raiz_real
        pendentes = list(link.relative_to(raiz_real).parts)
        saltos = 0
        while pendentes:
            parte = pendentes.pop(0)
            if parte == "..":
                if atual == raiz_real:
                    raise PerfilInvalido(f"varredura: {rotulo} é link simbólico para fora da raiz")
                atual = atual.parent
                continue
            candidato = atual / parte
            try:
                destino = Path(os.readlink(candidato))
            except OSError as causa:
                if causa.errno not in (errno.EINVAL, errno.ENOENT, errno.ENOTDIR):
                    raise PerfilInvalido(f"varredura: {rotulo} ilegível") from None
                atual = candidato
                continue
            saltos += 1
            if saltos > 40:
                raise PerfilInvalido(f"varredura: {rotulo} é link simbólico com mais de 40 saltos")
            if destino.is_absolute():
                if not destino.is_relative_to(raiz_real):
                    raise PerfilInvalido(f"varredura: {rotulo} é link simbólico para fora da raiz")
                atual = raiz_real
                partes = destino.relative_to(raiz_real).parts
            else:
                partes = destino.parts
            pendentes = list(partes) + pendentes
        return atual

    def entradas(base: Path):
        try:
            with os.scandir(base) as itens:
                return sorted(itens, key=lambda item: item.name)
        except OSError:
            raise PerfilInvalido("varredura: pasta do projeto ilegível") from None

    def diretorio(entrada) -> bool:
        try:
            return entrada.is_dir(follow_symlinks=False)
        except OSError:
            raise PerfilInvalido("varredura: pasta do projeto ilegível") from None

    def varrer_alvo(link: Path, rotulo: str, profundidade_link: int) -> None:
        alvo = resolver(link, rotulo)
        if not alvo.is_dir():
            return  # arquivo ou link quebrado interno
        if any(os.path.lexists(alvo / marca) for marca in (".claude", ".agents")):
            raise PerfilInvalido(f"varredura: {rotulo} é link simbólico para pasta com .claude ou .agents")
        rel = alvo.relative_to(raiz_real)
        if not (rel.parts[:1] == (".git",) or any(p in PODADAS for p in rel.parts)):
            return  # alvo interno já coberto pela varredura principal
        pendentes = [(alvo, profundidade_link)]
        while pendentes:
            sub, nivel = pendentes.pop()
            contar(nivel)
            if sub.name in (".claude", ".agents"):
                raise PerfilInvalido(
                    f"varredura: {rotulo} é link simbólico para pasta com .claude ou .agents (podada)")
            for entrada in entradas(sub):
                if entrada.is_symlink() or entrada.name in (".claude", ".agents"):
                    raise PerfilInvalido(f"varredura: {rotulo} é link simbólico para pasta podada com link simbólico ou marca de agente")
                if diretorio(entrada):
                    pendentes.append((Path(entrada.path), nivel + 1))

    pendentes = [raiz]
    while pendentes:
        base = pendentes.pop()
        rel = base.relative_to(raiz)
        profundidade = len(rel.parts)
        contar(profundidade)
        podadas = PODADAS_RAIZ | PODADAS if profundidade == 0 else PODADAS
        prefixo = "" if profundidade == 0 else rel.as_posix() + "/"
        for entrada in entradas(base):
            if entrada.is_symlink():
                varrer_alvo(Path(entrada.path), prefixo + entrada.name, profundidade + 1)
            elif entrada.name not in podadas and diretorio(entrada):
                pendentes.append(Path(entrada.path))
        if profundidade > 0:
            for pasta in PASTAS_SKILL:
                rotulo = prefixo + pasta
                dir_skills = _pasta_skills(base, pasta, rotulo)
                if dir_skills is not None:
                    _checar_pasta_skills(dir_skills, rotulo, catalogo, set())
        rotulo = prefixo + ".claude/commands"
        dir_commands = _pasta_skills(base, ".claude/commands", rotulo)
        if dir_commands is not None:
            _checar_commands(dir_commands, rotulo, catalogo)


def verificar(perfil: dict, catalogo: dict, raiz: Path) -> dict:
    if type(perfil.get("versao_esquema")) is not int or perfil["versao_esquema"] != 1:
        raise PerfilInvalido("versao_esquema deve ser 1")
    extras = set(perfil) - {"versao_esquema", "desligar", "adicionar", "sobrescrever"}
    if extras:
        raise PerfilInvalido(f"chave não permitida {sorted(extras)[0]!r}")
    desligar = _bloco(perfil, "desligar", CATEGORIAS)
    adicionar = _bloco(perfil, "adicionar", ("skills",), ID_SKILL_LOCAL)
    sobrescrever = _bloco(perfil, "sobrescrever", ("skills",), ID_SKILL_LOCAL)
    for categoria, itens in desligar.items():
        for item in itens:
            if item in catalogo["nucleo"][categoria]:
                raise PerfilInvalido(f"{categoria}: {item} está no núcleo protegido e não pode ser desligado")
            if item not in catalogo[categoria]:
                raise PerfilInvalido(f"{categoria}: {item} desconhecido no catálogo")
    existentes = {s.casefold() for s in catalogo["skills"]}
    locais_decl = adicionar.get("skills", [])
    sobre_decl = sobrescrever.get("skills", [])
    for item in locais_decl:
        if item.casefold() in existentes:
            raise PerfilInvalido(f"skills: {item} já existe no catálogo")
    for item in sobre_decl:
        if item in catalogo["nucleo"]["skills"]:
            raise PerfilInvalido(f"skills: {item} está no núcleo protegido e não pode ser sobrescrita")
        if item not in catalogo["skills"]:
            raise PerfilInvalido(f"skills: {item} desconhecida no catálogo (use adicionar para skill nova)")
        if item in desligar.get("skills", []):
            raise PerfilInvalido(f"skills: {item} não pode estar em desligar e em sobrescrever")
    conteudos = _varrer_skills(raiz, catalogo, set(sobre_decl), set(locais_decl))
    _varrer_projeto(raiz, catalogo)
    for item in (*locais_decl, *sobre_decl):
        if item not in conteudos:
            raise PerfilInvalido(f"skills: {item} não encontrada em .agents/skills nem .claude/skills do projeto")
    comp = {c: sorted(catalogo[c] - set(desligar.get(c, []))) for c in CATEGORIAS}
    comp["skills"] = sorted(set(comp["skills"]) | set(locais_decl))
    comp["sobrescritas"] = sorted(sobre_decl)
    comp["conteudos"] = {i: conteudos[i] for i in sorted(conteudos)}
    return comp


def hash_composicao(composicao: dict) -> str:
    campos = {c: composicao[c] for c in (*CATEGORIAS, "sobrescritas")}
    campos["conteudos"] = composicao.get("conteudos", {})
    canonico = json.dumps(campos, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonico.encode("utf-8")).hexdigest()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raiz", type=Path, default=Path.cwd())
    ap.add_argument("--perfil", type=Path)
    ap.add_argument("--catalogo", type=Path, default=PADRAO_CATALOGO)
    ap.add_argument("--composicao", action="store_true")
    args = ap.parse_args(argv)
    try:
        catalogo = carregar_catalogo(args.catalogo)
        perfil = carregar_perfil(args.perfil or args.raiz / ".puck" / "perfil.json")
        comp = verificar(perfil, catalogo, args.raiz)
    except CatalogoInvalido as erro:
        print(f"catálogo inválido: {erro}", file=sys.stderr)
        return 2
    except PerfilInvalido as erro:
        print(f"perfil recusado: {erro}", file=sys.stderr)
        return 1
    if args.composicao:
        print(json.dumps({**comp, "hash": hash_composicao(comp)}, ensure_ascii=False, indent=2))
    else:
        print("perfil válido")
    return 0


if __name__ == "__main__":
    sys.exit(main())
