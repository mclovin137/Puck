#!/usr/bin/env python3
"""Aplica o template de projeto do puck (arquivos base para Claude Code e Codex) num repositório.

Uso: aplicar-template-projeto.py <projeto> [--versao vX.Y.Z] [--atualizar] [--com-pentest] [--com-design]
     [--com-cd] [--com-detectivo] [--com-sandbox]
     [--stack {python,node,java,java-spring,java-quarkus,php,go}] [--dry-run] [--templates DIR]

Nunca sobrescreve: arquivo existente é mantido e listado para revisão manual. No `.gitignore` só
acrescenta as linhas que faltam. Não executa nada do projeto, não faz commit nem push.

Versão fixada (RF16): grava a tag do Puck em `.puck/versao` (a de `--versao` ou a última tag do
repositório do template). Se o projeto já tem outra versão, recusa (saída 1, nada escrito) até
`--atualizar` (que avisa em rebaixamento e só troca a versão; não atualiza arquivos existentes).
Sem versão resolvível, recusa. `.puck` que não seja diretório é recusado antes de qualquer escrita.
Pasta intermediária link simbólico (ex.: `docs` → fora), pasta fora do destino ou `.gitignore` link
recusam a execução inteira antes de qualquer escrita (#101).

`--stack` (opcional): troca `scripts/ci/lint.sh` e `scripts/ci/{code,test,security}-review.sh` e copia o
esqueleto mínimo para a raiz do projeto (mesmas regras: nunca sobrescreve e confere links antes de escrever).
`java-spring` e `java-quarkus` reutilizam os scripts Maven de `java`; `java` continua sendo o esqueleto
genérico legado. `architecture-review.sh` continua o placeholder que falha.

`--com-sandbox` (opcional, RNF03): copia o devcontainer do sandbox da sessão orquestradora de
`sandbox/` para `.devcontainer/` (devcontainer.json, Dockerfile, iniciar-firewall.sh,
conferir-canais-host.sh, dominios-permitidos.txt e README.md) e o verificador estático para
`scripts/ci/verificar-sandbox.py`.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

PADRAO_TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
VERSAO = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+")
STACKS_JAVA_FRAMEWORK = ("java-spring", "java-quarkus")
STACKS = ("python", "node", "java", *STACKS_JAVA_FRAMEWORK, "php", "go")
SCRIPTS_STACK = ("code-review.sh", "lint.sh", "test-review.sh", "security-review.sh")
SANDBOX_DEVCONTAINER = ("devcontainer.json", "Dockerfile", "iniciar-firewall.sh", "conferir-canais-host.sh",
                        "dominios-permitidos.txt", "README.md")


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


def conferir_versao(destino: Path, nova: str, atualizar: bool) -> list[str]:
    """Recusa (SystemExit) se `.puck` ou `.puck/versao` for incomum ou de outra versão sem --atualizar.
    Devolve avisos (rebaixamento e escopo de --atualizar)."""
    pasta, arq = destino / ".puck", destino / ".puck" / "versao"
    if pasta.is_symlink() or arq.is_symlink():
        raise SystemExit(".puck ou .puck/versao é link simbólico: recusado")
    if os.path.lexists(pasta) and not pasta.is_dir():
        raise SystemExit(".puck existe e não é diretório: recusado, nada foi escrito")
    if not arq.exists():
        return []
    if not arq.is_file():
        raise SystemExit(".puck/versao não é arquivo regular: recusado")
    atual = arq.read_text(encoding="utf-8", errors="replace").strip()
    if atual == nova:
        return []
    if not atualizar:
        motivo = f"projeto na {atual}" if VERSAO.fullmatch(atual) else "versão gravada ilegível"
        raise SystemExit(f"{motivo}, template na {nova}: nada foi escrito. Use --atualizar para trocar a versão")
    avisos = ["--atualizar só troca a versão gravada e cria o que faltar; arquivos já existentes não são atualizados (revise à mão)"]
    if VERSAO.fullmatch(atual):
        def chave(v: str) -> tuple[int, ...]:
            return tuple(int(x) for x in v[1:].split("."))
        if chave(nova) < chave(atual):
            avisos.insert(0, f"rebaixamento da versão {atual} para {nova}")
    return avisos


def gravar_versao(destino: Path, versao: str) -> None:
    """Grava `.puck/versao` por temporário exclusivo e os.replace: não segue nem trunca link/hardlink."""
    pasta = destino / ".puck"
    pasta.mkdir(exist_ok=True)
    tmp = pasta / f".versao.{os.getpid()}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o644)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(versao + "\n")
        os.replace(tmp, pasta / "versao")
    except BaseException:
        if os.path.lexists(tmp):
            os.unlink(tmp)
        raise


def mapa(templates: Path, com_pentest: bool, com_design: bool = False, com_cd: bool = False,
         com_detectivo: bool = False, stack: str | None = None,
         com_sandbox: bool = False, com_evals: bool = False,
         com_estabilidade: bool = False, com_acervo: bool = False) -> list[tuple[Path, str]]:
    """(origem, destino relativo no projeto). Com `stack`, os scripts de review da stack substituem os
    placeholders (um destino nunca aparece duas vezes) e o esqueleto entra na raiz."""
    proj = templates / "projeto"
    proprios = {proj / "README.md", proj / "gitignore.append"}  # documentação do template, não do projeto
    itens = [(f, f.relative_to(proj).as_posix()) for f in sorted(proj.rglob("*"))
             if f.is_file() and f not in proprios]
    if stack is not None:
        if stack not in STACKS:
            raise SystemExit(f"stack inválida {stack!r}: use {', '.join(STACKS)}")
        pasta = templates / "ci/stacks" / ("java" if stack in STACKS_JAVA_FRAMEWORK else stack)
        trocas = {f"scripts/ci/{n}": pasta / n for n in SCRIPTS_STACK}
        itens = [(trocas.get(d, o), d) for o, d in itens]
        esqueleto = templates / "ci/stacks" / stack / "esqueleto"
        itens += [(f, f.relative_to(esqueleto).as_posix()) for f in sorted(esqueleto.rglob("*")) if f.is_file()]
    itens += [(templates / "docs" / n, f"docs/{n}") for n in ("rules.md", "lib.md", "verificacao.md", "roadmap.md")]
    itens += [(templates / "docs/CHANGELOG.md", "CHANGELOG.md")]
    itens += [(templates / "ci/ci.yml", ".github/workflows/ci.yml"),
              (templates / "ci/ci-rapida.yml", ".github/workflows/ci-rapida.yml"),
              (templates / "ci/metricas-fluxo.yml", ".github/workflows/metricas-fluxo.yml"),
              (templates / "ci/metricas/metricas-fluxo.py", "scripts/ci/metricas-fluxo.py"),
              (templates / "ci/metricas/metricas-qualidade.py", "scripts/ci/metricas-qualidade.py"),
              (templates / "ci/metricas/requisitos-metricas.txt", "scripts/ci/requisitos-metricas.txt"),
              (templates / "ci/gate/verificar-gate.py", "scripts/ci/verificar-gate.py"),
              (templates / "ci/arquitetura/verificar-arquitetura.py", "scripts/ci/verificar-arquitetura.py")]
    dep = templates / "ci/dependencias"
    itens += [(dep / "dependabot.yml", ".github/dependabot.yml"),
              (dep / "auditoria-dependencias.yml", ".github/workflows/auditoria-dependencias.yml"),
              (dep / "requirements-pip-audit.txt", "scripts/ci/requirements-pip-audit.txt"),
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
    if com_detectivo:
        itens += [(templates / "ci/detectivo/historico-merges.yml", ".github/workflows/historico-merges.yml"),
                  (templates / "ci/detectivo/verificar-merges-pr.py", "scripts/ci/verificar-merges-pr.py")]
    if com_sandbox:
        sandbox = templates / "sandbox"
        itens += [(sandbox / n, f".devcontainer/{n}") for n in SANDBOX_DEVCONTAINER]
        itens += [(sandbox / "verificar-sandbox.py", "scripts/ci/verificar-sandbox.py")]
    if com_evals:
        itens.append((templates / "ci/evals.yml", ".github/workflows/evals.yml"))
        itens += [(templates.parent / "scripts" / nome, f"scripts/ci/{nome}") for nome in
                  ("validar-evals.py", "contrato_evals.py", "verificar-evidencia-evals.py")]
    if com_estabilidade:
        itens += [(templates / "ci/ambiente-efemero/executar.py", "scripts/ci/ambiente-efemero.py"),
                  (templates / "ci/ambiente-efemero/medir-restauracao.py", "scripts/ci/medir-restauracao.py"),
                  (templates / "ci/ambiente-efemero/conferir-rollback.py", "scripts/ci/conferir-rollback.py"),
                  (templates / "ci/ambiente-efemero/conferir-evidencias.py", "scripts/ci/conferir-evidencias.py"),
                  (templates / "ci/carga/executar.py", "scripts/ci/carga.py")]
    if com_acervo:
        itens.append((templates / "acervo/acervo.py", "scripts/acervo.py"))
    return itens


def conferir_caminhos(destino: Path, rels: list[str]) -> None:
    """Antes de qualquer escrita (#101): nenhum componente entre o destino e o alvo pode ser link
    simbólico, e o pai existente resolvido tem de ficar dentro do destino. `.gitignore` também não pode
    ser link. Uma violação recusa a execução inteira (SystemExit, nada escrito)."""
    base = destino.resolve()
    for rel in rels:
        partes = Path(rel).parts
        atual = destino
        for parte in partes[:-1]:
            atual = atual / parte
            if atual.is_symlink():
                raise SystemExit(f"{atual.relative_to(destino).as_posix()} é link simbólico: recusado, nada foi escrito")
            if not os.path.lexists(atual):
                break
        pai = (destino / rel).parent
        while not os.path.lexists(pai):
            pai = pai.parent
        if not pai.resolve().is_relative_to(base):
            raise SystemExit(f"{rel}: pasta fora do destino: recusado, nada foi escrito")
    gitignore = destino / ".gitignore"
    if gitignore.is_symlink():
        raise SystemExit(".gitignore é link simbólico: recusado, nada foi escrito")
    if os.path.lexists(gitignore) and not stat.S_ISREG(os.lstat(gitignore).st_mode):
        raise SystemExit(".gitignore não é arquivo regular: recusado, nada foi escrito")


SEM_SEGUIR = getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)


def _abrir_regular(caminho: Path, flags: int, modo: int = 0o644) -> int:
    """Abre sem seguir link e sem travar em FIFO; confere por fstat que é arquivo regular."""
    fd = os.open(caminho, flags | SEM_SEGUIR, modo)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise SystemExit(f"{caminho.name} não é arquivo regular: recusado")
    return fd


def _copiar(origem: Path, alvo: Path) -> None:
    """Cria o alvo com O_CREAT|O_EXCL|O_NOFOLLOW (nunca segue link nem sobrescreve) e o modo da origem."""
    modo = stat.S_IMODE(os.stat(origem).st_mode)
    dados = origem.read_bytes()
    fd = _abrir_regular(alvo, os.O_WRONLY | os.O_CREAT | os.O_EXCL, modo)
    with os.fdopen(fd, "wb") as fh:
        os.fchmod(fh.fileno(), modo)
        fh.write(dados)


def _ler_gitignore(caminho: Path) -> str | None:
    if not os.path.lexists(caminho):
        return None
    with os.fdopen(_abrir_regular(caminho, os.O_RDONLY), "rb") as fh:
        return fh.read().decode("utf-8")


def aplicar(destino: Path, templates: Path, com_pentest: bool, dry_run: bool, com_design: bool = False, com_cd: bool = False,
            com_detectivo: bool = False, stack: str | None = None, com_sandbox: bool = False,
            com_evals: bool = False, com_estabilidade: bool = False, com_acervo: bool = False) -> dict:
    if not destino.is_dir():
        raise SystemExit(f"destino inexistente: {destino}")
    itens = mapa(templates, com_pentest, com_design, com_cd, com_detectivo, stack, com_sandbox, com_evals,
                 com_estabilidade, com_acervo)
    faltando = [str(o) for o, _ in itens if not o.is_file()]
    if faltando:
        raise SystemExit("templates incompletos: " + ", ".join(faltando))
    conferir_caminhos(destino, [alvo for _, alvo in itens])
    rel = {"criados": [], "mantidos": [], "gitignore_acrescentadas": []}
    for origem, alvo_rel in itens:
        alvo = destino / alvo_rel
        if alvo.exists() or alvo.is_symlink():
            rel["mantidos"].append(alvo_rel)
            continue
        rel["criados"].append(alvo_rel)
        if not dry_run:
            alvo.parent.mkdir(parents=True, exist_ok=True)
            _copiar(origem, alvo)
    gitignore = destino / ".gitignore"
    atual = _ler_gitignore(gitignore)
    existentes = set(atual.splitlines()) if atual is not None else set()
    novas = [l for l in (templates / "projeto/gitignore.append").read_text(encoding="utf-8").splitlines()
             if l.strip() and l not in existentes]
    rel["gitignore_acrescentadas"] = [l for l in novas if not l.startswith("#")]
    if novas and rel["gitignore_acrescentadas"] and not dry_run:
        prefixo = "" if not existentes or atual.endswith("\n") else "\n"
        fd = _abrir_regular(gitignore, os.O_WRONLY | os.O_APPEND | os.O_CREAT)
        with os.fdopen(fd, "wb") as fh:
            fh.write((prefixo + "\n".join(novas) + "\n").encode("utf-8"))
    return rel


# v1.15.0 fatia 2 (rascunho): quadro e documentação ligados por padrão em projeto novo.
PADROES = {
    "documentacao": (".puck-documentacao.json", {"version": 1, "enabled": True}),
    "quadro": (".puck-quadro.json", {"version": 1, "enabled": True, "ferramenta": "plane"}),
    # Decisão do dono de 14/12/2026: o template gera o fluxo com o gate de especificação ligado.
    "fluxo": (".puck/gates.json", {
        "versao_esquema": 1, "testes": {"argv": ["bash", "scripts/ci/test-review.sh"], "timeout_s": 900},
        "extras": {}, "revisores_criticos": ["neo"], "politica_classificacao": ".puck/politica-classificacao.json",
        "checks": ["testes-e-segredos"], "exigir_especificacao": True}),
    "politica": (".puck/politica-classificacao.json", {"regras": [
        {"padrao": ".github/**", "nivel": "critica", "area": "ci", "checks": ["seguranca"]},
        {"padrao": "scripts/ci/**", "nivel": "critica", "area": "ci", "checks": ["seguranca"]},
        {"padrao": ".puck/**", "nivel": "critica", "area": "fluxo", "checks": ["seguranca"]},
        {"padrao": "**/migrations/**", "nivel": "critica", "area": "migracao", "checks": ["seguranca"]}]}),
}


def conferir_padroes(destino: Path, ligados: list[str]) -> None:
    """Recusa antes de escrever qualquer coisa se o alvo de um padrão for link ou não for arquivo regular."""
    if any("/" in PADROES[c][0] for c in ligados) and (destino / ".puck").is_symlink():
        raise SystemExit(".puck é link simbólico: recusado, nada foi escrito")
    for chave in ligados:
        alvo = destino / PADROES[chave][0]
        if alvo.is_symlink():
            raise SystemExit(f"{alvo.name} é link simbólico: recusado, nada foi escrito")
        if os.path.lexists(alvo) and not stat.S_ISREG(os.lstat(alvo).st_mode):
            raise SystemExit(f"{alvo.name} não é arquivo regular: recusado, nada foi escrito")


def gravar_padroes(destino: Path, ligados: list[str], dry_run: bool) -> dict:
    """Cria a configuração com O_EXCL; nunca sobrescreve a que o projeto já tem (inclusive desligada)."""
    rel = {"criados": [], "mantidos": []}
    for chave in ligados:
        nome, valor = PADROES[chave]
        alvo = destino / nome
        if os.path.lexists(alvo):
            rel["mantidos"].append(nome)
            continue
        rel["criados"].append(nome)
        if not dry_run:
            alvo.parent.mkdir(mode=0o755, exist_ok=True)
            fd = _abrir_regular(alvo, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(json.dumps(valor, ensure_ascii=False) + "\n")
    return rel


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("projeto", type=Path)
    ap.add_argument("--com-pentest", action="store_true", help="inclui pentest.yml, scripts de escopo/plano e escopo de exemplo")
    ap.add_argument("--com-cd", action="store_true", help="inclui cd-production.yml, rollback.yml e stubs scripts/cd/*.sh (falham até adaptar)")
    ap.add_argument("--com-detectivo", action="store_true",
                    help="inclui historico-merges.yml e scripts/ci/verificar-merges-pr.py (falha até existir .github/merges-base.json)")
    ap.add_argument("--com-design", action="store_true", help="inclui o padrão visual (tokens, componentes, animações) em design/")
    ap.add_argument("--com-sandbox", action="store_true",
                    help="inclui o devcontainer do sandbox da sessão orquestradora em .devcontainer/ e scripts/ci/verificar-sandbox.py")
    ap.add_argument("--com-evals", action="store_true", help="inclui o workflow de evidências de evals na promoção")
    ap.add_argument("--com-estabilidade", action="store_true", help="inclui ferramentas locais de estabilidade, restauração, rollback e carga")
    ap.add_argument("--com-acervo", action="store_true", help="instala o leitor offline do acervo fixado em .acervo.json")
    ap.add_argument("--stack", choices=STACKS,
                    help="usa os scripts de review da stack e copia o esqueleto mínimo (código, teste e manifesto)")
    ap.add_argument("--sem-documentacao", action="store_true",
                    help="não liga a documentação por padrão (.puck-documentacao.json) no projeto novo")
    ap.add_argument("--sem-fluxo", action="store_true",
                    help="não gera .puck/gates.json nem a política de classificação no projeto novo")
    ap.add_argument("--sem-quadro", action="store_true",
                    help="não liga o quadro (Plane) por padrão (.puck-quadro.json) no projeto novo")
    ap.add_argument("--dry-run", action="store_true", help="só lista o que faria")
    ap.add_argument("--versao", help="tag do Puck a fixar em .puck/versao (padrão: última tag do repositório do template)")
    ap.add_argument("--atualizar", action="store_true", help="permite trocar a versão já fixada no projeto")
    ap.add_argument("--templates", type=Path, default=PADRAO_TEMPLATES)
    a = ap.parse_args()
    destino, templates = a.projeto.resolve(), a.templates.resolve()
    if not destino.is_dir():
        raise SystemExit(f"destino inexistente: {destino}")
    versao = resolver_versao(a.versao, templates)
    ja_adequado = os.path.lexists(destino / ".puck" / "versao")
    avisos = conferir_versao(destino, versao, a.atualizar)
    ligados = [] if ja_adequado else [c for c, sem in (("documentacao", a.sem_documentacao), ("quadro", a.sem_quadro),
                                                       ("fluxo", a.sem_fluxo), ("politica", a.sem_fluxo)) if not sem]
    conferir_padroes(destino, ligados)
    for aviso in avisos:
        print(f"AVISO: {aviso}", file=sys.stderr)
    rel = aplicar(destino, templates, a.com_pentest, a.dry_run, a.com_design, a.com_cd, a.com_detectivo, a.stack,
                  a.com_sandbox, a.com_evals, a.com_estabilidade, a.com_acervo)
    padroes = gravar_padroes(destino, ligados, a.dry_run)
    if not a.dry_run:
        gravar_versao(destino, versao)
    modo = " (dry-run)" if a.dry_run else ""
    if ja_adequado:
        print("Padrões de quadro e documentação: projeto já adequado, nada ligado (decisão do dono de 10/12/2026).")
    else:
        for nome in padroes["criados"]:
            print(f"Padrão ligado{modo}: {nome}")
        for nome in padroes["mantidos"]:
            print(f"Padrão mantido (já existia): {nome}")
        for chave, sem in (("documentacao", a.sem_documentacao), ("quadro", a.sem_quadro), ("fluxo", a.sem_fluxo)):
            if sem:
                print(f"Padrão desligado por opção: {PADROES[chave][0]}")
    print(f"Criados{modo}: {len(rel['criados'])}")
    for c in rel["criados"]:
        print(f"  + {c}")
    print(f"Versão do Puck fixada: {versao}{modo}")
    print(f"Mantidos (já existiam; revisar à mão): {len(rel['mantidos'])}")
    for m in rel["mantidos"]:
        print(f"  = {m}")
    if rel["gitignore_acrescentadas"]:
        print(".gitignore: " + ", ".join(rel["gitignore_acrescentadas"]))
    if a.stack:
        print(f"Próximos passos: preencher <...> nos docs, adaptar só scripts/ci/architecture-review.sh (falha até lá) e abrir PR. "
              f"code-review.sh e security-review.sh da stack {a.stack} exigem as ferramentas da stack na CI completa.")
    else:
        print("Próximos passos: preencher <...> nos docs, adaptar scripts/ci/*-review.sh à stack (falham até lá) e abrir PR.")
    if a.com_detectivo:
        print("Detectivo: historico-merges.yml falha até existir .github/merges-base.json "
              '({"desde": {"main": "<sha>", "dev": "<sha>"}}; o criar-projeto grava no primeiro PR).')
    if a.com_sandbox:
        print("Sandbox: rodar python3 -I scripts/ci/verificar-sandbox.py .devcontainer (sai 0) e reabrir o projeto "
              "no contêiner (Dev Containers: Reopen in Container); leia .devcontainer/README.md (garantias e riscos).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
