#!/usr/bin/env python3
"""Análise offline do fluxo (v1.14.0, fatia 1): junta o que os coletores já gravaram.

Fontes, todas locais e opcionais (ao menos uma):
  --traces-repo RAIZ   traces do fluxo em RAIZ/.puck/traces (INC-01); repetível
  --evidencia ARQ      evidência de evals (esquema 1 ou 2), em ordem cronológica; repetível
  --monitor ARQ        saída de `monitor-tokens.py --somente-relatorio --json`

Saída na saída padrão (--formato json|md|csv): etapas, papéis, skills, clientes, destino dos tokens,
histórico de evals e sinais de diagnóstico. Só agregados e identificadores conferidos por regex; nenhum
task_id, caminho, prompt ou resposta. Arquivo inválido é contado e pulado. Não é gate: não aprova versão.
Códigos: 0 relatório gerado; 2 erro de uso.
"""

import argparse
import contextlib
import csv
import datetime
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import stat
import statistics
import sys

VERSAO = 1
AMOSTRA_MINIMA = 5
LIMIAR_APROVACAO_PRIMEIRA = 0.5
LIMIAR_EVALS = 0.5
LIMIAR_ND = 0.2
LIMITE_MONITOR = 16 * 1024 * 1024
LIMITE_TRACES = 5000
IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@-]{0,95}\Z")
# Cópias de monitor-tokens.py; a paridade é coberta por teste.
ETAPA_FASE = {"refinar": "refinamento", "perguntar": "refinamento", "reproduzir": "refinamento",
              "planejar": "planejamento", "desenhar": "planejamento", "redigir": "planejamento",
              "testes": "implementacao", "implementar": "implementacao", "corrigir": "implementacao",
              "entregar": "validacao", "revisar": "revisao", "aceitar": "revisao"}
ATIVIDADES = ("codigo", "teste", "documentacao", "configuracao", "mista", "sem_escrita", "n/d")
TOKENS_MONITOR = ("entrada", "cache_lida", "cache_escrita", "saida", "raciocinio")
STATUS_EVALS = ("aprovado", "reprovado", "falha_critica")


def carregar(nome, arquivo):
    spec = importlib.util.spec_from_file_location(nome, Path(__file__).with_name(arquivo))
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


TRACE = carregar("registrar_trace", "registrar-trace.py")
EVIDENCIA = carregar("verificar_evidencia_evals", "verificar-evidencia-evals.py")


def nome(valor):
    """Identificador conferido; fora da regex vira 'invalido' para não levar texto livre ao relatório."""
    if valor is None:
        return None
    return valor if isinstance(valor, str) and IDENT.match(valor) else "invalido"


def natural(valor):
    return valor if type(valor) is int and valor >= 0 else None


def taxa(parte, total):
    return round(parte / total, 4) if total else None


def resumo(valores):
    if not valores:
        return {"amostras": 0, "soma": None, "mediana": None, "maximo": None}
    return {"amostras": len(valores), "soma": sum(valores), "mediana": float(statistics.median(valores)),
            "maximo": max(valores)}


def instante(ts):
    return datetime.datetime.fromisoformat(ts)


# --- traces -------------------------------------------------------------------------------------------

def ler_traces(raizes):
    fontes = {"repos": len(raizes), "repos_sem_traces": 0, "arquivos": 0, "invalidos": 0}
    tarefas = []
    for raiz in raizes:
        try:
            pasta = TRACE.pasta_traces(raiz)
        except (TRACE.TraceInvalido, OSError):
            fontes["invalidos"] += 1
            continue
        if pasta is None:
            fontes["repos_sem_traces"] += 1
            continue
        with contextlib.ExitStack() as pilha:
            if hasattr(pasta, "__enter__"):
                pasta = pilha.enter_context(pasta)
            if hasattr(pasta, "nomes"):
                arquivos = sorted(n for n in pasta.nomes() if n.endswith(".jsonl"))[:LIMITE_TRACES]
            else:
                arquivos = sorted(pasta.glob("*.jsonl"))[:LIMITE_TRACES]
            for arquivo in arquivos:
                fontes["arquivos"] += 1
                try:
                    if isinstance(arquivo, str):
                        eventos = TRACE.ler(arquivo, Path(arquivo).stem, pasta=pasta)
                    else:
                        eventos = TRACE.ler(arquivo, arquivo.stem)
                except (TRACE.TraceInvalido, OSError):
                    fontes["invalidos"] += 1
                    continue
                if eventos:
                    tarefas.append(eventos)
    return fontes, tarefas


def novo_acumulador():
    return {"tarefas": set(), "entradas": 0, "duracoes": [], "gates": {}, "primeiras": {}, "reprovacoes": 0,
            "tarefas_reprovadas": set(), "escaladas": 0}


def acumular_evento(acc, ev, task):
    if ev["evento"] == "gate":
        g = acc["gates"].setdefault(nome(ev["gate"]), {"ok": 0, "reprovado": 0, "pendente": 0})
        g[ev["gate_resultado"]] += 1
        if ev["gate_resultado"] != "pendente":
            acc["primeiras"].setdefault((task, ev["gate"]), ev["gate_resultado"] == "ok")
        if ev["gate_resultado"] == "reprovado":
            acc["reprovacoes"] += 1
            acc["tarefas_reprovadas"].add(task)
    elif ev["evento"] == "decidir":
        acc["escaladas"] += 1


def primeira(acc):
    amostras = len(acc["primeiras"])
    aprovadas = sum(acc["primeiras"].values())
    return {"amostras": amostras, "aprovadas": aprovadas, "taxa": taxa(aprovadas, amostras)}


def analisar_traces(tarefas):
    etapas, skills, papeis = {}, {}, {}
    concluidas = eventos_total = sem_cliente = 0
    for eventos in tarefas:
        task = eventos[0]["task_id"]
        entrada = None      # (fluxo, etapa, instante) da etapa corrente
        saida_ts = None     # instante do último avanço, à espera da próxima etapa
        skills_da_etapa = {}
        for ev in eventos:
            eventos_total += 1
            sem_cliente += ev["cliente"] is None
            chave = (nome(ev["fluxo"]), nome(ev["etapa"]))
            if saida_ts is not None and (entrada is None or ev["etapa"] != entrada[1]):
                entrada, saida_ts = (chave[0], ev["etapa"], saida_ts), None
                etapas.setdefault(chave, novo_acumulador())["entradas"] += 1
            if ev["evento"] == "iniciar":
                entrada = (chave[0], ev["etapa"], instante(ev["ts"]))
                etapas.setdefault(chave, novo_acumulador())["entradas"] += 1
            acc = etapas.setdefault(chave, novo_acumulador())
            acc["tarefas"].add(task)
            acumular_evento(acc, ev, task)
            for skill in ev["skills"] or ():
                skills_da_etapa.setdefault(ev["etapa"], set()).add(nome(skill))
                acumular_evento(skills.setdefault(nome(skill), novo_acumulador()), ev, (task, ev["etapa"]))
            papel = nome(ev["papel"])
            if papel is not None:
                p = papeis.setdefault(papel, {"avancos": 0, "decisoes": 0, "gates": 0, "reprovacoes": 0})
                p["avancos"] += ev["evento"] == "avancar"
                p["decisoes"] += ev["evento"] == "decidir"
                p["gates"] += ev["evento"] == "gate"
                p["reprovacoes"] += ev["gate_resultado"] == "reprovado"
            if ev["evento"] in ("avancar", "concluir") and entrada is not None:
                if ev["evento"] == "concluir" or ev["etapa"] == entrada[1]:
                    segundos = int((instante(ev["ts"]) - entrada[2]).total_seconds())
                    if segundos >= 0:
                        etapas.setdefault((entrada[0], nome(entrada[1])), novo_acumulador())["duracoes"].append(segundos)
                        for skill in skills_da_etapa.get(entrada[1], ()):
                            skills[skill]["duracoes"].append(segundos)
                saida_ts = instante(ev["ts"]) if ev["evento"] == "avancar" else None
                entrada = None if ev["evento"] == "concluir" else entrada
            concluidas += ev["evento"] == "concluir"

    linhas_etapa = []
    for (fluxo, etapa), acc in sorted(etapas.items(), key=lambda item: (str(item[0][0]), str(item[0][1]))):
        linhas_etapa.append({
            "fluxo": fluxo, "etapa": etapa, "fase": ETAPA_FASE.get(etapa), "tarefas": len(acc["tarefas"]),
            "entradas": acc["entradas"], "duracao_segundos": resumo(acc["duracoes"]),
            "gates": [{"gate": g, **v} for g, v in sorted(acc["gates"].items())],
            "aprovacao_primeira": primeira(acc),
            "retrabalho": {"reprovacoes": acc["reprovacoes"],
                           "tarefas_com_reprovacao": len(acc["tarefas_reprovadas"])},
            "escaladas": acc["escaladas"]})
    linhas_skill = {s: {"aprovacao_primeira": primeira(acc), "reprovacoes": acc["reprovacoes"],
                        "escaladas": acc["escaladas"], "duracao_segundos": resumo(acc["duracoes"])}
                    for s, acc in skills.items()}
    tarefas_resumo = {"total": len(tarefas), "concluidas": concluidas, "em_aberto": len(tarefas) - concluidas}
    clientes = {"eventos": eventos_total, "sem_cliente": sem_cliente}
    return linhas_etapa, linhas_skill, papeis, tarefas_resumo, clientes


# --- evidências de evals ------------------------------------------------------------------------------

def conferir_evidencia(dados):
    EVIDENCIA.conferir_cabecalho(dados)
    resultados = dados["resultados"]
    if not isinstance(resultados, list) or not resultados or len(resultados) > 1000:
        raise ValueError("resultados fora do esquema")
    for r in resultados:
        if not isinstance(r, dict) or r.keys() != EVIDENCIA.CAMPOS_RODADA or r["status"] not in STATUS_EVALS:
            raise ValueError("resultado fora do esquema")
        EVIDENCIA.conferir_metricas(r["resposta"], dados.get("limite_consultas"))
        EVIDENCIA.conferir_metricas(r["avaliador"])


def somar_uso(resultados, lado):
    soma = {}
    for metrica in EVIDENCIA.CONTRATO.METRICAS:
        valores = [r[lado]["uso"][metrica] for r in resultados if metrica in r[lado]["uso"]]
        soma[metrica] = sum(valores) if valores else None
    return soma


def condicoes(dados):
    return {campo: dados.get(campo) for campo in (*EVIDENCIA.CONDICOES, *EVIDENCIA.CAMPOS_COM_BASE)}


def analisar_evidencias(caminhos):
    fontes = {"arquivos": len(caminhos), "invalidas": 0}
    validador = EVIDENCIA.CONTRATO.validador()
    historico, por_skill_total = [], {}
    anterior = None
    for caminho in caminhos:
        try:
            _, dados = EVIDENCIA.ler_json(validador, Path(caminho))
            conferir_evidencia(dados)
        except (ValueError, KeyError, TypeError, AttributeError):
            fontes["invalidas"] += 1
            continue
        resultados = dados["resultados"]
        por_skill = {}
        for r in resultados:
            s = por_skill.setdefault(nome(r["skill"]), {"rodadas": 0, "aprovadas": 0, "falhas_criticas": 0})
            s["rodadas"] += 1
            s["aprovadas"] += r["status"] == "aprovado"
            s["falhas_criticas"] += r["status"] == "falha_critica"
        for s in por_skill.values():
            s["taxa"] = taxa(s["aprovadas"], s["rodadas"])
        item = {
            "commit": dados["commit"][:12], "cliente": nome(dados["cliente"]), "modelo": nome(dados["modelo"]),
            "modelo_avaliador": nome(dados["modelo_avaliador"]), "esforco": nome(dados["esforco"]),
            "condicao": nome(dados.get("condicao", "sem-base")), "rodadas": len(resultados),
            "aprovadas": sum(r["status"] == "aprovado" for r in resultados),
            "falhas_criticas": sum(r["status"] == "falha_critica" for r in resultados),
            "tokens_resposta": somar_uso(resultados, "resposta"),
            "tokens_avaliador": somar_uso(resultados, "avaliador"),
            "duracao_ms": resumo([r["resposta"]["duracao_ms"] for r in resultados
                                  if r["resposta"]["duracao_ms"] is not None]),
            "por_skill": [{"skill": k, **v} for k, v in sorted(por_skill.items())],
            "comparavel_com_anterior": bool(anterior and anterior[0] == condicoes(dados)
                                            and anterior[1] != dados["commit"]),
        }
        if item["comparavel_com_anterior"]:
            item["delta_por_skill"] = [
                {"skill": k, "taxa": round(v["taxa"] - anterior[2][k]["taxa"], 4)}
                for k, v in sorted(por_skill.items()) if k in anterior[2]]
        historico.append(item)
        anterior = (condicoes(dados), dados["commit"], por_skill)
        for k, v in por_skill.items():
            total = por_skill_total.setdefault(
                k, {"rodadas": 0, "aprovadas": 0, "falhas_criticas": 0, "tokens_saida": None})
            for campo in ("rodadas", "aprovadas", "falhas_criticas"):
                total[campo] += v[campo]
            saidas = [r["resposta"]["uso"]["output_tokens"] for r in resultados
                      if nome(r["skill"]) == k and "output_tokens" in r["resposta"]["uso"]]
            if saidas:
                total["tokens_saida"] = (total["tokens_saida"] or 0) + sum(saidas)
    for v in por_skill_total.values():
        v["taxa"] = taxa(v["aprovadas"], v["rodadas"])
    return fontes, historico, por_skill_total


# --- relatório do monitor-tokens ----------------------------------------------------------------------

def tokens_monitor(bruto):
    bruto = bruto if isinstance(bruto, dict) else {}
    return {chave: natural(bruto.get(chave)) for chave in TOKENS_MONITOR}


def lista(dados, *caminho):
    for chave in caminho:
        dados = dados.get(chave) if isinstance(dados, dict) else None
    return [item for item in dados if isinstance(item, dict)] if isinstance(dados, list) else []


def ler_monitor(caminho):
    if caminho is None:
        return None, None
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(caminho, flags)
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode):
                raise ValueError("não é arquivo regular")
            with os.fdopen(fd, "rb") as arquivo:
                fd = -1
                bruto = arquivo.read(LIMITE_MONITOR + 1)
        finally:
            if fd >= 0:
                os.close(fd)
        if len(bruto) > LIMITE_MONITOR:
            raise ValueError("grande demais")
        dados = json.loads(bruto.decode("utf-8"), object_pairs_hook=TRACE._sem_duplicatas)
        if not isinstance(dados, dict):
            raise ValueError("raiz não é objeto")
    except (OSError, ValueError, RecursionError):
        return "invalido", None
    return "lido", dados


# v1.14.0 (decisão 9 do dono): tipo de trabalho a partir da atividade dominante da resposta.
TIPO_DE_TRABALHO = {"codigo": "implementacao", "teste": "testes", "documentacao": "documentacao",
                    "configuracao": "configuracao", "mista": "mista", "sem_escrita": "analise_ou_conversa"}


def analisar_monitor(dados):
    destino, papeis, skills, fases = [], {}, {}, []
    if dados is None:
        return destino, papeis, skills, fases
    for item in lista(dados, "por_atividade", "por_cliente"):
        categorias = []
        for a in lista(item, "atividades"):
            categoria = a.get("categoria")
            categorias.append({"categoria": categoria if categoria in ATIVIDADES else "invalido",
                               "respostas": natural(a.get("respostas")), **tokens_monitor(a.get("tokens"))})
        total = natural((item.get("resumo") or {}).get("respostas")) if isinstance(item.get("resumo"), dict) \
            else None
        if total is None:
            total = sum(c["respostas"] or 0 for c in categorias)
        destino.append({"cliente": nome(item.get("cliente")), "respostas": total, "categorias": categorias})
    for item in lista(dados, "por_agente"):
        papeis.setdefault(nome(item.get("agente")), []).append(
            {"cliente": nome(item.get("cliente")), "respostas": natural(item.get("respostas")),
             **tokens_monitor(item.get("tokens"))})
    for item in lista(dados, "por_skill"):
        qualidade = item.get("qualidade_sessoes_associadas")
        qualidade = qualidade if isinstance(qualidade, dict) else {}
        skills.setdefault(nome(item.get("skill")), []).append(
            {"cliente": nome(item.get("cliente")), "invocacoes": natural(item.get("invocacoes")),
             **tokens_monitor(item.get("tokens_respostas_da_invocacao")), "tokens_aditivos": False,
             "qualidade": {k: natural(qualidade.get(k)) for k in ("amostras", "aceito", "retrabalho", "bloqueado")}})
    for item in lista(dados, "fase_por_trace", "por_fase"):
        por_tipo = {}
        detalhe = item.get("por_atividade") if isinstance(item.get("por_atividade"), dict) else {}
        for atividade, parte in sorted(detalhe.items()):
            if not isinstance(parte, dict):
                continue
            respostas = natural(parte.get("respostas"))
            tokens = natural(parte.get("tokens"))
            if respostas is None or tokens is None:
                continue
            tipo = TIPO_DE_TRABALHO.get(atividade, "n/d")
            soma = por_tipo.setdefault(tipo, {"respostas": 0, "tokens": 0})
            soma["respostas"] += respostas
            soma["tokens"] += tokens
        fases.append({"fase": nome(item.get("fase")), "respostas": natural(item.get("respostas")),
                      "tokens": natural(item.get("tokens")), "por_tipo_de_trabalho": por_tipo})
    return destino, papeis, skills, fases


# --- diagnóstico --------------------------------------------------------------------------------------

def diagnosticar(etapas, skills_evals, destino, minimo):
    sinais, insuficiente = [], []

    def sinal(tipo, alvo, valor, amostras, limiar, nota):
        sinais.append({"tipo": tipo, "alvo": alvo, "valor": valor, "amostras": amostras, "limiar": limiar,
                       "nota": nota})

    lentas = []
    for e in etapas:
        alvo = f"{e['fluxo']}/{e['etapa']}"
        ap = e["aprovacao_primeira"]
        if ap["amostras"] and ap["amostras"] < minimo:
            insuficiente.append({"alvo": alvo, "metrica": "aprovacao_primeira", "amostras": ap["amostras"]})
        elif ap["taxa"] is not None and ap["taxa"] < LIMIAR_APROVACAO_PRIMEIRA:
            sinal("retrabalho_alto", alvo, ap["taxa"], ap["amostras"], LIMIAR_APROVACAO_PRIMEIRA,
                  "aprovação de primeira abaixo do limiar")
        if e["escaladas"]:
            sinal("escalada_ao_dono", alvo, e["escaladas"], e["escaladas"], None,
                  "needs_decision resolvido pelo dono")
        if e["duracao_segundos"]["amostras"] >= minimo:
            lentas.append((e["duracao_segundos"]["mediana"], alvo, e["duracao_segundos"]["amostras"]))
    if len(lentas) >= 2:
        mediana, alvo, amostras = max(lentas)
        sinal("etapa_mais_lenta", alvo, mediana, amostras, None, "maior mediana de duração em segundos")
    for skill, v in sorted(skills_evals.items()):
        if v["rodadas"] < minimo:
            insuficiente.append({"alvo": skill, "metrica": "evals", "amostras": v["rodadas"]})
        elif v["taxa"] < LIMIAR_EVALS:
            sinal("evals_abaixo", skill, v["taxa"], v["rodadas"], LIMIAR_EVALS,
                  "rodadas aprovadas abaixo do limiar")
    for d in destino:
        nd = sum(c["respostas"] or 0 for c in d["categorias"] if c["categoria"] == "n/d")
        if d["respostas"] and d["respostas"] >= minimo and nd / d["respostas"] > LIMIAR_ND:
            sinal("coleta_incompleta", d["cliente"], taxa(nd, d["respostas"]), d["respostas"], LIMIAR_ND,
                  "respostas sem atividade conhecida")
    return {"amostra_minima": minimo, "sinais": sinais, "amostra_insuficiente": insuficiente,
            "metodo": "associação, não causa; limiares aceitos em 12/12/2026 (docs/analises/v1-14-0-refinamento.md)"}


# --- montagem e saída ---------------------------------------------------------------------------------

def analisar(raizes, evidencias, monitor, amostra_minima=AMOSTRA_MINIMA):
    fontes_traces, tarefas = ler_traces([Path(r) for r in raizes])
    etapas, skills_trace, papeis_trace, tarefas_resumo, clientes_trace = analisar_traces(tarefas)
    fontes_evals, historico, skills_evals = analisar_evidencias(list(evidencias))
    estado_monitor, dados_monitor = ler_monitor(monitor)
    destino, papeis_tokens, skills_tokens, fases = analisar_monitor(dados_monitor)

    papeis = [{"papel": p, "trace": papeis_trace.get(p), "tokens": papeis_tokens.get(p)}
              for p in sorted(set(papeis_trace) | set(papeis_tokens), key=str)]
    skills = [{"skill": s, "trace": skills_trace.get(s), "evals": skills_evals.get(s),
               "tokens": skills_tokens.get(s)}
              for s in sorted(set(skills_trace) | set(skills_evals) | set(skills_tokens), key=str)]
    clientes_evals = {}
    for h in historico:
        clientes_evals[h["cliente"]] = clientes_evals.get(h["cliente"], 0) + h["rodadas"]
    return {
        "versao_esquema": VERSAO,
        "fontes": {"traces": fontes_traces, "evidencias": fontes_evals, "monitor": estado_monitor,
                   "periodo_monitor_dias": natural((dados_monitor or {}).get("period_days"))},
        "tarefas": tarefas_resumo,
        "etapas": etapas,
        "papeis": papeis,
        "skills": skills,
        "clientes": {"trace": clientes_trace,
                     "evals": [{"cliente": c, "rodadas": n} for c, n in sorted(clientes_evals.items())],
                     "monitor": [{"cliente": d["cliente"], "respostas": d["respostas"]} for d in destino]},
        "destino_tokens": destino,
        "tokens_por_fase": fases,
        "evals": historico,
        "diagnostico": diagnosticar(etapas, skills_evals, destino, amostra_minima),
    }


def celula(valor):
    if valor is None:
        return ""
    texto = json.dumps(valor) if isinstance(valor, bool) else str(valor)
    if isinstance(valor, str) and texto[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + texto
    return texto


def rotulo(item, indice):
    if "etapa" in item:
        return f"{item.get('fluxo')}/{item['etapa']}"
    if "tipo" in item and "alvo" in item:
        return f"{item['tipo']}/{item['alvo']}"
    for chave in ("gate", "papel", "skill", "categoria", "fase", "commit", "cliente"):
        if isinstance(item.get(chave), str):
            return item[chave]
    return str(indice)


def achatar(valor, caminho=""):
    if isinstance(valor, dict):
        for chave, filho in valor.items():
            yield from achatar(filho, f"{caminho}/{chave}" if caminho else chave)
    elif isinstance(valor, list):
        for i, filho in enumerate(valor):
            sub = rotulo(filho, i) if isinstance(filho, dict) else str(i)
            yield from achatar(filho, f"{caminho}/{sub}")
    else:
        yield caminho, valor


def em_csv(relatorio):
    saida = io.StringIO()
    escritor = csv.writer(saida, lineterminator="\n")
    escritor.writerow(["caminho", "valor"])
    for caminho, valor in achatar(relatorio):
        escritor.writerow([celula(caminho), celula(valor)])
    return saida.getvalue()


def md(valor):
    return "n/d" if valor is None else str(valor)


def em_markdown(r):
    f = r["fontes"]
    linhas = ["# Análise do fluxo", "",
              f"Fontes: {f['traces']['arquivos']} trace(s) ({f['traces']['invalidos']} inválido(s)), "
              f"{f['evidencias']['arquivos']} evidência(s) de evals ({f['evidencias']['invalidas']} inválida(s)), "
              f"monitor {md(f['monitor'])}. Tarefas: {r['tarefas']['total']} "
              f"({r['tarefas']['concluidas']} concluída(s)). Dado ausente = n/d.", "",
              "## Etapas", "",
              "| Fluxo | Etapa | Tarefas | Aprovação de primeira | Reprovações | Escaladas | Mediana (s) |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
    for e in r["etapas"]:
        ap = e["aprovacao_primeira"]
        linhas.append(f"| {e['fluxo']} | {e['etapa']} | {e['tarefas']} | {md(ap['taxa'])} ({ap['amostras']}) "
                      f"| {e['retrabalho']['reprovacoes']} | {e['escaladas']} "
                      f"| {md(e['duracao_segundos']['mediana'])} |")
    linhas += ["", "## Destino dos tokens (saída)", "", "| Cliente | Categoria | Respostas | Saída |",
               "| --- | --- | --- | --- |"]
    for d in r["destino_tokens"]:
        for c in d["categorias"]:
            linhas.append(f"| {d['cliente']} | {c['categoria']} | {md(c['respostas'])} | {md(c['saida'])} |")
    linhas += ["", "## Tokens por etapa e tipo de trabalho (trace)", "",
               "| Etapa | Tipo de trabalho | Respostas | Tokens (entrada + saída) |", "|---|---|---:|---:|"]
    for f in r.get("tokens_por_fase", []):
        for tipo, parte in sorted((f.get("por_tipo_de_trabalho") or {}).items()):
            linhas.append(f"| {f['fase']} | {tipo} | {md(parte['respostas'])} | {md(parte['tokens'])} |")
    linhas += ["", "## Skills", "", "| Skill | Aprovação de primeira (trace) | Evals aprovadas | Invocações |",
               "| --- | --- | --- | --- |"]
    for s in r["skills"]:
        trace = md(s["trace"]["aprovacao_primeira"]["taxa"]) if s["trace"] else "n/d"
        evals = f"{s['evals']['aprovadas']}/{s['evals']['rodadas']}" if s["evals"] else "n/d"
        invocacoes = sum(t["invocacoes"] or 0 for t in s["tokens"]) if s["tokens"] else "n/d"
        linhas.append(f"| {s['skill']} | {trace} | {evals} | {invocacoes} |")
    linhas += ["", "## Evals por versão", "", "| Commit | Cliente | Modelo | Aprovadas | Críticas | Saída | "
               "Comparável |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for h in r["evals"]:
        linhas.append(f"| {h['commit']} | {h['cliente']} | {h['modelo']} | {h['aprovadas']}/{h['rodadas']} "
                      f"| {h['falhas_criticas']} | {md(h['tokens_resposta']['output_tokens'])} "
                      f"| {'sim' if h['comparavel_com_anterior'] else 'não'} |")
    d = r["diagnostico"]
    linhas += ["", f"## Sinais (amostra mínima {d['amostra_minima']}; {d['metodo']})", ""]
    linhas += [f"- **{s['tipo']}** em `{s['alvo']}`: {s['valor']} ({s['amostras']} amostra(s)). {s['nota']}."
               for s in d["sinais"]] or ["- Nenhum sinal."]
    if d["amostra_insuficiente"]:
        linhas.append("- Amostra insuficiente: " + ", ".join(
            f"`{i['alvo']}` ({i['metrica']}, {i['amostras']})" for i in d["amostra_insuficiente"]) + ".")
    return "\n".join(linhas) + "\n"


def inteiro_positivo(texto):
    valor = int(texto)
    if valor < 1:
        raise argparse.ArgumentTypeError("deve ser >= 1")
    return valor


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--traces-repo", action="append", default=[], metavar="RAIZ")
    parser.add_argument("--evidencia", action="append", default=[], metavar="ARQ")
    parser.add_argument("--monitor", metavar="ARQ")
    parser.add_argument("--formato", choices=("json", "md", "csv"), default="json")
    parser.add_argument("--amostra-minima", type=inteiro_positivo, default=AMOSTRA_MINIMA)
    args = parser.parse_args(argv)
    if not (args.traces_repo or args.evidencia or args.monitor):
        parser.error("informe ao menos uma fonte: --traces-repo, --evidencia ou --monitor")
    relatorio = analisar(args.traces_repo, args.evidencia, args.monitor, args.amostra_minima)
    if args.formato == "json":
        sys.stdout.write(json.dumps(relatorio, ensure_ascii=False, indent=2) + "\n")
    elif args.formato == "md":
        sys.stdout.write(em_markdown(relatorio))
    else:
        sys.stdout.write(em_csv(relatorio))
    return 0


if __name__ == "__main__":
    sys.exit(main())
