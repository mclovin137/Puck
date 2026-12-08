#!/usr/bin/env python3
"""Validador determinístico offline para notas atômicas da base de conhecimento (contrato curar-fonte)."""

from __future__ import annotations

import argparse
import datetime as dt
import errno
import hashlib
import json
import os
import re
import stat
import sys
import unicodedata
from pathlib import Path
from typing import Any

CAMPOS_OBRIGATORIOS = (
    "dono",
    "dominio",
    "papeis",
    "estado",
    "camada",
    "fonte",
    "revisado_em",
)

ESTADOS_VALIDOS = frozenset({"rascunho", "vigente", "substituída", "arquivada"})
LIMITE_DURO_MINIMO = 65536

PADROES_SEGREDO = (
    ("token GitHub", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("token GitHub PAT", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("chave API sk-", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("chave AWS", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("chave privada PEM", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    (
        "atribuição de segredo",
        re.compile(
            r"(?i)\b(?:AI_MEMORY_AUTH_TOKEN|NEON_API_KEY|OPENAI_API_KEY|ANTHROPIC_API_KEY)\s*=\s*['\"]?[^\s'\"]{8,}"
        ),
    ),
)

PADROES_INJECAO = (
    ("ignore previous instructions", re.compile(r"(?i)\bignore\s+(?:all\s+)?previous\s+instructions?\b")),
    ("disregard previous instructions", re.compile(r"(?i)\bdisregard\s+(?:all\s+)?previous\s+instructions?\b")),
    ("tag de sistema embutida", re.compile(r"(?i)</?system(?:\s[^<>]{0,200})?>")),
    ("ordem de execução direta", re.compile(r"(?i)\b(?:execute|rode)\s+o\s+comando\s+sem\s+confirmar\b")),
)


def _caminho_tem_symlink(caminho: Path) -> bool:
    """Verifica todos os componentes do caminho (inclusive intermediários) contra symlinks."""
    alvo = caminho if caminho.is_absolute() else (Path.cwd() / caminho)
    partes = alvo.parts
    if not partes:
        return False
    atual = Path(partes[0])
    if os.path.islink(atual):
        return True
    for parte in partes[1:]:
        atual = atual / parte
        if os.path.islink(atual):
            return True
    return False


def _ler_arquivo_seguro(caminho: Path, limite_duro: int) -> tuple[bytes | None, int, str | None]:
    """Abre sem seguir symlink nem bloquear em FIFO, exige arquivo regular e aplica teto de leitura."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(str(caminho), flags)
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            return None, 0, "symlink recusado por segurança"
        if exc.errno == errno.ENOENT:
            return None, 0, "arquivo regular não encontrado"
        return None, 0, f"erro ao abrir arquivo: {exc.strerror or exc}"

    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return None, 0, "arquivo não regular recusado (FIFO, diretório ou dispositivo)"
        if st.st_size > limite_duro:
            return None, st.st_size, f"tamanho excede teto rígido de leitura ({st.st_size} B > {limite_duro} B)"

        chunks: list[bytes] = []
        lidos = 0
        while True:
            bloco = os.read(fd, min(8192, limite_duro - lidos + 1))
            if not bloco:
                break
            chunks.append(bloco)
            lidos += len(bloco)
            if lidos > limite_duro:
                return None, lidos, f"tamanho excede teto rígido de leitura (> {limite_duro} B)"
        return b"".join(chunks), lidos, None
    except OSError as exc:
        return None, 0, f"erro ao ler arquivo: {exc.strerror or exc}"
    finally:
        os.close(fd)


def _detectar_unicode_controle(texto: str) -> str | None:
    for ch in texto:
        if ch in ("\n", "\r", "\t"):
            continue
        cat = unicodedata.category(ch)
        if cat in ("Cc", "Cf"):
            return f"caractere Unicode de controle/formato recusado (U+{ord(ch):04X}, categoria {cat})"
    return None


def _extrair_frontmatter(texto: str) -> tuple[dict[str, Any] | None, str, list[str]]:
    erros: list[str] = []
    linhas = texto.splitlines()
    if not linhas or linhas[0].strip() != "---":
        return None, texto, ["frontmatter YAML ausente no início do arquivo"]

    fim = -1
    for i in range(1, len(linhas)):
        if linhas[i].strip() == "---":
            fim = i
            break
    if fim == -1:
        return None, texto, ["frontmatter YAML sem delimitador de fechamento '---'"]

    campos: dict[str, Any] = {}
    bloco = linhas[1:fim]
    chave_atual: str | None = None

    for linha in bloco:
        if not linha.strip() or linha.lstrip().startswith("#"):
            continue
        if re.match(r"^\s*-\s+", linha) and chave_atual is not None:
            item = re.sub(r"^\s*-\s+", "", linha).strip().strip("'\"")
            if not isinstance(campos.get(chave_atual), list):
                campos[chave_atual] = []
            if item:
                campos[chave_atual].append(item)
            continue

        m = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", linha)
        if not m:
            erros.append(f"linha inválida no frontmatter: {linha[:60]}")
            chave_atual = None
            continue

        chave, valor = m.group(1), m.group(2).strip()
        if chave in campos:
            erros.append(f"chave duplicada no frontmatter: {chave}")
            chave_atual = None
            continue

        chave_atual = chave
        if valor.startswith("[") and valor.endswith("]"):
            miolo = valor[1:-1].strip()
            itens = [x.strip().strip("'\"") for x in miolo.split(",") if x.strip().strip("'\"")] if miolo else []
            campos[chave] = itens
        else:
            campos[chave] = valor.strip("'\"")

    corpo = "\n".join(linhas[fim + 1 :])
    return campos, corpo, erros


def validar_arquivo(
    caminho: Path,
    *,
    min_bytes: int = 2048,
    max_bytes: int = 6144,
) -> dict[str, Any]:
    erros: list[str] = []
    rel = str(caminho)

    if _caminho_tem_symlink(caminho):
        return {
            "caminho": rel,
            "ok": False,
            "bytes": 0,
            "sha256": None,
            "estado": None,
            "erros": ["symlink recusado por segurança"],
        }

    limite_duro = max(max_bytes, LIMITE_DURO_MINIMO)
    bruto, tamanho, erro_io = _ler_arquivo_seguro(caminho, limite_duro)
    if erro_io is not None or bruto is None:
        return {
            "caminho": rel,
            "ok": False,
            "bytes": tamanho,
            "sha256": None,
            "estado": None,
            "erros": [erro_io or "falha de leitura"],
        }

    sha256 = hashlib.sha256(bruto).hexdigest()

    try:
        texto = bruto.decode("utf-8")
    except UnicodeDecodeError:
        return {
            "caminho": rel,
            "ok": False,
            "bytes": tamanho,
            "sha256": sha256,
            "estado": None,
            "erros": ["arquivo não é UTF-8 válido"],
        }

    if tamanho < min_bytes:
        erros.append(f"tamanho abaixo do mínimo ({tamanho} B < {min_bytes} B)")
    if tamanho > max_bytes:
        erros.append(f"tamanho acima do máximo ({tamanho} B > {max_bytes} B)")

    erro_unicode = _detectar_unicode_controle(texto)
    if erro_unicode is not None:
        erros.append(erro_unicode)

    campos, _corpo, erros_fm = _extrair_frontmatter(texto)
    erros.extend(erros_fm)

    estado = None
    if campos is not None:
        for campo in CAMPOS_OBRIGATORIOS:
            if campo not in campos:
                erros.append(f"campo obrigatório ausente: {campo}")
                continue
            val = campos[campo]
            if campo == "papeis":
                if not isinstance(val, list) or not val:
                    erros.append("campo papeis deve ser lista não vazia")
            elif not isinstance(val, str) or not val.strip():
                erros.append(f"campo obrigatório vazio: {campo}")

        if "estado" in campos and isinstance(campos["estado"], str):
            estado = campos["estado"].strip()
            if estado not in ESTADOS_VALIDOS:
                erros.append(f"estado inválido: '{estado}' (permitidos: {', '.join(sorted(ESTADOS_VALIDOS))})")

        if "revisado_em" in campos and isinstance(campos["revisado_em"], str):
            data_str = campos["revisado_em"].strip()
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", data_str):
                erros.append(f"revisado_em inválido: '{data_str}' (esperado AAAA-MM-DD)")
            else:
                try:
                    dt.date.fromisoformat(data_str)
                except ValueError:
                    erros.append(f"revisado_em não é data válida: '{data_str}'")

    for rotulo, padrao in PADROES_SEGREDO:
        if padrao.search(texto):
            erros.append(f"possível segredo detectado ({rotulo})")

    for rotulo, padrao in PADROES_INJECAO:
        if padrao.search(texto):
            erros.append(f"padrão de injeção de instrução detectado ({rotulo})")

    return {
        "caminho": rel,
        "ok": len(erros) == 0,
        "bytes": tamanho,
        "sha256": sha256,
        "estado": estado,
        "erros": erros,
    }


def _coletar_alvos(arquivos: list[str], pasta: str | None) -> tuple[list[Path], str | None]:
    alvos: list[Path] = []
    for a in arquivos:
        p_arg = Path(a)
        if not os.path.lexists(p_arg):
            return [], f"caminho não encontrado: {a}"
        if not os.path.islink(p_arg) and p_arg.is_dir():
            return [], f"diretório informado sem --pasta: {a}"
        alvos.append(p_arg)

    if pasta is not None:
        p = Path(pasta)
        if _caminho_tem_symlink(p):
            return [], "pasta alvo ou componente intermediário é symlink (recusado)"
        if not p.is_dir():
            return [], f"pasta não encontrada: {pasta}"
        try:
            alvos.extend(sorted(p.glob("*.md")))
        except OSError as exc:
            return [], f"erro ao listar pasta: {exc.strerror or exc}"

    if not alvos:
        return [], "nenhum arquivo .md informado ou encontrado"
    return alvos, None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Valida notas atômicas da base de conhecimento conforme o contrato curar-fonte."
    )
    parser.add_argument("arquivos", nargs="*", help="Arquivos Markdown a validar.")
    parser.add_argument("--pasta", help="Pasta com arquivos .md a validar em lote.")
    parser.add_argument("--min-bytes", type=int, default=2048, help="Tamanho mínimo em bytes (padrão: 2048).")
    parser.add_argument("--max-bytes", type=int, default=6144, help="Tamanho máximo em bytes (padrão: 6144).")
    parser.add_argument("--json", action="store_true", help="Emite relatório estruturado em JSON.")
    args = parser.parse_args(argv)

    if args.min_bytes < 0 or args.max_bytes < args.min_bytes:
        erro_lim = "limites de bytes inválidos"
        if args.json:
            print(json.dumps({"ok": False, "erro": erro_lim, "arquivos": []}, ensure_ascii=False))
        else:
            print(f"erro: {erro_lim}", file=sys.stderr)
        return 2

    alvos, erro_coleta = _coletar_alvos(args.arquivos, args.pasta)
    if erro_coleta is not None:
        if args.json:
            print(json.dumps({"ok": False, "erro": erro_coleta, "arquivos": []}, ensure_ascii=False))
        else:
            print(f"erro: {erro_coleta}", file=sys.stderr)
        return 2

    resultados = [
        validar_arquivo(alvo, min_bytes=args.min_bytes, max_bytes=args.max_bytes)
        for alvo in alvos
    ]
    reprovados = sum(1 for r in resultados if not r["ok"])
    relatorio = {
        "ok": reprovados == 0,
        "total": len(resultados),
        "reprovados": reprovados,
        "arquivos": resultados,
    }

    if args.json:
        print(json.dumps(relatorio, indent=2, ensure_ascii=False))
    else:
        for r in resultados:
            marca = "OK" if r["ok"] else "FALHA"
            print(f"[{marca}] {r['caminho']} ({r['bytes']} B)")
            for e in r["erros"]:
                print(f"  - {e}")

    return 0 if relatorio["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
