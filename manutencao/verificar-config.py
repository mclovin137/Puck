#!/usr/bin/env python3
"""Verificações locais determinísticas da configuração ativa do repositório."""

from __future__ import annotations

import json
import argparse
import importlib.util
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EFFORTS = {"low", "medium"}
POLITICA = "manutencao/politica-classificacao.json"
REGRAS_CRITICAS = (
    "clientes/**", "manutencao/*.sh", "manutencao/*.py", "infra/**", "agents/scripts/gateway-*.py",
    "agents/scripts/fluxo.py", "agents/scripts/registrar-gate.py", "agents/scripts/registrar-trace.py",
    "agents/scripts/pasta_segura.py",
    "agents/scripts/validar-plano.py",
    "agents/scripts/docflow.py", "agents/hooks/guarda-ficha-delegacao.py",
    "agents/hooks/registrar-autoria-parecer.py", "agents/fluxos/*",
    "agents/scripts/especificacao.py", "agents/scripts/validar-prd.py", "agents/scripts/validar-card.py",
    "agents/scripts/verificar-rastreabilidade.py",
)
# Exceção de segurança (rules.md#esforço-modelos-e-custo): somente Neo e Mr. Robot (pentest) podem usar high.
HIGH_EFFORT_ALLOWED = {"clientes/codex/agents/neo.toml", "clientes/claude/agents/neo.md",
                       "clientes/codex/agents/mr_robot.toml", "clientes/claude/agents/mr-robot.md"}
MODEL_RE = re.compile(r"(?m)^\s*model\s*=\s*[\"']([^\"']+)[\"']")
EFFORT_RE = re.compile(r"(?m)^\s*model_reasoning_effort\s*=\s*[\"']([^\"']+)[\"']")
LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]+)\)")


def rel_posix(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def tracked_files() -> list[Path]:
    output = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "-co", "--exclude-standard"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return [ROOT / line for line in output.splitlines() if line]


def validate_models(files: list[Path]) -> list[str]:
    errors: list[str] = []
    for path in files:
        if path.suffix != ".toml" or not path.is_file():
            continue
        try:
            config = tomllib.loads(path.read_text(encoding="utf-8"))
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
            errors.append(f"{path.relative_to(ROOT)}: TOML inválido: {exc}")
            continue
        effort = config.get("model_reasoning_effort")
        allowed = EFFORTS | ({"high"} if rel_posix(path) in HIGH_EFFORT_ALLOWED else set())
        if effort is not None and effort not in allowed:
            errors.append(f"{path.relative_to(ROOT)}: esforço deve ser low/medium, recebido {effort!r}")
        model = config.get("model")
        if model is not None and not isinstance(model, str):
            errors.append(f"{path.relative_to(ROOT)}: model deve ser texto")
    return errors


def validate_agent_references() -> list[str]:
    config_path = ROOT / "clientes/codex/config.toml"
    if not config_path.is_file():
        return ["clientes/codex/config.toml: configuração principal ausente"]
    try:
        config = tomllib.loads(config_path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        return [f"clientes/codex/config.toml: configuração de agentes inválida: {exc}"]
    errors: list[str] = []
    agents = config.get("agents", {})
    if not isinstance(agents, dict):
        return ["clientes/codex/config.toml: seção agents inválida"]
    for name, agent in agents.items():
        ref = agent.get("config_file") if isinstance(agent, dict) else None
        if not isinstance(ref, str):
            errors.append(f"clientes/codex/config.toml: agents.{name} sem config_file")
            continue
        target = ROOT / "clientes/codex" / ref
        if not target.is_file():
            errors.append(f"clientes/codex/config.toml: agents.{name} referencia arquivo ausente {ref}")
    return errors


def validate_agent_sandboxes(files: list[Path]) -> list[str]:
    errors: list[str] = []
    for path in files:
        if path.parent != ROOT / "clientes/codex/agents" or path.suffix != ".toml" or not path.is_file():
            continue
        try:
            config = tomllib.loads(path.read_text(encoding="utf-8"))
        except (tomllib.TOMLDecodeError, UnicodeDecodeError):
            continue  # Sintaxe recebe erro específico em validate_files.
        sandbox = config.get("sandbox_mode")
        if sandbox is not None and sandbox not in {"read-only", "workspace-write"}:
            errors.append(f"{path.relative_to(ROOT)}: sandbox_mode não permitido: {sandbox!r}")
    return errors


BINARIOS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".woff", ".woff2", ".pdf"}


def validate_files(files: list[Path]) -> list[str]:
    errors: list[str] = []
    for path in files:
        if not path.is_file() or path.suffix.lower() in BINARIOS:
            continue
        rel = path.relative_to(ROOT)
        try:
            data = path.read_bytes()
        except OSError as exc:
            errors.append(f"{rel}: não foi possível ler: {exc}")
            continue
        try:
            content = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            errors.append(f"{rel}: não é UTF-8 válido: {exc}")
            continue
        if path.suffix == ".json":
            try:
                json.loads(content)
            except json.JSONDecodeError as exc:
                errors.append(f"{rel}: JSON inválido na linha {exc.lineno}: {exc.msg}")
        elif path.suffix == ".toml":
            try:
                tomllib.loads(content)
            except tomllib.TOMLDecodeError as exc:
                errors.append(f"{rel}: TOML inválido: {exc}")
        elif path.suffix == ".sh":
            result = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
            if result.returncode:
                errors.append(f"{rel}: bash -n falhou: {result.stderr.strip()}")
    return errors


def validate_links(files: list[Path]) -> list[str]:
    errors: list[str] = []
    for path in files:
        if path.suffix != ".md" or not path.is_file():
            continue
        for target in LINK_RE.findall(path.read_text(encoding="utf-8")):
            target = target.strip().split(maxsplit=1)[0].strip("<>")
            if not target or target.startswith(("https://", "http://", "mailto:", "#")):
                continue
            target_path = target.split("#", 1)[0].split("?", 1)[0]
            if target_path and not (path.parent / target_path).resolve().exists():
                errors.append(f"{path.relative_to(ROOT)}: link local inexistente: {target_path}")
    return errors


def is_active_markdown(path: Path) -> bool:
    rel = path.relative_to(ROOT).as_posix()
    if path.suffix != ".md" or rel.endswith("/UPSTREAM.md"):
        return False
    if rel.startswith("agents/templates/projeto/"):
        return False  # arquivos para copiar: links valem na estrutura do projeto de destino
    if rel in {"README.md", "agents/AGENTS.md", "agents/rules.md"}:
        return True
    return (
        rel.startswith(("agents/agentes/", "agents/playbooks/", "clientes/claude/agents/", "docs/", "agents/templates/"))
        or re.fullmatch(r"agents/skills/[^/]+/SKILL\.md", rel) is not None
    )


def validate_ci_workflows(files: list[Path]) -> list[str]:
    errors: list[str] = []
    workflows = [p for p in files if p.is_relative_to(ROOT / ".github/workflows") and p.suffix in {".yml", ".yaml"}]
    for path in workflows:
        content = path.read_text(encoding="utf-8")
        rel = path.relative_to(ROOT)
        if not re.search(r"(?m)^permissions:\s*\n\s+contents:\s*read\s*$", content):
            errors.append(f"{rel}: declarar permissions contents: read")
        for action in re.findall(r"(?m)^\s+-?\s*uses:\s*([^\s#]+)", content):
            if not re.fullmatch(r"[^@]+@[0-9a-f]{40}", action):
                errors.append(f"{rel}: ação externa sem SHA imutável: {action}")
        writes = re.findall(r"(?m)^[^#\n]*?\b([a-z-]+)\s*:\s*['\"]?(write(?:-all)?)\b", content)
        write_all = re.search(r"(?m)^[^#\n]*\bpermissions\s*:\s*['\"]?write-all\b", content)
        if path.name != "tag-versao.yml":
            if writes or write_all:
                errors.append(f"{rel}: permissão de escrita (write/write-all) só é permitida em tag-versao.yml")
        else:
            outros = [scope for scope, _ in writes if scope != "contents"]
            if write_all or outros or len(writes) > 1:
                errors.append(f"{rel}: só um contents: write no job tag; nenhuma outra escrita")
            if not re.search(r"(?m)^\s+workflow_run:\s*$", content):
                errors.append(f"{rel}: deve ser disparado por workflow_run da CI")
        if "actions/checkout@" in content and not re.search(r"(?m)^\s+persist-credentials:\s*false\s*$", content):
            errors.append(f"{rel}: checkout deve desativar persist-credentials")
        if path.name != "ci.yml":
            continue  # demais workflows: só permissões, SHA e credenciais; gate obrigatório é da CI principal
        required = ("code-review", "security-review", "test-review", "architecture-review")
        for job in required:
            if not re.search(rf"(?m)^\s+{re.escape(job)}:\s*$", content):
                errors.append(f"{rel}: job obrigatório ausente: {job}")
        if not re.search(r"(?m)^\s+if:\s*\$\{\{\s*always\(\)\s*\}\}\s*$", content):
            errors.append(f"{rel}: gate final deve usar always()")
        needs = re.search(r"(?m)^\s+needs:\s*\[([^]]+)\]", content)
        if not needs or not set(required).issubset({item.strip() for item in needs.group(1).split(",")}):
            errors.append(f"{rel}: gate deve depender dos quatro jobs obrigatórios")
        for name in ("CODE", "SECURITY", "TEST", "ARCHITECTURE"):
            if not re.search(rf"test \"\${name}\" = success", content):
                errors.append(f"{rel}: gate não exige sucesso de {name}")
    return errors


def validate_gates(root: Path = ROOT) -> list[str]:
    """O Puck é um repositório ativado: o gates.json é obrigatório e não pode perder o mínimo."""
    nome = ".puck/gates.json"
    try:
        dados = json.loads((root / nome).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"{nome}: ausente ou ilegível: {exc}"]
    if not isinstance(dados, dict):
        return [f"{nome}: deve ser um objeto"]
    errors: list[str] = []
    for campo, exigido in (("revisores_criticos", "neo"), ("checks", "testes-e-segredos")):
        valor = dados.get(campo)
        if not isinstance(valor, list) or exigido not in valor:
            errors.append(f"{nome}: {campo} deve incluir {exigido}")
    if dados.get("politica_classificacao") != POLITICA:
        errors.append(f"{nome}: politica_classificacao deve ser {POLITICA}")
    return errors + validate_politica(root)


def validate_politica(root: Path) -> list[str]:
    """A política não pode perder nem rebaixar as regras críticas obrigatórias."""
    spec = importlib.util.spec_from_file_location("classificar_mudanca", ROOT / "agents/scripts/classificar-mudanca.py")
    classificador = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(classificador)
    try:
        regras = classificador.ler_politica(root / POLITICA)
    except classificador.ErroClassificacao as exc:
        return [f"{POLITICA}: {exc}"]
    criticas = {regra["padrao"] for regra in regras if regra["nivel"] == "critica"}
    return [f"{POLITICA}: regra obrigatória ausente ou abaixo de critica: {padrao}"
            for padrao in REGRAS_CRITICAS if padrao not in criticas]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verifica sintaxe, links ativos, aliases Codex, modelos, sandboxes e contratos dos workflows."
    )
    parser.add_argument("--security-only", action="store_true", help="verifica permissões de workflows e sandboxes de agentes")
    args = parser.parse_args()
    files = tracked_files()
    if args.security_only:
        errors = validate_agent_references() + validate_agent_sandboxes(files) + validate_ci_workflows(files)
        if errors:
            print("\n".join(f"ERRO: {error}" for error in errors), file=sys.stderr)
            return 1
        print("Superfícies de permissões de workflow/agentes válidas.")
        return 0
    active_docs = [path for path in files if is_active_markdown(path)]
    errors = validate_files(files) + validate_models(files) + validate_agent_references() + validate_agent_sandboxes(files) + validate_links(active_docs) + validate_ci_workflows(files) + validate_gates()
    for contract in ("docs/rules.md", "docs/lib.md", "docs/verificacao.md"):
        if not (ROOT / contract).is_file():
            errors.append(f"{contract}: documento obrigatório ausente")
    if errors:
        print("\n".join(f"ERRO: {error}" for error in errors), file=sys.stderr)
        return 1
    print(f"Configuração válida: sintaxe, esforço/modelo e links locais ({len(files)} arquivos).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
