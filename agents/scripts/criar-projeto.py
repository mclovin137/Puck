#!/usr/bin/env python3
"""Planeja e confere a criação de repositório novo no GitHub a partir de um manifesto (skill criar-projeto).

Uso:
  criar-projeto.py validar   --manifesto M.json
  criar-projeto.py plano     --manifesto M.json
  criar-projeto.py verificar --manifesto M.json --provas P.json

Puro: só lê os arquivos indicados e escreve em stdout/stderr. Não executa comandos, não abre rede
nem chama o GitHub; quem executa os passos (`gh`) é a skill, depois da autorização do dono.

- `validar`: 0 manifesto válido; 2 inválido (`ERRO: ...` em stderr).
- `plano`: imprime JSON `{"passos": [...], "arquivos": {...}}`; cada passo traz o comando como lista
  de argumentos (nunca string de shell), o resultado esperado e se é prova negativa. O único
  marcador é `{sha_main}`, preenchido com a saída do passo que tem `captura: "sha_main"`.
- `verificar`: confere as provas registradas contra o plano e imprime tabela Markdown;
  0 todos conformes, 1 algum diverge ou falta, 2 entrada inválida (sem tabela).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

DONO = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", re.ASCII)
NOME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,99}", re.ASCII)
LABEL = re.compile(r"[\w .:/-]{1,50}", re.ASCII)
COR = re.compile(r"[0-9a-f]{6}", re.ASCII)
CODEOWNER = re.compile(r"@[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})(?:/[A-Za-z0-9._-]{1,100})?", re.ASCII)
SHA = re.compile(r"[0-9a-f]{40}", re.ASCII)
PID = re.compile(r"P[1-9][0-9]{0,3}", re.ASCII)

CHAVES = {"versao_esquema", "dono", "nome", "visibilidade", "descricao", "labels", "codeowners", "protecao"}
CHAVES_LABEL = {"nome", "cor", "descricao"}
CHAVES_PROVA = {"id", "comando", "codigo", "saida"}
MARCADOR = "{sha_main}"
MAX_SAIDA = 20000
MAX_REAL = 200

RULESET = {
    "name": "puck-main-dev", "target": "branch", "enforcement": "active",
    "conditions": {"ref_name": {"include": ["refs/heads/main", "refs/heads/dev"], "exclude": []}},
    "rules": [{"type": "deletion"}, {"type": "non_fast_forward"},
              {"type": "pull_request", "parameters": {"required_approving_review_count": 0,
                                                      "dismiss_stale_reviews_on_push": True,
                                                      "require_code_owner_review": False,
                                                      "require_last_push_approval": False,
                                                      "required_review_thread_resolution": False}}],
}


class Invalido(Exception):
    """Manifesto ou provas fora do contrato."""


def _tem_controle(texto: str) -> bool:
    return any(unicodedata.category(c) == "Cc" for c in texto)


def _texto(valor: object, campo: str, maximo: int) -> str:
    if not isinstance(valor, str) or len(valor) > maximo or _tem_controle(valor):
        raise Invalido(f"{campo}: texto de até {maximo} caracteres, sem caractere de controle")
    return valor


def _inteiro(valor: object) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool)


def _ler_json(caminho: Path, rotulo: str) -> object:
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise Invalido(f"{rotulo} ilegível: {exc}") from exc


def validar(m: object) -> dict:
    if not isinstance(m, dict):
        raise Invalido("manifesto precisa ser objeto JSON")
    if set(m) != CHAVES:
        faltam, sobram = sorted(CHAVES - set(m)), sorted(set(m) - CHAVES)
        raise Invalido(f"chaves do manifesto: faltam {faltam}, sobram {sobram}")
    if not _inteiro(m["versao_esquema"]) or m["versao_esquema"] != 1:
        raise Invalido("versao_esquema precisa ser 1")
    if not isinstance(m["dono"], str) or not DONO.fullmatch(m["dono"]):
        raise Invalido("dono inválido")
    nome = m["nome"]
    if not isinstance(nome, str) or not NOME.fullmatch(nome) or nome.endswith(".git") or nome in {".", ".."}:
        raise Invalido("nome inválido")
    if m["visibilidade"] not in {"private", "public"}:
        raise Invalido("visibilidade precisa ser private ou public")
    _texto(m["descricao"], "descricao", 350)
    labels = m["labels"]
    if not isinstance(labels, list) or len(labels) > 30:
        raise Invalido("labels precisa ser lista de até 30 itens")
    vistos: set[str] = set()
    for i, lab in enumerate(labels):
        if not isinstance(lab, dict) or set(lab) != CHAVES_LABEL:
            raise Invalido(f"labels[{i}]: chaves exatas {sorted(CHAVES_LABEL)}")
        ln = lab["nome"]
        if not isinstance(ln, str) or not LABEL.fullmatch(ln) or ln != ln.strip(" "):
            raise Invalido(f"labels[{i}].nome inválido")
        if ln.lower() in vistos:
            raise Invalido(f"labels[{i}].nome repetido: {ln}")
        vistos.add(ln.lower())
        if not isinstance(lab["cor"], str) or not COR.fullmatch(lab["cor"]):
            raise Invalido(f"labels[{i}].cor precisa ter 6 hex minúsculos")
        _texto(lab["descricao"], f"labels[{i}].descricao", 100)
    donos = m["codeowners"]
    if not isinstance(donos, list) or not 1 <= len(donos) <= 10:
        raise Invalido("codeowners precisa ter de 1 a 10 itens")
    for d in donos:
        if not isinstance(d, str) or not CODEOWNER.fullmatch(d):
            raise Invalido(f"codeowner inválido: {d!r}")
    if len(set(donos)) != len(donos):
        raise Invalido("codeowners repetidos")
    if m["protecao"] not in {"regras", "detectiva"}:
        raise Invalido("protecao precisa ser regras ou detectiva")
    return m


def _passo(afirmacao: str, comando: list[str], codigo: str = "zero", contem: str | None = None,
           regex: str | None = None, negativa: bool = False, captura: str | None = None) -> dict:
    return {"afirmacao": afirmacao, "comando": comando,
            "esperado": {"codigo": codigo, "contem": contem, "regex": regex},
            "negativa": negativa, "captura": captura}


def plano(m: dict) -> dict:
    r = f"{m['dono']}/{m['nome']}"
    vis = m["visibilidade"]
    criar = ["gh", "repo", "create", r, f"--{vis}"]
    if m["descricao"]:
        criar += ["--description", m["descricao"]]
    criar.append("--add-readme")
    passos = [
        _passo(f"{r} ainda não existe", ["gh", "repo", "view", r, "--json", "name"], "nao_zero", negativa=True),
        _passo(f"{r} criado ({vis}) com README", criar),
        _passo(f"visibilidade é {vis}", ["gh", "repo", "view", r, "--json", "visibility", "--jq", ".visibility"],
               contem=vis.upper()),
        _passo("main existe; sha capturado", ["gh", "api", f"repos/{r}/git/ref/heads/main", "--jq", ".object.sha"],
               regex=r"^[0-9a-f]{40}\s*$", captura="sha_main"),
        _passo("dev criada a partir de main",
               ["gh", "api", "-X", "POST", f"repos/{r}/git/refs", "-f", "ref=refs/heads/dev", "-f", f"sha={MARCADOR}"]),
        _passo("dev definida como branch padrão", ["gh", "repo", "edit", r, "--default-branch", "dev"]),
        _passo("branch padrão é dev",
               ["gh", "repo", "view", r, "--json", "defaultBranchRef", "--jq", ".defaultBranchRef.name"], contem="dev"),
    ]
    for lab in m["labels"]:
        passos.append(_passo(f"label {lab['nome']} criada",
                             ["gh", "label", "create", lab["nome"], "--repo", r, "--color", lab["cor"],
                              "--description", lab["descricao"]]))
    for lab in m["labels"]:
        passos.append(_passo(f"label {lab['nome']} presente",
                             ["gh", "label", "list", "--repo", r, "--limit", "100", "--json", "name", "--jq", ".[].name"],
                             contem=lab["nome"]))
    arquivos: dict[str, object] = {".github/CODEOWNERS": "* " + " ".join(m["codeowners"]) + "\n"}
    if m["protecao"] == "detectiva":
        passos.append(_passo("main sem proteção aplicável (controle é o workflow detectivo)",
                             ["gh", "api", f"repos/{r}/branches/main/protection"], "nao_zero", negativa=True))
        arquivos[".github/merges-base.json"] = json.dumps({"desde": {"main": MARCADOR, "dev": MARCADOR}}) + "\n"
    else:
        passos.append(_passo("ruleset de main e dev criado",
                             ["gh", "api", "-X", "POST", f"repos/{r}/rulesets", "--input",
                              f".contexto/{m['nome']}-ruleset.json"]))
        passos.append(_passo("ruleset ativo no repositório", ["gh", "api", f"repos/{r}/rulesets", "--jq", "length"],
                             regex=r"^[1-9][0-9]*\s*$"))
        arquivos["ruleset"] = RULESET
    saida = []
    for i, p in enumerate(passos, 1):
        saida.append({"id": f"P{i}", **p})
    return {"passos": saida, "arquivos": arquivos}


def validar_provas(dados: object, ids_plano: set[str]) -> dict[str, dict]:
    if not isinstance(dados, dict) or set(dados) != {"versao_esquema", "provas"}:
        raise Invalido("provas: objeto com versao_esquema e provas")
    if not _inteiro(dados["versao_esquema"]) or dados["versao_esquema"] != 1:
        raise Invalido("provas: versao_esquema precisa ser 1")
    if not isinstance(dados["provas"], list):
        raise Invalido("provas: 'provas' precisa ser lista")
    por_id: dict[str, dict] = {}
    for i, p in enumerate(dados["provas"]):
        if not isinstance(p, dict) or set(p) != CHAVES_PROVA:
            raise Invalido(f"provas[{i}]: chaves exatas {sorted(CHAVES_PROVA)}")
        pid = p["id"]
        if not isinstance(pid, str) or not PID.fullmatch(pid) or pid not in ids_plano:
            raise Invalido(f"provas[{i}]: id desconhecido {pid!r}")
        if pid in por_id:
            raise Invalido(f"provas[{i}]: id repetido {pid}")
        if not isinstance(p["comando"], list) or not all(isinstance(a, str) for a in p["comando"]):
            raise Invalido(f"provas[{i}]: comando precisa ser lista de textos")
        if not _inteiro(p["codigo"]):
            raise Invalido(f"provas[{i}]: codigo precisa ser inteiro")
        if not isinstance(p["saida"], str) or len(p["saida"]) > MAX_SAIDA:
            raise Invalido(f"provas[{i}]: saida precisa ser texto de até {MAX_SAIDA} caracteres")
        por_id[pid] = p
    return por_id


def _escapar(texto: str) -> str:
    partes = []
    for c in texto:
        if c == "|":
            partes.append("\\|")
        elif unicodedata.category(c) == "Cc":
            partes.append({"\n": "\\n", "\r": "\\r", "\t": "\\t"}.get(c, f"\\x{ord(c):02x}"))
        else:
            partes.append(c)
    return "".join(partes)


def _conforme(passo: dict, prova: dict | None, captura: str | None) -> tuple[bool, str]:
    if prova is None:
        return False, "sem prova"
    if any(MARCADOR in a for a in passo["comando"]):
        if captura is None:
            return False, "captura sha_main ausente ou inválida"
        esperado_cmd = [a.replace(MARCADOR, captura) for a in passo["comando"]]
    else:
        esperado_cmd = passo["comando"]
    if prova["comando"] != esperado_cmd:
        return False, "comando diverge do plano"
    esp = passo["esperado"]
    if (prova["codigo"] == 0) != (esp["codigo"] == "zero"):
        return False, "código de saída divergente"
    if esp["contem"] is not None and esp["contem"] not in prova["saida"]:
        return False, "saída sem o texto esperado"
    if esp["regex"] is not None and not re.search(esp["regex"], prova["saida"], re.ASCII):
        return False, "saída fora do padrão"
    if passo["captura"] == "sha_main" and captura is None:
        return False, "sha capturado inválido"
    return True, ""


def verificar(m: dict, dados: object) -> tuple[int, str]:
    passos = plano(m)["passos"]
    provas = validar_provas(dados, {p["id"] for p in passos})
    captura = None
    for p in passos:
        if p["captura"] == "sha_main" and p["id"] in provas:
            bruto = provas[p["id"]]["saida"].strip()
            captura = bruto if SHA.fullmatch(bruto) else None
    linhas = ["| id | afirmação | comando | esperado | real | ok |", "|---|---|---|---|---|---|"]
    falhou = False
    for p in passos:
        prova = provas.get(p["id"])
        ok, motivo = _conforme(p, prova, captura)
        falhou |= not ok
        esp = p["esperado"]
        esperado_txt = f"código {esp['codigo']}"
        if esp["contem"] is not None:
            esperado_txt += f"; contém {esp['contem']}"
        if esp["regex"] is not None:
            esperado_txt += f"; regex {esp['regex']}"
        real = "-" if prova is None else f"código {prova['codigo']}; saída {prova['saida'][:MAX_REAL]}"
        ok_txt = "sim" if ok else f"NÃO ({motivo})"
        celulas = [p["id"], p["afirmacao"], " ".join(p["comando"]), esperado_txt, real, ok_txt]
        linhas.append("| " + " | ".join(_escapar(c) for c in celulas) + " |")
    return (1 if falhou else 0), "\n".join(linhas)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for nome in ("validar", "plano", "verificar"):
        sp = sub.add_parser(nome)
        sp.add_argument("--manifesto", type=Path, required=True)
        if nome == "verificar":
            sp.add_argument("--provas", type=Path, required=True)
    a = ap.parse_args(argv)
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8")
    try:
        m = validar(_ler_json(a.manifesto, "manifesto"))
        if a.cmd == "validar":
            print("manifesto válido")
            return 0
        if a.cmd == "plano":
            print(json.dumps(plano(m), ensure_ascii=False, indent=2))
            return 0
        codigo, tabela = verificar(m, _ler_json(a.provas, "provas"))
    except Invalido as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 2
    print(tabela)
    print("Todos os passos conformes." if codigo == 0 else "Há passo divergente ou sem prova.")
    return codigo


if __name__ == "__main__":
    sys.exit(main())
