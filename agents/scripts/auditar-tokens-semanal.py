#!/usr/bin/env python3
"""Analisa agregados locais de tokens e abre uma PR semanal somente com achados válidos."""
from __future__ import annotations

import argparse
import fcntl
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from typing import Any
from zoneinfo import ZoneInfo

AGENTS_ROOT = Path(__file__).resolve().parents[1]
ROOT = AGENTS_ROOT.parent
SUPPORT = AGENTS_ROOT / "agentes/spock/tokens-semanal"
PROMPT = SUPPORT / "prompt.md"
FINDINGS_SCHEMA = SUPPORT / "findings.schema.json"
MONITOR = Path.home() / ".agents/scripts/monitor-tokens.py"
ANALISADOR = Path.home() / ".agents/scripts/analisar-fluxo.py"
SINAIS_FLUXO = {"retrabalho_alto", "etapa_mais_lenta", "escalada_ao_dono", "evals_abaixo", "coleta_incompleta"}
MAX_ETAPAS_FLUXO = 40
MAX_SINAIS_FLUXO = 20
HOOK = Path.home() / ".agents/hooks/guarda-push-gitleaks.sh"
GITLEAKS_CONFIG_REF = "origin/main:agents/hooks/gitleaks.toml"  # config lida como dado do git, nunca da cópia de trabalho
NO_HOOKS = ["-c", "core.hooksPath=/dev/null"]  # hooks do repositório são código e não rodam nesta rotina
MAX_INPUT_BYTES = 100_000
MAX_ROWS = 100
MAX_FINDINGS = 8
EXEC_TIMEOUT_SECONDS = 300
GITHUB_REPOS = {"puck": "mclovin137/Puck"}
PUBLISH_REPO = "mclovin137/Puck"
FIELDS = ("entrada", "cache_lida", "cache_escrita", "saida", "raciocinio")
CLIENTS = ("claude", "codex", "gemini")  # gemini: v1.14.0 fatia 4
EFFORTS = {"low", "medium", "high", "xhigh", "desconhecido", "n/d"}
AGENTS = {
    "oraculo", "severino", "yoda", "patrick_jane", "neo", "jarvis", "c4_diagram_generator",
    "sherlock", "tyrion", "leonardo_da_vinci", "leonardo-da-vinci", "mr_robot", "mr-robot",
    "produto", "designer", "zima_blue", "zima-blue", "spock", "ultron", "worker", "main", "desconhecido", "outro",
}
SAFE_SLUG = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.+-]{0,63}$")
UUID = re.compile(r"(?i)\b[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\b")
URL_OR_PATH = re.compile(r"(?i)(https?://|www\.|(?:^|\s)(?:/|~[/\\]|[a-z]:[/\\]))")
SECRET = re.compile(r"(?i)(sk-[a-z0-9_-]{16,}|gh[pousr]_[a-z0-9]{20,}|bearer\s+[a-z0-9._-]{16,}|api[_-]?key\s*[:=]|(?:AKIA|ASIA)[A-Z0-9]{16}|xox[baprs]-[a-z0-9-]{20,}|AIza[0-9A-Za-z_-]{30,})")


class RoutineError(Exception):
    """Erro seguro para registrar sem incluir payloads ou caminhos privados."""


def call(argv: list[str], *, timeout: int = 30, cwd: Path | None = None,
         input_text: str | None = None) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(argv, cwd=cwd, input=input_text, text=True, capture_output=True,
                               timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        raise RoutineError("timeout") from exc
    except OSError as exc:
        raise RoutineError("comando_indisponivel") from exc
    return result


def validate_schedule(repo: Path) -> None:
    text = (repo / "infra/systemd/puck-tokens-semanal.timer").read_text(encoding="utf-8")
    if "OnCalendar=Mon *-*-* 00:00:00 America/Sao_Paulo" not in text or "Persistent=true" not in text:
        raise RoutineError("agenda_invalida")


def validate_prerequisites(repo: Path, *, real_run: bool) -> None:
    for binary in ("python3", "codex", "git", "gh"):
        if shutil.which(binary) is None:
            raise RoutineError("pre_requisito_ausente")
    if not MONITOR.is_file() or not PROMPT.is_file() or not FINDINGS_SCHEMA.is_file():
        raise RoutineError("arquivo_de_apoio_ausente")
    if real_run and (not HOOK.is_file() or shutil.which("gitleaks") is None):
        raise RoutineError("scanner_ou_guarda_ausente")
    check = call(["git", "-C", str(repo), "rev-parse", "--is-inside-work-tree"])
    if check.returncode != 0 or check.stdout.strip() != "true":
        raise RoutineError("repositorio_invalido")
    validate_origin(repo)


def normalize_github_remote(value: str) -> str | None:
    """Retorna owner/repo apenas para URLs GitHub simples, sem credenciais/parâmetros."""
    if not isinstance(value, str) or not value or value != value.strip():
        return None
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme:
        if parsed.scheme not in {"https", "ssh"} or parsed.hostname != "github.com":
            return None
        try:
            port = parsed.port
        except ValueError:
            return None
        if parsed.query or parsed.fragment or port is not None or parsed.password is not None:
            return None
        if parsed.scheme == "https" and (parsed.username is not None or parsed.password is not None):
            return None
        if parsed.scheme == "ssh" and parsed.username not in {None, "git"}:
            return None
        path = parsed.path
    else:
        match = re.fullmatch(r"(?:(git)@)?github\.com:([^?#]+)", value, re.IGNORECASE)
        if not match:
            return None
        path = "/" + match.group(2)
    path = path.removeprefix("/")
    if path.endswith(".git"):
        path = path[:-4]
    parts = path.split("/")
    if len(parts) != 2 or not all(re.fullmatch(r"[A-Za-z0-9_.-]+", part) for part in parts):
        return None
    return "/".join(part.lower() for part in parts)


def validate_origin(repo: Path) -> None:
    fetch = call(["git", "-C", str(repo), "remote", "get-url", "--all", "origin"])
    push = call(["git", "-C", str(repo), "remote", "get-url", "--push", "--all", "origin"])
    fetch_urls = fetch.stdout.splitlines() if fetch.returncode == 0 else []
    push_urls = push.stdout.splitlines() if push.returncode == 0 else []
    if (not fetch_urls or not push_urls
            or any(normalize_github_remote(url) != PUBLISH_REPO.lower() for url in fetch_urls + push_urls)):
        raise RoutineError("repositorio_fora_do_escopo")


def safe_int(value: Any, *, nullable: bool = False) -> int | None:
    if nullable and value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise RoutineError("metrica_invalida")
    return value


def safe_rate(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
        raise RoutineError("metrica_invalida")
    return round(float(value), 4)


def safe_label(value: Any, *, default: str = "desconhecido") -> str:
    if value is None:
        return default
    if not isinstance(value, str) or not SAFE_SLUG.fullmatch(value) or UUID.search(value) or URL_OR_PATH.search(value):
        return "outro"
    return value.lower()


def safe_agent(value: Any) -> str:
    label = safe_label(value)
    return label if label in AGENTS else "outro"


INJECTION_TERMS = {"ignore", "prompt", "system", "execute", "secret", "reveal", "rules", "instructions"}


def safe_flow_label(value: Any) -> str:
    label = safe_label(value)
    if any(part in INJECTION_TERMS for part in re.split(r"[-_.]+", label)):
        return "outro"
    return label


def safe_model(value: Any) -> str:
    label = safe_label(value)
    prefixes = ("gpt-", "claude-", "o1", "o3", "o4", "gemini-", "deepseek-", "llama-", "mistral-", "qwen-")
    if any(part in INJECTION_TERMS for part in re.split(r"[-_.]+", label)):
        return "outro"
    return label if label in {"desconhecido", "n/d"} or label.startswith(prefixes) else "outro"


def safe_skill(value: Any) -> str:
    label = safe_label(value)
    available = {path.name.lower() for base in (AGENTS_ROOT / "skills", AGENTS_ROOT / "plugins/fluxo/skills")
                 if base.is_dir() for path in base.iterdir() if path.is_dir()}
    return label if label in available else "outro"


def safe_skill_quality(value: Any, sessions: int) -> dict[str, int | None]:
    if not isinstance(value, dict):
        raise RoutineError("metrica_invalida")
    samples = safe_int(value.get("amostras"))
    with_result = safe_int(value.get("sessoes_com_resultado"))
    without_result = safe_int(value.get("sessoes_sem_resultado"))
    results = {key: safe_int(value.get(key), nullable=True) for key in ("aceito", "retrabalho", "bloqueado")}
    if with_result + without_result != sessions or samples < with_result:
        raise RoutineError("metrica_invalida")
    if samples == 0:
        if any(count is not None for count in results.values()):
            raise RoutineError("metrica_invalida")
    elif with_result == 0 or any(count is None for count in results.values()) or sum(results.values()) != samples:
        raise RoutineError("metrica_invalida")
    return {"amostras": samples, **results, "sessoes_com_resultado": with_result,
            "sessoes_sem_resultado": without_result}


META_TURNOS_SEM_ESCRITA_POR_ARQUIVO = 6
META_CONTEXTO_MEDIO_POR_RESPOSTA = 120_000
RESUMO_INT_KEYS = ("respostas", "respostas_com_atividade", "respostas_sem_escrita", "arquivos_escritos", "arquivos_via_shell",
                   "arquivos_via_ferramenta", "respostas_com_entrada", "tokens_entrada", "contexto_medio_por_resposta", "percentil_90_contexto")
ACTIVITIES = ("codigo", "teste", "documentacao", "configuracao", "mista", "sem_escrita", "n/d")


SUBCATEGORIAS = ("analise", "conversa", "n/d")  # v1.14.0 fatia 3: detalhe de sem_escrita


def safe_subcategorias(value: Any) -> dict[str, Any] | None:
    """Detalhe de sem_escrita (análise × conversa); ausente em coletor antigo => None."""
    if value is None:
        return None
    if not isinstance(value, dict) or not set(value) <= set(SUBCATEGORIAS):
        raise RoutineError("agregado_invalido")
    result = {}
    for nome in SUBCATEGORIAS:
        if nome not in value:
            continue
        parte = value[nome]
        if not isinstance(parte, dict):
            raise RoutineError("agregado_invalido")
        result[nome] = {"respostas": safe_int(parte.get("respostas", 0)), "tokens": safe_tokens(parte.get("tokens"))}
    return result


def safe_activity_rows(rows: Any) -> list[dict[str, Any]]:
    if not isinstance(rows, list) or len(rows) > len(ACTIVITIES):
        raise RoutineError("agregados_fora_do_limite")
    result = []
    for row in rows:
        if not isinstance(row, dict) or row.get("categoria") not in ACTIVITIES:
            raise RoutineError("agregado_invalido")
        result.append({"categoria": row["categoria"], "respostas": safe_int(row.get("respostas", 0)),
                       "tokens": safe_tokens(row.get("tokens")),
                       "participacao_saida_pct": safe_optional_number(row.get("participacao_saida_pct")),
                       "participacao_entrada_pct": safe_optional_number(row.get("participacao_entrada_pct")),
                       "arquivos_escritos": safe_int(row.get("arquivos_escritos"), nullable=True),
                       "saida_por_arquivo": safe_optional_number(row.get("saida_por_arquivo")),
                       "arquivos_via_shell": safe_int(row.get("arquivos_via_shell"), nullable=True),
                       "respostas_com_entrada": safe_int(row.get("respostas_com_entrada"), nullable=True),
                       "contexto_medio_por_resposta": safe_int(row.get("contexto_medio_por_resposta"), nullable=True),
                       "percentil_90_contexto": safe_int(row.get("percentil_90_contexto"), nullable=True)})
        detalhe = safe_subcategorias(row.get("subcategorias")) if row["categoria"] == "sem_escrita" else None
        if detalhe is not None:
            result[-1]["subcategorias"] = detalhe
    return result


def safe_resumo(value: Any) -> dict[str, Any]:
    value = value if isinstance(value, dict) else {}
    result: dict[str, Any] = {key: safe_int(value.get(key), nullable=True) for key in RESUMO_INT_KEYS}
    result["turnos_sem_escrita_por_arquivo_escrito"] = safe_optional_number(value.get("turnos_sem_escrita_por_arquivo_escrito"))
    return result


def economy_metrics(sem_escrita: int | None, files: int | None, input_total: int | None, with_input: int | None) -> dict[str, Any]:
    return {"turnos_sem_escrita_por_arquivo_escrito": round(sem_escrita / files, 2) if sem_escrita is not None and files else None,
            "contexto_medio_por_resposta": round(input_total / with_input) if input_total is not None and with_input else None}


def safe_activity(value: Any) -> dict[str, Any]:
    """Atividade (codigo/teste/documentacao/configuracao/sem_escrita) por cliente e agente; coletores antigos => vazio."""
    default: dict[str, Any] = {"por_cliente": [], "por_agente": []}
    if not isinstance(value, dict):
        return default
    for key in default:
        rows = value.get(key, [])
        if not isinstance(rows, list) or len(rows) > MAX_ROWS:
            raise RoutineError("agregados_fora_do_limite")
        for row in rows:
            if not isinstance(row, dict) or row.get("cliente") not in CLIENTS:
                raise RoutineError("agregado_invalido")
            entry = {"cliente": row["cliente"], "resumo": safe_resumo(row.get("resumo")),
                     "atividades": safe_activity_rows(row.get("atividades", []))}
            if key == "por_agente":
                entry["agente"] = safe_agent(row.get("agente"))
            default[key].append(entry)
    return default


def previous_week_activity(total14: dict[str, Any], last7: dict[str, Any]) -> list[dict[str, Any]]:
    """Semana anterior = janela de 14 dias menos janela de 7 dias (contagens aditivas; sem estimativa)."""
    recent = {(r["cliente"], a["categoria"]): a for r in last7["por_cliente"] for a in r["atividades"]}
    out = []
    for row in total14["por_cliente"]:
        cats = []
        for a in row["atividades"]:
            now = recent.get((row["cliente"], a["categoria"]), {"respostas": 0, "tokens": {}, "arquivos_escritos": None})
            n = a["respostas"] - now["respostas"]
            if n <= 0:
                continue
            diff = lambda key: None if a["tokens"].get(key) is None else max(a["tokens"][key] - (now["tokens"].get(key) or 0), 0)
            files = None if a["arquivos_escritos"] is None else max(a["arquivos_escritos"] - (now.get("arquivos_escritos") or 0), 0)
            cats.append({"categoria": a["categoria"], "respostas": n, "saida": diff("saida"), "entrada": diff("entrada"), "arquivos_escritos": files})
        r14 = row["resumo"]
        r7 = next((r["resumo"] for r in last7["por_cliente"] if r["cliente"] == row["cliente"]), safe_resumo(None))
        sub = lambda key: None if r14[key] is None else max(r14[key] - (r7[key] or 0), 0)
        resumo = {"respostas": sub("respostas"), "respostas_sem_escrita": sub("respostas_sem_escrita"),
                  "arquivos_escritos": sub("arquivos_escritos"), "arquivos_via_shell": sub("arquivos_via_shell"),
                  "respostas_com_entrada": sub("respostas_com_entrada"), "tokens_entrada": sub("tokens_entrada")}
        resumo.update(economy_metrics(resumo["respostas_sem_escrita"], resumo["arquivos_escritos"], resumo["tokens_entrada"], resumo["respostas_com_entrada"]))
        out.append({"cliente": row["cliente"], "resumo": resumo, "atividades": cats})
    return out


def safe_tokens(value: Any) -> dict[str, int | None]:
    if not isinstance(value, dict):
        raise RoutineError("metricas_de_tokens_invalidas")
    result: dict[str, int | None] = {}
    aliases = {
        "entrada": "entrada", "cache_lida": "cache_lida", "cache_escrita": "cache_escrita",
        "saida": "saida", "raciocinio": "raciocinio",
    }
    for source, dest in aliases.items():
        result[dest] = safe_int(value.get(source), nullable=True)
    return result


def safe_quality(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {"amostras": 0, "resultados": {"aceito": 0, "retrabalho": 0, "bloqueado": 0, "amostras": 0, "ausentes": 0},
                "taxa_aceite": None, "testes": {"amostras": 0, "ausentes": 0, "passaram": None, "falharam": None, "taxa_passagem": None},
                "revisao": {"amostras": 0, "informadas": 0, "ausentes": 0, "aprovada": 0, "reprovada": 0, "nao_informada": 0}}
    results = value.get("resultados") if isinstance(value.get("resultados"), dict) else {}
    tests = value.get("testes") if isinstance(value.get("testes"), dict) else {}
    review = value.get("revisao") if isinstance(value.get("revisao"), dict) else {}
    return {
        "amostras": safe_int(value.get("amostras", 0)),
        "resultados": {key: safe_int(results.get(key, 0)) for key in ("aceito", "retrabalho", "bloqueado")}
                      | {"amostras": safe_int(results.get("amostras", value.get("amostras", 0))),
                         "ausentes": safe_int(results.get("ausentes", 0))},
        "taxa_aceite": safe_rate(value.get("taxa_aceite")),
        "testes": {"amostras": safe_int(tests.get("amostras", 0)),
                   "ausentes": safe_int(tests.get("ausentes", 0)),
                   "passaram": safe_int(tests.get("passaram"), nullable=True),
                   "falharam": safe_int(tests.get("falharam"), nullable=True),
                   "taxa_passagem": safe_rate(tests.get("taxa_passagem"))},
        "revisao": {"amostras": safe_int(review.get("amostras", 0)),
                    "informadas": safe_int(review.get("informadas", 0)),
                    "ausentes": safe_int(review.get("ausentes", 0)),
                    "aprovada": safe_int(review.get("aprovada", 0)),
                    "reprovada": safe_int(review.get("reprovada", 0)),
                    "nao_informada": safe_int(review.get("nao-informada", review.get("nao_informada", 0)))},
    }


def safe_optional_number(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0 or value > 1e9:
        raise RoutineError("metrica_invalida")
    return round(float(value), 3)


def delivery_method(value: Any) -> str:
    allowed = {"task_id_nativo", "janela_explicita_proxy", "sem_tokens_no_intervalo", "sem_registros_explicitos"}
    if not isinstance(value, str):
        return "desconhecido"
    parts = value.split("+")
    return "+".join(sorted(set(parts))) if parts and all(part in allowed for part in parts) else "desconhecido"


def safe_flow(value: Any) -> dict[str, Any]:
    default = {"amostras_fases": 0, "por_fase": [], "amostras_rodadas_revisao": 0,
               "rodadas_revisao": {"soma": None, "media": None}, "amostras_retrabalhos": 0,
               "retrabalhos": {"soma": None, "media": None},
               "tokens_por_entrega": {"amostras": 0, "respostas_associadas": 0,
                                      "tokens": {key: None for key in FIELDS},
                                      "metodo": "sem_registros_explicitos", "tokens_aditivos": False}}
    if not isinstance(value, dict):
        return default
    phases = value.get("por_fase", [])
    if not isinstance(phases, list) or len(phases) > 20:
        raise RoutineError("metricas_fluxo_invalidas")
    phases_result = []
    allowed_phases = {"refinamento", "planejamento", "implementacao", "geracao_codigo", "validacao", "revisao", "qa", "entrega", "bloqueio", "desconhecida"}
    for phase in phases:
        if not isinstance(phase, dict):
            raise RoutineError("metricas_fluxo_invalidas")
        name = safe_label(phase.get("fase"))
        if name not in allowed_phases:
            name = "desconhecida"
        duration = phase.get("duracao_segundos") if isinstance(phase.get("duracao_segundos"), dict) else {}
        phases_result.append({"fase": name, "amostras": safe_int(phase.get("amostras", 0)),
                              "duracao_segundos": {key: safe_optional_number(duration.get(key))
                                                   for key in ("soma", "media", "mediana")}})
    rounds = value.get("rodadas_revisao") if isinstance(value.get("rodadas_revisao"), dict) else {}
    reworks = value.get("retrabalhos") if isinstance(value.get("retrabalhos"), dict) else {}
    delivery = value.get("tokens_por_entrega") if isinstance(value.get("tokens_por_entrega"), dict) else {}
    return {"amostras_fases": safe_int(value.get("amostras_fases", 0)), "por_fase": phases_result,
            "amostras_rodadas_revisao": safe_int(value.get("amostras_rodadas_revisao", 0)),
            "rodadas_revisao": {key: safe_optional_number(rounds.get(key)) for key in ("soma", "media")},
            "amostras_retrabalhos": safe_int(value.get("amostras_retrabalhos", 0)),
            "retrabalhos": {key: safe_optional_number(reworks.get(key)) for key in ("soma", "media")},
            "tokens_por_entrega": {"amostras": safe_int(delivery.get("amostras", 0)),
                                   "respostas_associadas": safe_int(delivery.get("respostas_associadas", 0)),
                                   "tokens": safe_tokens(delivery.get("tokens", {key: None for key in FIELDS})),
                                   "metodo": delivery_method(delivery.get("metodo")), "tokens_aditivos": False}}


def validate_collector(data: Any, period_days: int) -> dict[str, Any]:
    if not isinstance(data, dict) or type(data.get("schema_version")) is not int or data.get("schema_version") != 1 or type(data.get("period_days")) is not int or data.get("period_days") != period_days:
        raise RoutineError("contrato_coletor_invalido")
    collection = data.get("coleta")
    if not isinstance(collection, dict) or not isinstance(collection.get("banco_disponivel"), bool):
        raise RoutineError("contrato_coletor_invalido")
    clients = collection.get("clientes") if isinstance(collection.get("clientes"), dict) else {}
    collection_summary: dict[str, Any] = {"banco_disponivel": collection["banco_disponivel"], "clientes": {}}
    for client in CLIENTS:
        stats = clients.get(client) if isinstance(clients.get(client), dict) else {}
        collection_summary["clientes"][client] = {
            "eventos": safe_int(stats.get("eventos"), nullable=True),
            "linhas_invalidas": safe_int(stats.get("linhas_invalidas"), nullable=True),
        }
    config_rows = data.get("por_config", [])
    if not isinstance(config_rows, list) or len(config_rows) > MAX_ROWS:
        raise RoutineError("agregados_fora_do_limite")
    configs = []
    for row in config_rows:
        if not isinstance(row, dict) or row.get("cliente") not in CLIENTS:
            raise RoutineError("agregado_invalido")
        effort = safe_label(row.get("esforco"))
        if effort not in EFFORTS:
            effort = "desconhecido"
        configs.append({"cliente": row["cliente"], "modelo": safe_model(row.get("modelo")),
                        "esforco": effort, "papel": safe_agent(row.get("papel")),
                        "respostas": safe_int(row.get("respostas", 0)), "tokens": safe_tokens(row.get("tokens"))})
    agent_rows = data.get("por_agente", [])
    if not isinstance(agent_rows, list) or len(agent_rows) > MAX_ROWS:
        raise RoutineError("agregados_fora_do_limite")
    agents = []
    for row in agent_rows:
        if not isinstance(row, dict) or row.get("cliente") not in CLIENTS:
            raise RoutineError("agregado_invalido")
        aq = row.get("qualidade") if isinstance(row.get("qualidade"), dict) else {}
        agents.append({"cliente": row["cliente"], "agente": safe_agent(row.get("agente")),
                       "respostas": safe_int(row.get("respostas", 0)), "tokens": safe_tokens(row.get("tokens")),
                       "qualidade": safe_quality({"amostras": aq.get("amostras", 0),
                                                   "resultados": {"aceito": aq.get("aceitos", 0)}})})
    task_rows = data.get("por_tarefa", [])
    if not isinstance(task_rows, list) or len(task_rows) > MAX_ROWS:
        raise RoutineError("agregados_fora_do_limite")
    tasks = []
    for row in task_rows:
        if not isinstance(row, dict) or row.get("cliente") not in CLIENTS or row.get("categoria") not in {"identificada", "desconhecida"}:
            raise RoutineError("agregado_invalido")
        q = row.get("qualidade") if isinstance(row.get("qualidade"), dict) else {}
        tasks.append({"cliente": row["cliente"], "categoria": row["categoria"],
                      "tarefas": safe_int(row.get("tarefas", 0)),
                      "respostas": safe_int(row.get("respostas", 0)), "tokens": safe_tokens(row.get("tokens")),
                      "qualidade": {"amostras": safe_int(q.get("amostras", 0)), "aceitos": safe_int(q.get("aceito", 0)),
                                    "retrabalho": safe_int(q.get("retrabalho", 0)), "bloqueado": safe_int(q.get("bloqueado", 0))}})
    skill_rows = data.get("por_skill", [])
    if not isinstance(skill_rows, list) or len(skill_rows) > MAX_ROWS:
        raise RoutineError("agregados_fora_do_limite")
    skills = []
    for row in skill_rows:
        if not isinstance(row, dict) or row.get("cliente") not in CLIENTS:
            raise RoutineError("agregado_invalido")
        confidence_values = row.get("confianca") if isinstance(row.get("confianca"), list) else [row.get("confianca")]
        provenance_values = row.get("proveniencia") if isinstance(row.get("proveniencia"), list) else [row.get("proveniencia")]
        confidence = {safe_label(item) for item in confidence_values}
        provenance = {safe_label(item) for item in provenance_values}
        provenance_map = {"claude_tool_use_skill": "invocacao_skill", "codex_skill_md_path": "caminho_skill_md"}
        skill = {"cliente": row["cliente"], "skill": safe_skill(row.get("skill")),
                       "invocacoes": safe_int(row.get("invocacoes", 0)),
                       "sessoes_associadas": safe_int(row.get("sessoes_associadas", 0)),
                       "tokens_sessoes_associadas": safe_tokens(row.get("tokens_sessoes_associadas")),
                       "tokens_aditivos": False,
                       "proveniencia": ",".join(sorted({provenance_map.get(item, item) for item in provenance
                                                               if item in provenance_map or item in {"metadata", "explicit", "invocation", "session", "desconhecido", "n/d"}})) or "desconhecido",
                       "confianca": ",".join(sorted(confidence & {"alta", "media", "baixa", "heuristica", "desconhecido", "n/d"})) or "desconhecido"}
        if "qualidade_sessoes_associadas" in row:
            skill["qualidade_sessoes_associadas"] = safe_skill_quality(row["qualidade_sessoes_associadas"], skill["sessoes_associadas"])
        skills.append(skill)
    limits = data.get("limites", [])
    if not isinstance(limits, list) or any(not isinstance(item, str) for item in limits):
        raise RoutineError("contrato_coletor_invalido")
    # Mensagens textuais do coletor não são encaminhadas ao modelo; limites são codes only.
    def limit_code(text: str) -> str:
        value = text.lower()
        if "banco local ausente" in value: return "banco_ausente"
        if "task_id" in value or "task id" in value: return "tarefas_nao_identificadas"
        if "tokens por tarefa" in value or "tokens por skill" in value: return "tokens_associados_contextualmente"
        if "assertividade" in value or "aceite" in value: return "qualidade_apenas_explicita"
        if "duração" in value or "duracao" in value: return "duracao_exige_inicio_fim"
        if "skills codex" in value: return "skills_codex_detectadas_heuristicamente"
        if "primeira coleta" in value: return "historico_pode_estar_incompleto"
        return "metadados_parciais"
    safe_limits = sorted({limit_code(item) for item in limits})
    result = {"period_days": period_days, "coleta": collection_summary, "por_config": configs,
              "por_agente": agents, "por_atividade": safe_activity(data.get("por_atividade")), "por_tarefa": tasks, "por_skill": skills,
              "qualidade": safe_quality(data.get("qualidade")), "fluxo": safe_flow(data.get("fluxo")),
              "limites": safe_limits}
    if len(json.dumps(result, ensure_ascii=False).encode("utf-8")) > MAX_INPUT_BYTES:
        raise RoutineError("agregados_fora_do_limite")
    return result


def get_week() -> tuple[str, str, str]:
    now = datetime.now(ZoneInfo("America/Sao_Paulo"))
    iso = now.isocalendar()
    week = f"{iso.year}-W{iso.week:02d}"
    return now.strftime("%Y-%m-%d"), week, f"automation/spock-tokens-{week}"


def validate_flow(data: Any) -> dict[str, Any]:
    """Allowlist da saída do analisar-fluxo: só contagens, taxas e rótulos seguros."""
    if not isinstance(data, dict) or data.get("versao_esquema") != 1:
        raise RoutineError("fluxo_invalido")
    tarefas = data.get("tarefas")
    etapas_raw = data.get("etapas")
    diagnostico = data.get("diagnostico")
    if not isinstance(tarefas, dict) or not isinstance(etapas_raw, list) or not isinstance(diagnostico, dict):
        raise RoutineError("fluxo_invalido")
    sinais_raw = diagnostico.get("sinais")
    insuficiente = diagnostico.get("amostra_insuficiente")
    if not isinstance(sinais_raw, list) or not isinstance(insuficiente, list):
        raise RoutineError("fluxo_invalido")
    etapas = []
    for row in etapas_raw[:MAX_ETAPAS_FLUXO]:
        if not isinstance(row, dict):
            raise RoutineError("fluxo_invalido")
        primeira = row["aprovacao_primeira"]
        etapas.append({"fluxo": safe_flow_label(row["fluxo"]), "etapa": safe_flow_label(row["etapa"]),
                       "tarefas": safe_int(row["tarefas"]), "aprovacao_primeira": safe_rate(primeira["taxa"]),
                       "amostras": safe_int(primeira["amostras"]),
                       "reprovacoes": safe_int(row["retrabalho"]["reprovacoes"]),
                       "escaladas": safe_int(row["escaladas"]),
                       "mediana_segundos": safe_optional_number(row["duracao_segundos"]["mediana"])})
    sinais = []
    for sinal in sinais_raw[:MAX_SINAIS_FLUXO]:
        if not isinstance(sinal, dict) or sinal.get("tipo") not in SINAIS_FLUXO or not isinstance(sinal.get("alvo"), str):
            raise RoutineError("fluxo_invalido")
        partes = sinal["alvo"].split("/")[:3]
        sinais.append({"tipo": sinal["tipo"], "alvo": ".".join(safe_flow_label(p) for p in partes),
                       "valor": safe_optional_number(sinal["valor"]), "amostras": safe_int(sinal["amostras"]),
                       "limiar": safe_rate(sinal["limiar"])})
    return {"disponivel": True, "metodo": "analisar-fluxo; associação, não causa; limiares aceitos em 12/12/2026",
            "amostra_minima": safe_int(diagnostico["amostra_minima"]),
            "tarefas": {k: safe_int(tarefas[k]) for k in ("total", "concluidas", "em_aberto")},
            "etapas": etapas, "sinais": sinais,
            "amostra_insuficiente": len(insuficiente)}


def collect_flow(monitor_raw: str, traces_repos: list[Path]) -> dict[str, Any]:
    """Roda o analisador instalado sobre o relatório de 7 dias e os traces; falha vira indisponível."""
    with tempfile.TemporaryDirectory(prefix="spock-fluxo-") as tmp:
        monitor = Path(tmp) / "monitor.json"
        monitor.write_text(monitor_raw, encoding="utf-8")
        os.chmod(monitor, 0o600)
        argv = [sys.executable, "-I", str(ANALISADOR), "--monitor", str(monitor)]
        for raiz in traces_repos:
            argv += ["--traces-repo", str(raiz)]
        try:
            result = call(argv, timeout=60)
        except (subprocess.TimeoutExpired, OSError):
            return {"disponivel": False}
    if result.returncode != 0 or len(result.stdout.encode("utf-8")) > MAX_INPUT_BYTES:
        return {"disponivel": False}
    try:
        return validate_flow(json.loads(result.stdout))
    except (RoutineError, KeyError, TypeError, ValueError, AttributeError, IndexError):
        return {"disponivel": False}


def collect(repo: Path, traces_repos: list[Path] | None = None) -> dict[str, Any]:
    windows = {}
    monitor_raw7 = ""
    for days in (1, 7, 14):
        result = call([sys.executable, str(MONITOR), "--json", "--somente-relatorio", "--dias", str(days)], timeout=45)
        if result.returncode != 0:
            raise RoutineError("coleta_falhou")
        if len(result.stdout.encode("utf-8")) > MAX_INPUT_BYTES:
            raise RoutineError("resposta_coletor_fora_do_limite")
        try:
            data = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise RoutineError("json_coletor_invalido") from exc
        windows[f"ultimas_{days}_dias"] = validate_collector(data, days)
        if days == 7:
            monitor_raw7 = result.stdout
    # A janela de 14 dias só serve para derivar a semana anterior; não é enviada como janela própria.
    total14 = windows.pop("ultimas_14_dias")
    windows["ultimas_7_dias"]["metas_economia"] = {"turnos_sem_escrita_por_arquivo_escrito_max": META_TURNOS_SEM_ESCRITA_POR_ARQUIVO,
                                                   "contexto_medio_por_resposta_max": META_CONTEXTO_MEDIO_POR_RESPOSTA,
                                                   "natureza": "acompanhamento, nao gate"}
    windows["ultimas_7_dias"]["atividade_semana_anterior"] = previous_week_activity(total14["por_atividade"], windows["ultimas_7_dias"]["por_atividade"])
    windows["ultimas_7_dias"]["analise_fluxo"] = collect_flow(monitor_raw7, list(traces_repos or []))
    windows["github_ultimos_7_dias"] = collect_github()
    return windows


def parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None


def collect_github() -> dict[str, Any]:
    since = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    output: dict[str, Any] = {}
    for label, slug in GITHUB_REPOS.items():
        pr_call = call(["gh", "api", "--jq", "[.[] | {created_at,merged_at}]",
                        f"repos/{slug}/pulls?state=all&sort=updated&direction=desc&per_page=100"], timeout=45)
        from urllib.parse import quote
        encoded_since = quote(since, safe="")
        ci_call = call(["gh", "api", "--jq", ".workflow_runs | map({created_at,run_started_at,updated_at,status,conclusion})",
                        f"repos/{slug}/actions/runs?created=%3E%3D{encoded_since}&per_page=100"], timeout=45)
        if pr_call.returncode != 0 or ci_call.returncode != 0:
            output[label] = {"disponivel": False, "prs_criados": None, "prs_integrados": None,
                             "mediana_criacao_integracao_horas": None, "amostras_pr_integrados": None,
                             "ci_amostras": None, "ci_sucesso": None, "ci_falha": None, "ci_andamento": None,
                             "ci_outros": None, "ci_mediana_duracao_segundos": None, "ci_amostras_duracao": None,
                             "prs_limitados_a_100": False, "ci_limitados_a_100": False}
            continue
        try:
            pulls = json.loads(pr_call.stdout)
            runs = json.loads(ci_call.stdout)
            if not isinstance(pulls, list) or not isinstance(runs, list):
                raise ValueError
        except (json.JSONDecodeError, ValueError):
            output[label] = {"disponivel": False, "prs_criados": None, "prs_integrados": None,
                             "mediana_criacao_integracao_horas": None, "amostras_pr_integrados": None,
                             "ci_amostras": None, "ci_sucesso": None, "ci_falha": None, "ci_andamento": None,
                             "ci_outros": None, "ci_mediana_duracao_segundos": None, "ci_amostras_duracao": None,
                             "prs_limitados_a_100": False, "ci_limitados_a_100": False}
            continue
        since_dt = parse_time(since)
        pulls_recent = [row for row in pulls if isinstance(row, dict) and parse_time(row.get("created_at")) and parse_time(row.get("created_at")) >= since_dt]
        merged_recent = [row for row in pulls if isinstance(row, dict) and parse_time(row.get("merged_at")) and parse_time(row.get("merged_at")) >= since_dt]
        merged_durations = []
        for row in merged_recent:
            created, merged = parse_time(row.get("created_at")), parse_time(row.get("merged_at"))
            if created and merged and merged >= created:
                merged_durations.append((merged - created).total_seconds() / 3600)
        run_times = [(parse_time(row.get("run_started_at")), parse_time(row.get("updated_at")))
                     for row in runs if isinstance(row, dict) and row.get("conclusion")]
        durations = [(end - start).total_seconds() for start, end in run_times
                     if isinstance(start, datetime) and isinstance(end, datetime) and end >= start]
        conclusions = [row.get("conclusion") for row in runs if isinstance(row, dict)]
        output[label] = {"disponivel": True, "prs_criados": len(pulls_recent),
                         "prs_integrados": len(merged_recent),
                         "mediana_criacao_integracao_horas": safe_optional_number(median(merged_durations)) if merged_durations else None,
                         "amostras_pr_integrados": len(merged_durations), "ci_amostras": len(runs),
                         "ci_sucesso": sum(x == "success" for x in conclusions),
                         "ci_falha": sum(x in {"failure", "timed_out", "action_required"} for x in conclusions),
                         "ci_andamento": sum(row.get("status") in {"queued", "in_progress", "requested", "waiting"} for row in runs if isinstance(row, dict)),
                         "ci_outros": sum(x not in {"success", "failure", "timed_out", "action_required", None} for x in conclusions),
                         "ci_mediana_duracao_segundos": safe_optional_number(median(durations)) if durations else None,
                         "ci_amostras_duracao": len(durations), "prs_limitados_a_100": len(pulls) == 100,
                         "ci_limitados_a_100": len(runs) == 100}
    return output


def metric_has_data(windows: dict[str, Any], github: dict[str, Any] | None = None) -> bool:
    for period in windows.values():
        if not period["coleta"]["banco_disponivel"]:
            continue
        if any(row["respostas"] > 0 for key in ("por_config", "por_agente", "por_tarefa") for row in period[key]):
            return True
        if any(row["invocacoes"] > 0 for row in period["por_skill"]):
            return True
        if period["fluxo"]["amostras_fases"] > 0 or period["qualidade"]["amostras"] > 0:
            return True
    if github and any(row.get("disponivel") and (row.get("prs_criados", 0) or row.get("ci_amostras", 0)) for row in github.values()):
        return True
    return False


def validate_findings(raw: str) -> list[dict[str, str]]:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RoutineError("resposta_modelo_invalida") from exc
    if not isinstance(data, dict) or set(data) != {"findings"}:
        raise RoutineError("resposta_modelo_invalida")
    findings = data["findings"]
    if not isinstance(findings, list) or len(findings) > MAX_FINDINGS:
        raise RoutineError("resposta_modelo_invalida")
    required = {"title", "evidence", "baseline", "method", "limitations", "proposal", "target_metric", "risk", "proof"}
    cleaned = []
    for item in findings:
        if not isinstance(item, dict) or set(item) != required:
            raise RoutineError("resposta_modelo_invalida")
        valid: dict[str, str] = {}
        for key, max_len in (("title", 120), ("evidence", 800), ("baseline", 500), ("method", 500),
                             ("limitations", 500), ("proposal", 800), ("target_metric", 240), ("risk", 400), ("proof", 400)):
            value = item.get(key)
            if not isinstance(value, str) or not value.strip() or len(value) > max_len or "\n" in value or "\r" in value:
                raise RoutineError("resposta_modelo_invalida")
            # Notação de indisponibilidade e nome da esteira não são caminhos.
            path_candidate = re.sub(r"(?i)\b(?:n/d|ci/cd)\b", "notacao", value)
            if URL_OR_PATH.search(value) or re.search(r"\b[\w.-]+/[\w.-]+", path_candidate) or UUID.search(value) or SECRET.search(value) or any(mark in value for mark in ("`", "<", ">", "|", "[", "]")):
                raise RoutineError("resposta_modelo_invalida")
            valid[key] = value.strip()
        cleaned.append(valid)
    return cleaned


def run_analysis(windows: dict[str, Any]) -> list[dict[str, str]]:
    prompt = PROMPT.read_text(encoding="utf-8")
    input_blob = json.dumps(windows, ensure_ascii=False, separators=(",", ":"))
    if len(input_blob.encode("utf-8")) > MAX_INPUT_BYTES:
        raise RoutineError("entrada_fora_do_limite")
    with tempfile.TemporaryDirectory(prefix="spock-tokens-") as tmp:
        work = Path(tmp)
        schema = work / "schema.json"
        output = work / "answer.json"
        schema.write_bytes(FINDINGS_SCHEMA.read_bytes())
        result = call(["codex", "exec", "--ephemeral", "--sandbox", "read-only", "--skip-git-repo-check", "--cd", str(work),
                       "--model", "gpt-6-luna", "-c", "model_reasoning_effort=medium",
                       "--output-schema", str(schema), "--output-last-message", str(output), "-"],
                      timeout=EXEC_TIMEOUT_SECONDS, cwd=work, input_text=prompt + "\n\nDados agregados:\n" + input_blob)
        if result.returncode != 0 or not output.is_file():
            raise RoutineError("analise_falhou")
        raw = output.read_text(encoding="utf-8")
        return validate_findings(raw)


def fmt(value: Any) -> str:
    return "n/d" if value is None else str(value)


def report_markdown(date: str, week: str, windows: dict[str, Any], findings: list[dict[str, str]]) -> str:
    lines = [f"# Análise semanal Spock de tokens — {date}", "", f"Semana ISO: {week}.",
             "", "## Método e limites", "", "Foram consultadas apenas métricas agregadas já coletadas pelo monitor local, em janelas móveis de 24 horas e 7 dias. Nenhum prompt, saída, comando, caminho, UUID ou identificador de conversa foi enviado à análise. A janela de 24 horas não representa necessariamente um dia civil.",
             "", "A amostra pode ser incompleta. `n/d` e denominadores são mantidos como observados; dados ausentes não demonstram ausência de uso. Tokens associados a skills compartilham sessões e não são aditivos nem custo atribuído. Indicadores de aceitação, testes e revisão dependem de registros explícitos e não medem assertividade geral."]
    for period_name in ("ultimas_1_dias", "ultimas_7_dias"):
        if period_name not in windows:
            continue
        data = windows[period_name]
        lines += ["", f"## Métricas — {period_name.replace('_', ' ')}", "", "### Configuração por cliente, modelo, esforço e papel", "",
                  "| Cliente | Modelo | Esforço | Papel | Respostas | Entrada | Cache lida | Cache escrita | Saída | Raciocínio |",
                  "|---|---|---|---|---:|---:|---:|---:|---:|---:|"]
        for row in data["por_config"]:
            t = row["tokens"]
            lines.append(f"| {row['cliente']} | {row['modelo']} | {row['esforco']} | {row['papel']} | {row['respostas']} | {fmt(t['entrada'])} | {fmt(t['cache_lida'])} | {fmt(t['cache_escrita'])} | {fmt(t['saida'])} | {fmt(t['raciocinio'])} |")
        flow = data["fluxo"]
        lines += ["", "### Fluxo de trabalho", "", "| Fase | Amostras | Duração somada (s) | Média (s) | Mediana (s) |",
                  "|---|---:|---:|---:|---:|"]
        if flow["por_fase"]:
            for phase in flow["por_fase"]:
                d = phase["duracao_segundos"]
                lines.append(f"| {phase['fase']} | {phase['amostras']} | {fmt(d['soma'])} | {fmt(d['media'])} | {fmt(d['mediana'])} |")
        else:
            lines.append("| n/d | 0 | n/d | n/d | n/d |")
        delivery = flow["tokens_por_entrega"]
        lines += ["", f"Revisões: {flow['amostras_rodadas_revisao']} amostras, soma {fmt(flow['rodadas_revisao']['soma'])}, média {fmt(flow['rodadas_revisao']['media'])}; retrabalhos: {flow['amostras_retrabalhos']} amostras, soma {fmt(flow['retrabalhos']['soma'])}, média {fmt(flow['retrabalhos']['media'])}.",
                  f"Tokens por entrega: {delivery['amostras']} amostras, {delivery['respostas_associadas']} respostas associadas, método {delivery['metodo']}; aditivo={str(delivery['tokens_aditivos']).lower()}, entrada {fmt(delivery['tokens']['entrada'])}, saída {fmt(delivery['tokens']['saida'])}.",
                  "Duração, retrabalho e tokens por entrega exigem eventos explícitos de início/fim; ausência de amostras fica como n/d.",
                  "", "### Agentes", "", "| Cliente | Agente | Respostas | Entrada | Cache lida | Saída | Amostras de qualidade | Aceitos |",
                  "|---|---|---:|---:|---:|---:|---:|---:|"]
        for row in data["por_agente"]:
            t, q = row["tokens"], row["qualidade"]
            lines.append(f"| {row['cliente']} | {row['agente']} | {row['respostas']} | {fmt(t['entrada'])} | {fmt(t['cache_lida'])} | {fmt(t['saida'])} | {q['amostras']} | {q['resultados']['aceito']} |")
        lines += ["", "### Atividade: geração de código, documentação, testes, configuração e sem escrita", "",
                  "Cada resposta cai em uma única categoria (dominante por arquivos escritos; empate = mista), então a soma por categoria não duplica. Tokens de entrada e cache são contexto e não são atribuíveis causalmente; saída é o indicador mais próximo de geração. Escrita via shell é detectada só em sed/perl -i, redirecionamento, tee, cp e mv; python com heredoc, git apply, bash -c e destinos com variável contam como sem_escrita; n/d indica dado anterior à coleta de atividade. Sem custo financeiro.", "",
                  "| Cliente | Categoria | Respostas | Saída | % saída | Entrada | % entrada | Arquivos | Saída por arquivo |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
        activity = data.get("por_atividade", {"por_cliente": []})
        for client_row in activity["por_cliente"]:
            for a in client_row["atividades"]:
                t = a["tokens"]
                lines.append(f"| {client_row['cliente']} | {a['categoria']} | {a['respostas']} | {fmt(t['saida'])} | {fmt(a['participacao_saida_pct'])} | {fmt(t['entrada'])} | {fmt(a['participacao_entrada_pct'])} | {fmt(a['arquivos_escritos'])} | {fmt(a['saida_por_arquivo'])} |")
                rotulos = {"analise": "↳ análise (com leitura)", "conversa": "↳ conversa (sem leitura/escrita reconhecida)", "n/d": "↳ n/d (antes da coleta)"}
                for nome, parte in (a.get("subcategorias") or {}).items():
                    lines.append(f"| {client_row['cliente']} | {rotulos[nome]} | {parte['respostas']} | {fmt(parte['tokens']['saida'])} | n/d | {fmt(parte['tokens']['entrada'])} | n/d | n/d | n/d |")
        if not any(r["atividades"] for r in activity["por_cliente"]):
            lines.append("| n/d | n/d | 0 | n/d | n/d | n/d | n/d | n/d | n/d |")
        if "metas_economia" in data:
            goals = [("turnos_sem_escrita_por_arquivo_escrito", META_TURNOS_SEM_ESCRITA_POR_ARQUIVO), ("contexto_medio_por_resposta", META_CONTEXTO_MEDIO_POR_RESPOSTA)]
            prev = {r["cliente"]: r["resumo"] for r in data.get("atividade_semana_anterior", [])}

            def status(value: Any, goal: int) -> str:
                return "n/d" if value is None else ("acima da meta" if value > goal else "dentro da meta")

            def trend(now: Any, before: Any) -> str:
                return "n/d" if now is None or before is None else ("subiu" if now > before else "caiu" if now < before else "estável")
            lines += ["", "Metas de economia de contexto (acompanhamento, não gate). Turnos sem escrita por arquivo = respostas sem escrita / arquivos escritos; contexto médio = entrada (inclui cache) por resposta com entrada. Boas práticas em rules.md#economia-de-contexto.", "",
                      "| Cliente | Métrica | Atual | Denominador | Semana anterior | Tendência | Meta (máx.) | Situação |", "|---|---|---:|---|---:|---|---:|---|"]
            for client_row in activity["por_cliente"]:
                sm, before = client_row["resumo"], prev.get(client_row["cliente"], {})
                dens = {"turnos_sem_escrita_por_arquivo_escrito": f"{fmt(sm['respostas_sem_escrita'])} sem escrita / {fmt(sm['arquivos_escritos'])} arquivos ({fmt(sm['arquivos_via_shell'])} via shell)",
                        "contexto_medio_por_resposta": f"{fmt(sm['respostas_com_entrada'])} respostas; p90 {fmt(sm['percentil_90_contexto'])}"}
                for key, goal in goals:
                    lines.append(f"| {client_row['cliente']} | {key} | {fmt(sm[key])} | {dens[key]} | {fmt(before.get(key))} | {trend(sm[key], before.get(key))} | {goal} | {status(sm[key], goal)} |")
        if "atividade_semana_anterior" in data:
            lines += ["", "Semana anterior (janela de 14 dias menos 7 dias): categoria, respostas e saída por cliente; n/d quando não houver dados.", "",
                      "| Cliente | Categoria | Respostas | Saída | Entrada | Arquivos |", "|---|---|---:|---:|---:|---:|"]
            previous = [(r["cliente"], a) for r in data["atividade_semana_anterior"] for a in r["atividades"]]
            for client, a in previous:
                lines.append(f"| {client} | {a['categoria']} | {a['respostas']} | {fmt(a['saida'])} | {fmt(a['entrada'])} | {fmt(a['arquivos_escritos'])} |")
            if not previous:
                lines.append("| n/d | n/d | 0 | n/d | n/d | n/d |")
        lines += ["", "### Tarefas e qualidade explicitamente registrada", "", "| Cliente | Categoria | Tarefas | Respostas | Entrada | Saída | Amostras | Aceitos | Retrabalho | Bloqueados |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for row in data["por_tarefa"]:
            q = row["qualidade"]
            t = row["tokens"]
            lines.append(f"| {row['cliente']} | {row['categoria']} | {row['tarefas']} | {row['respostas']} | {fmt(t['entrada'])} | {fmt(t['saida'])} | {q['amostras']} | {q['aceitos']} | {q['retrabalho']} | {q['bloqueado']} |")
        lines += ["", "### Skills associadas a sessões", "", "Tokens são associados às sessões em que houve invocação; resultados associados às sessões também podem se sobrepor entre skills. Ambos são contextuais e não aditivos.", "",
                  "| Cliente | Skill | Invocações | Sessões | Amostras | Aceitos | Retrabalho | Bloqueados | Sessões com resultado | Sessões sem resultado | Entrada associada | Saída associada | Proveniência | Confiança |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|"]
        for row in data["por_skill"]:
            t = row["tokens_sessoes_associadas"]
            q = row.get("qualidade_sessoes_associadas")
            qcells = ("n/d",) * 6 if q is None else tuple("n/d" if q[key] is None else str(q[key]) for key in
                     ("amostras", "aceito", "retrabalho", "bloqueado", "sessoes_com_resultado", "sessoes_sem_resultado"))
            lines.append(f"| {row['cliente']} | {row['skill']} | {row['invocacoes']} | {row['sessoes_associadas']} | {' | '.join(qcells)} | {fmt(t['entrada'])} | {fmt(t['saida'])} | {row['proveniencia']} | {row['confianca']} |")
        q = data["qualidade"]
        lines += ["", f"Qualidade explicitamente registrada: {q['amostras']} amostras; aceitos {q['resultados']['aceito']}, retrabalho {q['resultados']['retrabalho']}, bloqueados {q['resultados']['bloqueado']}; taxa de aceite {fmt(q['taxa_aceite'])}. Testes: {q['testes']['amostras']} amostras, {q['testes']['ausentes']} sem registro, passaram {fmt(q['testes']['passaram'])}, falharam {fmt(q['testes']['falharam'])}, taxa {fmt(q['testes']['taxa_passagem'])}; revisão: {q['revisao']['amostras']} amostras, {q['revisao']['informadas']} informadas, {q['revisao']['ausentes']} ausentes, aprovada {q['revisao']['aprovada']}, reprovada {q['revisao']['reprovada']}, não informada {q['revisao']['nao_informada']}.",
                  f"Coleta: banco disponível={str(data['coleta']['banco_disponivel']).lower()}, Codex {data['coleta']['clientes']['codex']['eventos']} eventos/{data['coleta']['clientes']['codex']['linhas_invalidas']} linhas inválidas, Claude {data['coleta']['clientes']['claude']['eventos']} eventos/{data['coleta']['clientes']['claude']['linhas_invalidas']} linhas inválidas, Gemini {fmt(data['coleta']['clientes'].get('gemini', {}).get('eventos'))} eventos/{fmt(data['coleta']['clientes'].get('gemini', {}).get('linhas_invalidas'))} linhas inválidas."]
    flow = windows.get("ultimas_7_dias", {}).get("analise_fluxo")
    if flow is not None:
        lines += ["", "## Análise do fluxo (analisar-fluxo, 7 dias)", ""]
        if not flow.get("disponivel"):
            lines.append("Indisponível nesta execução (analisador ausente, falha ou saída fora do contrato).")
        else:
            t = flow["tarefas"]
            lines += [f"Tarefas com trace: {t['total']} ({t['concluidas']} concluídas, {t['em_aberto']} em aberto). Amostra mínima dos sinais: {flow['amostra_minima']}; {flow['amostra_insuficiente']} métrica(s) abaixo dela. Associação, não causa; limiares aceitos em 12/12/2026.", "",
                      "| Fluxo | Etapa | Tarefas | Aprovação de primeira | Amostras | Reprovações | Escaladas | Mediana (s) |",
                      "|---|---|---:|---:|---:|---:|---:|---:|"]
            for e in flow["etapas"]:
                lines.append(f"| {e['fluxo']} | {e['etapa']} | {e['tarefas']} | {fmt(e['aprovacao_primeira'])} | {e['amostras']} | {e['reprovacoes']} | {e['escaladas']} | {fmt(e['mediana_segundos'])} |")
            if not flow["etapas"]:
                lines.append("| n/d | n/d | 0 | n/d | 0 | 0 | 0 | n/d |")
            lines += [""] + ([f"- Sinal {s['tipo']} em {s['alvo']}: valor {fmt(s['valor'])}, {s['amostras']} amostra(s), limiar {fmt(s['limiar'])}." for s in flow["sinais"]] or ["- Nenhum sinal."])
    lines += ["", "## Achados e propostas", ""]
    for index, finding in enumerate(findings, start=1):
        lines += [f"### {index}. {finding['title']}", "", f"**Evidência:** {finding['evidence']}", "",
                  f"**Baseline:** {finding['baseline']}", "", f"**Método:** {finding['method']}", "",
                  f"**Limitações:** {finding['limitations']}", "", f"**Proposta:** {finding['proposal']}", "",
                  f"**Métrica a acompanhar:** {finding['target_metric']}", "", f"**Risco:** {finding['risk']}", "",
                  f"**Prova:** {finding['proof']}", ""]
    lines += ["## Registro da execução", "", f"- Coleta agregada validada em duas janelas ({len(windows)}).",
              "- Resposta do Spock validada pelo schema e pelos limites locais; texto gerado não foi executado.",
              "- Execução programada semanal, sem leitura de conteúdo de conversa.", ""]
    return "\n".join(lines)


def model_attempted(state: Path, week: str) -> bool:
    path = state / "modelo-semana.json"
    if not path.exists():
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise RoutineError("ledger_semanal_invalido")
    return data.get("week") == week and data.get("attempted") is True


def mark_model_attempted(state: Path, week: str) -> None:
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(state, 0o700)
    path = state / "modelo-semana.json"
    temp = state / "modelo-semana.json.tmp"
    content = {"week": week, "attempted": True, "started_at": datetime.now(timezone.utc).isoformat()}
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(content, stream, separators=(",", ":"))
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, path)
    os.chmod(path, 0o600)


def log_event(state: Path, event: str, **fields: Any) -> None:
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(state, 0o700)
    path = state / "execucoes.jsonl"
    record = {"timestamp": datetime.now(timezone.utc).isoformat(), "event": event, **fields}
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as stream:
        stream.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
    os.chmod(path, 0o600)


def state_root() -> Path:
    return Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "puck/tokens/semanal"


def repo_root(override: str | None) -> Path:
    if override:
        return Path(override).resolve()
    marker = Path.home() / ".agents/.puck-repo"
    try:
        path = Path(marker.read_text(encoding="utf-8").strip()).resolve()
    except OSError as exc:
        raise RoutineError("repositorio_nao_configurado") from exc
    if not path.is_dir():
        raise RoutineError("repositorio_nao_disponivel")
    return path


def existing_pr_or_branch(repo: Path, branch: str) -> str | None:
    remote = call(["git", "-C", str(repo), "ls-remote", "--heads", "origin", branch])
    if remote.returncode != 0:
        raise RoutineError("consulta_remota_falhou")
    if remote.stdout.strip():
        return "branch_remota_existente"
    local = call(["git", "-C", str(repo), "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"])
    if local.returncode == 0:
        return "branch_local_existente"
    prs = call(["gh", "pr", "list", "--repo", PUBLISH_REPO, "--state", "all", "--head", branch, "--json", "number,state"], cwd=repo)
    if prs.returncode != 0:
        raise RoutineError("consulta_pr_falhou")
    try:
        rows = json.loads(prs.stdout)
    except json.JSONDecodeError as exc:
        raise RoutineError("consulta_pr_invalida") from exc
    return "pr_da_semana_existente" if rows else None


def publish(repo: Path, date: str, week: str, branch: str, windows: dict[str, Any], findings: list[dict[str, str]]) -> str:
    already = existing_pr_or_branch(repo, branch)
    if already:
        return already
    fetch = call(["git", "-C", str(repo), "fetch", "--no-tags", "origin", "main"], timeout=120)
    if fetch.returncode != 0:
        raise RoutineError("fetch_falhou")
    already = existing_pr_or_branch(repo, branch)
    if already:
        return already
    workdir_obj = tempfile.TemporaryDirectory(prefix="spock-tokens-worktree-")
    workdir = Path(workdir_obj.name) / "repo"
    branch_created = False
    added_worktree = False
    try:
        add = call(["git", *NO_HOOKS, "-C", str(repo), "worktree", "add", "-b", branch, str(workdir), "origin/main"], timeout=120)
        if add.returncode != 0:
            raise RoutineError("worktree_falhou")
        branch_created = added_worktree = True
        rel = Path("docs/analises/tokens") / f"{date}.md"
        destination = workdir / rel
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(report_markdown(date, week, windows, findings), encoding="utf-8")
        stage = call(["git", "-C", str(workdir), "add", "--", str(rel)])
        if stage.returncode != 0:
            raise RoutineError("stage_falhou")
        commit = call(["git", *NO_HOOKS, "-C", str(workdir), "-c", "user.name=Spock", "-c", "user.email=spock@users.noreply.github.com",
                       "commit", "-m", f"docs: relatório semanal Spock de tokens {week}"])
        if commit.returncode != 0:
            raise RoutineError("commit_falhou")
        scanner_config = workdir.parent / "gitleaks-origin-main.toml"
        shown = call(["git", "-C", str(repo), "show", GITLEAKS_CONFIG_REF])
        if shown.returncode != 0 or not shown.stdout.strip():
            raise RoutineError("config_scanner_ausente")
        scanner_config.write_text(shown.stdout, encoding="utf-8")
        gitleaks = call(["gitleaks", "git", "--no-banner", "--redact", "--config", str(scanner_config),
                         "--log-opts=origin/main..HEAD", "."], cwd=workdir, timeout=120)
        if gitleaks.returncode != 0:
            raise RoutineError("scanner_reprovou")
        payload = json.dumps({"cwd": str(workdir), "tool_input": {"command": f"git -C {workdir} push origin HEAD:refs/heads/{branch}"}})
        guard = call([str(HOOK)], cwd=workdir, input_text=payload, timeout=180)
        if guard.returncode != 0:
            raise RoutineError("guarda_push_bloqueou")
        push = call(["git", *NO_HOOKS, "-C", str(workdir), "push", "origin", f"HEAD:refs/heads/{branch}"], timeout=180)
        if push.returncode != 0:
            raise RoutineError("push_falhou")
        if existing_pr_after_push(repo, branch):
            return "pr_ou_branch_apareceu_concorrente"
        body = workdir / "pr-body.md"
        body.write_text(f"Relatório semanal Spock com achados fundamentados e métricas agregadas.\n\nSemana ISO: {week}.\n\nSem conteúdo de conversas, IDs, prompts ou caminhos pessoais. Texto do agente validado pelo schema; nenhuma saída foi executada.\n", encoding="utf-8")
        pr = call(["gh", "pr", "create", "--repo", PUBLISH_REPO, "--base", "main", "--head", branch,
                   "--title", f"Spock: análise semanal de tokens {week}", "--body-file", str(body), "--no-maintainer-edit"], cwd=workdir, timeout=120)
        if pr.returncode != 0:
            raise RoutineError("criacao_pr_falhou")
        return "pr_criada"
    finally:
        if added_worktree:
            call(["git", "-C", str(repo), "worktree", "remove", "--force", str(workdir)], timeout=60)
        workdir_obj.cleanup()
        if branch_created:
            # Branch local criada por esta execução; não apaga referências remotas nem PRs.
            call(["git", "-C", str(repo), "branch", "-D", branch], timeout=30)


def existing_pr_after_push(repo: Path, branch: str) -> bool:
    prs = call(["gh", "pr", "list", "--repo", PUBLISH_REPO, "--state", "all", "--head", branch, "--json", "number,state"], cwd=repo)
    if prs.returncode != 0:
        raise RoutineError("consulta_pr_falhou")
    try:
        return bool(json.loads(prs.stdout))
    except json.JSONDecodeError as exc:
        raise RoutineError("consulta_pr_invalida") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="valida agenda, requisitos e métricas sem modelo nem mutação")
    parser.add_argument("--repo-root", help=argparse.SUPPRESS)
    parser.add_argument("--traces-repo", action="append", default=[], metavar="RAIZ",
                        help="raiz de repositório ativado cujos traces entram na análise do fluxo; repetível")
    args = parser.parse_args(argv)
    state = state_root()
    try:
        repo = repo_root(args.repo_root)
        validate_schedule(repo)
        validate_prerequisites(repo, real_run=not args.dry_run)
        date, week, branch = get_week()
        status = existing_pr_or_branch(repo, branch) if args.dry_run else None
        windows = collect(repo, [Path(r).resolve() for r in args.traces_repo])
        github = windows.pop("github_ultimos_7_dias", {})
        has_data = metric_has_data(windows, github)
        windows["github_ultimos_7_dias"] = github
        if args.dry_run:
            plan = "analisar métricas agregadas e abrir PR se houver achados" if has_data else "sem métricas observadas; nenhuma chamada de modelo ou PR"
            print(json.dumps({"dry_run": True, "agenda": "segunda-feira 00:00 America/Sao_Paulo",
                              "semana": week, "dados": has_data, "estado_semana": status or "livre",
                              "plano": plan}, ensure_ascii=False))
            return 0
        state.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(state, 0o700)
        lock_fd = os.open(state / "auditoria.lock", os.O_RDWR | os.O_CREAT, 0o600)
        try:
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                log_event(state, "skip_lock_ativa")
                return 0
            already = existing_pr_or_branch(repo, branch)
            if already:
                log_event(state, already, semana=week)
                return 0
            if not has_data:
                log_event(state, "skip_sem_dados", semana=week)
                return 0
            if model_attempted(state, week):
                log_event(state, "skip_modelo_ja_executado", semana=week)
                return 0
            mark_model_attempted(state, week)
            findings = run_analysis(windows)
            if not findings:
                log_event(state, "skip_sem_achados", semana=week, janelas=2)
                return 0
            result = publish(repo, date, week, branch, windows, findings)
            log_event(state, result, semana=week, achados=len(findings), janelas=2)
            return 0
        finally:
            os.close(lock_fd)
    except RoutineError as exc:
        if not args.dry_run:
            try:
                log_event(state, "erro", codigo=str(exc))
            except OSError:
                pass
        print(f"Auditoria semanal indisponível ({exc}).", file=sys.stderr)
        return 1
    except Exception:
        if not args.dry_run:
            try:
                log_event(state, "erro", codigo="erro_interno")
            except OSError:
                pass
        print("Auditoria semanal falhou por erro interno.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
