#!/usr/bin/env python3
"""Métricas e contratos arquiteturais Python sem executar código do candidato."""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
from pathlib import PurePosixPath

HEX_SHA = re.compile(r"^[0-9a-f]{40}$")
CONFIG = "manutencao/arch-fitness.config.json"


class InvalidConfig(ValueError):
    pass


def load_config(raw: str) -> dict:
    try:
        config = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise InvalidConfig(f"JSON inválido na linha {exc.lineno}") from exc
    if not isinstance(config, dict) or set(config) != {"version", "python"} or config["version"] != 1:
        raise InvalidConfig("schema raiz inválido; esperado version=1 e python")
    section = config["python"]
    if not isinstance(section, dict) or set(section) != {"include", "exclude", "forbid_imports", "max_new_cycles"}:
        raise InvalidConfig("schema python inválido")
    if not isinstance(section["include"], list) or not section["include"] or not all(isinstance(x, str) for x in section["include"]):
        raise InvalidConfig("python.include deve declarar diretórios")
    if not isinstance(section["exclude"], list) or not all(isinstance(x, str) for x in section["exclude"]):
        raise InvalidConfig("python.exclude deve ser uma lista de diretórios")
    if not isinstance(section["forbid_imports"], dict):
        raise InvalidConfig("python.forbid_imports deve ser um mapa de arquivo para módulos")
    for path, modules in section["forbid_imports"].items():
        if not isinstance(path, str) or not isinstance(modules, list) or not all(isinstance(m, str) for m in modules):
            raise InvalidConfig("entrada inválida em python.forbid_imports")
    limit = section["max_new_cycles"]
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 0:
        raise InvalidConfig("python.max_new_cycles deve ser inteiro não negativo")
    for item in section["include"] + section["exclude"] + list(section["forbid_imports"]):
        path = PurePosixPath(item)
        if path.is_absolute() or ".." in path.parts:
            raise InvalidConfig(f"caminho fora do repositório: {item}")
    return section


def git_text(repo: str, *args: str) -> str:
    return subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True, text=True).stdout


def tree_files(repo: str, sha: str) -> list[str]:
    return git_text(repo, "ls-tree", "-r", "--name-only", sha).splitlines()


def source_at(repo: str, sha: str, path: str) -> str:
    return git_text(repo, "show", f"{sha}:{path}")


class Facts(ast.NodeVisitor):
    def __init__(self, module_names: dict[str, str]):
        self.module_names = module_names
        self.imports: set[str] = set()
        self.edges: set[str] = set()
        self.functions: dict[str, int] = {}
        self._functions: list[str] = []

    def resolve_local(self, name: str) -> str | None:
        parent = self._module.rpartition(".")[0]
        source_path = self.module_names.get(self._module, "")
        if source_path.endswith("/__init__.py"):
            parent = self._module
        candidates = {candidate for candidate in (name, f"{parent}.{name}" if parent else name)
                      if candidate in self.module_names}
        if len(candidates) > 1:
            raise InvalidConfig(f"import local ambíguo em {self._module}: {name}")
        return next(iter(candidates), None)

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.imports.add(alias.name.split(".", 1)[0])
            target = self.resolve_local(alias.name)
            if target:
                self.edges.add(target)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.module:
            self.imports.add(node.module.split(".", 1)[0])
        if node.level:
            source_path = self.module_names.get(self._module, "")
            package = self._module if source_path.endswith("/__init__.py") else self._module.rpartition(".")[0]
            parts = package.split(".") if package else []
            if node.level > len(parts):
                raise InvalidConfig(f"import relativo fora do pacote: {self._module}")
            prefix = ".".join(parts[: len(parts) - node.level + 1])
            target = ".".join(x for x in (prefix, node.module or "") if x)
        else:
            target = node.module or ""
        resolved = target if node.level and target in self.module_names else (self.resolve_local(target) if not node.level else None)
        if resolved and resolved != self._module:
            self.edges.add(resolved)
        for alias in node.names:
            candidate = f"{target}.{alias.name}" if target else alias.name
            local = candidate if node.level and candidate in self.module_names else (self.resolve_local(candidate) if not node.level else None)
            if local:
                self.edges.add(local)

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        key = ".".join([*self._functions, node.name])
        complexity = 1 + sum(isinstance(n, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp, ast.Match)) for n in ast.walk(node))
        complexity += sum(isinstance(n, ast.BoolOp) and len(n.values) > 1 for n in ast.walk(node))
        self.functions[key] = complexity
        self._functions.append(node.name)
        for child in node.body:
            self.visit(child)
        self._functions.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def analyze(self, source: str, module: str) -> None:
        self._module = module
        self.visit(ast.parse(source))


def cyclic_components(graph: dict[str, set[str]]) -> set[tuple[str, ...]]:
    index = 0
    indices: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    active: set[str] = set()
    cycles: set[tuple[str, ...]] = set()

    def visit(node: str) -> None:
        nonlocal index
        indices[node] = low[node] = index
        index += 1
        stack.append(node)
        active.add(node)
        for target in graph.get(node, set()):
            if target not in graph:
                continue
            if target not in indices:
                visit(target)
                low[node] = min(low[node], low[target])
            elif target in active:
                low[node] = min(low[node], indices[target])
        if low[node] == indices[node]:
            component: list[str] = []
            while True:
                member = stack.pop()
                active.remove(member)
                component.append(member)
                if member == node:
                    break
            if len(component) > 1 or node in graph.get(node, set()):
                cycles.add(tuple(sorted(component)))

    for node in graph:
        if node not in indices:
            visit(node)
    return cycles


def in_scope(path: str, config: dict) -> bool:
    return path.endswith(".py") and any(path.startswith(root.rstrip("/") + "/") for root in config["include"]) and not any(path.startswith(root.rstrip("/") + "/") for root in config["exclude"])


def module_map(paths: list[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for path in paths:
        if not path.endswith(".py"):
            continue
        module = path[:-3].replace("/", ".").replace("-", "_")
        if module.endswith(".__init__"):
            module = module[: -len(".__init__")]
        result[module] = path
    return result


def analyze_tree(repo: str, sha: str, paths: list[str], config: dict, *, require_coverage: bool = True) -> tuple[dict, list[str]]:
    relevant = [p for p in paths if in_scope(p, config)]
    modules = module_map(relevant)
    names = {path: module for module, path in modules.items()}
    coverage_errors = []
    if require_coverage:
        if not relevant:
            coverage_errors.append("escopo Python sem arquivos: revisão não executada")
        for root in config["include"]:
            if not any(path.startswith(root.rstrip("/") + "/") for path in relevant):
                coverage_errors.append(f"diretório declarado sem cobertura Python: {root}")
        for path in config["forbid_imports"]:
            if path not in relevant:
                coverage_errors.append(f"contrato de imports sem arquivo Python coberto: {path}")
    graph: dict[str, set[str]] = {}
    functions: dict[str, dict[str, int]] = {}
    forbidden: list[str] = []
    syntax_errors: list[str] = coverage_errors
    total_imports = 0
    for path in relevant:
        module = names[path]
        facts = Facts(modules)
        try:
            facts.analyze(source_at(repo, sha, path), module)
        except (SyntaxError, UnicodeDecodeError):
            syntax_errors.append(path)
            continue
        graph[module] = facts.edges
        functions[path] = facts.functions
        total_imports += len(facts.imports)
        prohibited = set(config["forbid_imports"].get(path, []))
        forbidden.extend(f"{path}: módulo proibido {name}" for name in sorted(facts.imports & prohibited))
    return {
        "python_files": len(relevant),
        "module_edges": sum(len(targets) for targets in graph.values()),
        "functions": functions,
        "function_count": sum(map(len, functions.values())),
        "complexity_sum": sum(sum(values.values()) for values in functions.values()),
        "imports": total_imports,
        "cycles": cyclic_components(graph),
    }, syntax_errors + forbidden


def markdown_report(report: dict) -> str:
    delta = report["delta"]
    lines = [
        "## Revisão arquitetural automática (Python)",
        "",
        f"- Base: `{report['base']}`; candidato: `{report['head']}`.",
        f"- Cobertura: {report['coverage']}.",
        f"- Arquivos Python: {delta['python_files']['base']} → {delta['python_files']['head']}.",
        f"- Funções: {delta['function_count']['base']} → {delta['function_count']['head']}; soma de complexidade ciclomática aproximada: {delta['complexity_sum']['base']} → {delta['complexity_sum']['head']} (informativa).",
        f"- Arestas internas de import: {delta['module_edges']['base']} → {delta['module_edges']['head']}.",
        f"- Novos componentes cíclicos: {delta['new_cycle_components']} (limite declarado: {report['max_new_cycles']}).",
        f"- Violações de imports proibidos: {len(report['forbidden_imports'])}.",
        "",
        "Métricas são indicativas; este adaptador cobre somente os diretórios Python declarados. Nenhum fonte, prompt ou conteúdo foi incluído no relatório.",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=".")
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--output-json", required=True)
    parser.add_argument("--output-md", required=True)
    args = parser.parse_args()
    for label, sha in (("base", args.base), ("head", args.head)):
        if not HEX_SHA.fullmatch(sha):
            parser.error(f"{label} deve ser SHA de commit imutável com 40 caracteres hexadecimais")
        git_text(args.repo, "cat-file", "-e", f"{sha}^{{commit}}")
    config = load_config(source_at(args.repo, args.head, CONFIG))
    head_paths = tree_files(args.repo, args.head)
    base_paths = tree_files(args.repo, args.base)
    base, _ = analyze_tree(args.repo, args.base, base_paths, config, require_coverage=False)
    head, issues = analyze_tree(args.repo, args.head, head_paths, config)
    if issues:
        for issue in issues:
            print(f"ERRO: {issue}", file=sys.stderr)
        return 1
    new_cycles = head["cycles"] - base["cycles"]
    if len(new_cycles) > config["max_new_cycles"]:
        print(f"ERRO: {len(new_cycles)} novos componentes cíclicos excedem o limite declarado", file=sys.stderr)
        return 1
    report = {
        "base": args.base,
        "head": args.head,
        "coverage": "Python AST nos diretórios declarados; Java/JavaScript/TypeScript e imports dinâmicos não implementados",
        "max_new_cycles": config["max_new_cycles"],
        "forbidden_imports": [],
        "delta": {
            key: {"base": base[key], "head": head[key]}
            for key in ("python_files", "module_edges", "function_count", "complexity_sum", "imports")
        } | {"base_cycle_components": len(base["cycles"]), "head_cycle_components": len(head["cycles"]), "new_cycle_components": len(new_cycles)},
    }
    with open(args.output_json, "w", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        output.write("\n")
    with open(args.output_md, "w", encoding="utf-8") as output:
        output.write(markdown_report(report))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except InvalidConfig as exc:
        print(f"ERRO: configuração arquitetural inválida: {exc}", file=sys.stderr)
        raise SystemExit(2)
