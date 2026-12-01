#!/usr/bin/env python3
"""Aplica o template de projeto do puck (arquivos base para Claude Code e Codex) num repositório.

Uso: aplicar-template-projeto.py <projeto> [--versao vX.Y.Z] [--atualizar] [--com-pentest] [--com-design]
     [--com-cd] [--dry-run] [--templates DIR]

Nunca sobrescreve: arquivo existente é mantido e listado para revisão manual. No `.gitignore` só
acrescenta as linhas que faltam. Não executa nada do projeto, não faz commit nem push.

Versão fixada (RF16): grava a tag do Puck em `.puck/versao` (a de `--versao` ou a última tag do
repositório do template). Se o projeto já tem outra versão, recusa (saída 1, nada escrito) até
`--atualizar`. Sem versão resolvível, recusa.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

PADRAO_TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
VERSAO = re.compile(r"v\d+\.\d+\.\d+")


def resolver_versao(informada: str | None, templates: Path) -> str:
    if informada is None:
        try:
            r = subprocess.run(["git", "-C", str(templates), "describe", "--tags", "--abbrev=0"],
                               capture_output=True, text=True, timeout=10)
            informada = r.stdout.strip() if r.returncode == 0 else None
        except (OSError, subprocess.SubprocessError):
            informada = None
        if informada is None:
            raise SystemExit("versão do Puck indeterminada: informe --versao vX.Y.Z")
    if not VERSAO.fullmatch(informada):
        raise SystemExit(f"versão inválida {informada!r}: use vX.Y.Z")
    return informada


def conferir_versao(destino: Path, nova: str, atualizar: bool) -> None:
    """Recusa (SystemExit) se `.puck/versao` for incomum ou de outra versão sem --atualizar."""
    pasta, arq = destino / ".puck", destino / ".puck" / "versao"
    if pasta.is_symlink() or arq.is_symlink():
        raise SystemExit(".puck ou .puck/versao é link simbólico: recusado")
    if not arq.exists():
        return
    if not arq.is_file():
        raise SystemExit(".puck/versao não é arquivo regular: recusado")
    atual = arq.read_text(encoding="utf-8", errors="replace").strip()
    if atual != nova and not atualizar:
        motivo = f"projeto na {atual}" if VERSAO.fullmatch(atual) else "versão gravada ilegível"
        raise SystemExit(f"{motivo}, template na {nova}: nada foi escrito. Use --atualizar para trocar a versão")


def mapa(templates: Path, com_pentest: bool, com_design: bool = False, com_cd: bool = False) -> list[tuple[Path, str]]:
    """(origem, destino relativo no projeto)."""
    proj = templates / "projeto"
    proprios = {proj / "README.md", proj / "gitignore.append"}  # documentação do template, não do projeto
    itens = [(f, f.relative_to(proj).as_posix()) for f in sorted(proj.rglob("*"))
             if f.is_file() and f not in proprios]
    itens += [(templates / "docs" / n, f"docs/{n}") for n in ("rules.md", "lib.md", "verificacao.md", "roadmap.md")]
    itens += [(templates / "docs/CHANGELOG.md", "CHANGELOG.md")]
    itens += [(templates / "ci/ci.yml", ".github/workflows/ci.yml"),
              (templates / "ci/ci-rapida.yml", ".github/workflows/ci-rapida.yml"),
              (templates / "ci/metricas-fluxo.yml", ".github/workflows/metricas-fluxo.yml"),
              (templates / "ci/metricas/metricas-fluxo.py", "scripts/ci/metricas-fluxo.py")]
    dep = templates / "ci/dependencias"
    itens += [(dep / "dependabot.yml", ".github/dependabot.yml"),
              (dep / "auditoria-dependencias.yml", ".github/workflows/auditoria-dependencias.yml"),
              (dep / "scripts/atualizar-dependencias.py", "scripts/atualizar-dependencias.py")]
    if com_design:
        design = templates / "design"
        itens += [(f, "design/" + f.relative_to(design).as_posix()) for f in sorted(design.rglob("*"))
                  if f.is_file() and "capturas" not in f.parts]
    if com_pentest:
        itens += [(templates / "ci/pentest.yml", ".github/workflows/pentest.yml"),
                  (templates / "ci/pentest/validar-escopo.py", "scripts/pentest/validar-escopo.py"),
                  (templates / "ci/pentest/zap-plan.py", "scripts/pentest/zap-plan.py"),
                  (templates / "ci/pentest/escopo.exemplo.json", "security/pentest/escopo.json")]
    if com_cd:
        itens += [(templates / "ci/cd/cd-production.yml", ".github/workflows/cd-production.yml"),
                  (templates / "ci/cd/rollback.yml", ".github/workflows/rollback.yml")]
        itens += [(templates / f"ci/cd/scripts/{n}.sh", f"scripts/cd/{n}.sh") for n in ("construir", "publicar", "migrar", "smoke", "rollback")]
    return itens


def aplicar(destino: Path, templates: Path, com_pentest: bool, dry_run: bool, com_design: bool = False, com_cd: bool = False) -> dict:
    if not destino.is_dir():
        raise SystemExit(f"destino inexistente: {destino}")
    faltando = [str(o) for o, _ in mapa(templates, com_pentest, com_design, com_cd) if not o.is_file()]
    if faltando:
        raise SystemExit("templates incompletos: " + ", ".join(faltando))
    rel = {"criados": [], "mantidos": [], "gitignore_acrescentadas": []}
    for origem, alvo_rel in mapa(templates, com_pentest, com_design, com_cd):
        alvo = destino / alvo_rel
        if alvo.exists() or alvo.is_symlink():
            rel["mantidos"].append(alvo_rel)
            continue
        rel["criados"].append(alvo_rel)
        if not dry_run:
            alvo.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(origem, alvo)
    gitignore = destino / ".gitignore"
    existentes = set(gitignore.read_text(encoding="utf-8").splitlines()) if gitignore.is_file() else set()
    novas = [l for l in (templates / "projeto/gitignore.append").read_text(encoding="utf-8").splitlines()
             if l.strip() and l not in existentes]
    rel["gitignore_acrescentadas"] = [l for l in novas if not l.startswith("#")]
    if novas and rel["gitignore_acrescentadas"] and not dry_run:
        prefixo = "" if not existentes or gitignore.read_text(encoding="utf-8").endswith("\n") else "\n"
        with gitignore.open("a", encoding="utf-8") as fh:
            fh.write(prefixo + "\n".join(novas) + "\n")
    return rel


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("projeto", type=Path)
    ap.add_argument("--com-pentest", action="store_true", help="inclui pentest.yml, scripts de escopo/plano e escopo de exemplo")
    ap.add_argument("--com-cd", action="store_true", help="inclui cd-production.yml, rollback.yml e stubs scripts/cd/*.sh (falham até adaptar)")
    ap.add_argument("--com-design", action="store_true", help="inclui o padrão visual (tokens, componentes, animações) em design/")
    ap.add_argument("--dry-run", action="store_true", help="só lista o que faria")
    ap.add_argument("--versao", help="tag do Puck a fixar em .puck/versao (padrão: última tag do repositório do template)")
    ap.add_argument("--atualizar", action="store_true", help="permite trocar a versão já fixada no projeto")
    ap.add_argument("--templates", type=Path, default=PADRAO_TEMPLATES)
    a = ap.parse_args()
    destino, templates = a.projeto.resolve(), a.templates.resolve()
    if not destino.is_dir():
        raise SystemExit(f"destino inexistente: {destino}")
    versao = resolver_versao(a.versao, templates)
    conferir_versao(destino, versao, a.atualizar)
    rel = aplicar(destino, templates, a.com_pentest, a.dry_run, a.com_design, a.com_cd)
    if not a.dry_run:
        (destino / ".puck").mkdir(exist_ok=True)
        (destino / ".puck" / "versao").write_text(versao + "\n", encoding="utf-8")
    modo = " (dry-run)" if a.dry_run else ""
    print(f"Criados{modo}: {len(rel['criados'])}")
    for c in rel["criados"]:
        print(f"  + {c}")
    print(f"Versão do Puck fixada: {versao}{modo}")
    print(f"Mantidos (já existiam; revisar à mão): {len(rel['mantidos'])}")
    for m in rel["mantidos"]:
        print(f"  = {m}")
    if rel["gitignore_acrescentadas"]:
        print(".gitignore: " + ", ".join(rel["gitignore_acrescentadas"]))
    print("Próximos passos: preencher <...> nos docs, adaptar scripts/ci/*-review.sh à stack (falham até lá) e abrir PR.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
